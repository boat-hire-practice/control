"""What all stations share: the three kinds of "no", the number of a version, and git without any outside settings."""
import base64, hashlib, json, os, re, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONTROL = HERE.parent
CORRECTIONS, AGAIN, A_DAY, VALID = 3, 5, 60, 24 * 3600          # failed corrections, deliveries that don't count, checks a day, seconds a release may be given
STALE = {"check": 3600, "upload": 900}                           # seconds until a run without an end counts as broken off; longer than its machine may live
DAY, NOTICE = 24 * 3600, 1800                                    # a reviewer may take a day, then again one; a trouble is shown after half an hour
MOST_PLACES, MOST_TEXT = 100, 500_000                            # what a person can be asked to read at once
MAX_BUNDLE = 200 * 2**20

ORDER = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")                    # names of orders and stages
COMMIT, NUMBER, ASK = re.compile(r"[0-9a-f]{40}"), re.compile(r"[0-9a-f]{64}"), re.compile(r"[0-9a-f]{32}")
DELIVERY = re.compile(r"claude/([a-z0-9]+(?:-[a-z0-9]+)*)--[A-Za-z0-9._-]{1,60}")            # a branch in the workshop: claude/ORDER--anything
# the program never uploads a change to these; a person does that by hand
PROTECTED = re.compile(r"(^|/)(\.github|\.claude|\.codex|\.agents|\.cursor|\.gemini|\.devcontainer|\.docker|\.husky|\.githooks|control|hooks|scripts)(/|$)|(^|/)(CODEOWNERS|CLAUDE(\.local)?\.md|AGENTS\.md|GEMINI\.md|\.mcp\.json|\.git[^/]*)$", re.I)


class Refused(Exception): "No. Nothing is changed."
class Busy(Refused): "Another machine is at work. Nothing is wrong: after it, the next check starts by itself."
class Failed(Refused): "The work itself is wrong: it goes back to the builder and counts as a failed attempt."
class Again(Refused): "Not the fault of the work: it has to be delivered or checked again, and it doesn't count."
class Trouble(Refused): "A tool or the network didn't work. The same delivery is looked at once more by itself, then a person is asked."
class Person(Refused): "Only a person can go on from here."
class Broken(Exception): "The control side itself isn't right. The mark of the run stays, so everything stops until a person has looked."


def sha(data): return hashlib.sha256(data).hexdigest()
def b64url(data): return base64.urlsafe_b64encode(data).rstrip(b"=").decode()
def unb64(text, most=20000):
    if not isinstance(text, str) or len(text) > most: raise ValueError("no coded text")
    return base64.b64decode(text, validate=True)


# ---- a key never stands in a text that somebody else can read
def basic(token): return base64.b64encode(f"x-access-token:{token}".encode()).decode()      # the form in which git sends a key
def hide(text, token):
    """The text without this key, in both forms in which it travels. A server can write into its answer what we sent it."""
    for form in (token, basic(token)) if token else (): text = text.replace(form, "(a key)")
    return text


def plain(name): return bool(name) and name.isprintable() and not name.startswith("/") and "\\" not in name and not {"", ".", ".."} & set(name.split("/"))
def manifest(files):
    """One line per file, in a fixed order: content, right, name. The release page calculates the same text."""
    return "".join(f"{sha(c)} {m} {n}\n" for n, (m, c) in sorted(files.items(), key=lambda x: x[0].encode()))
def number_of(order, base, old, new):
    """The number of a version. It changes when one letter, name or right of any file changes, before or after, or the order, or the base."""
    return number_from(order, base, manifest(old), manifest(new))
def number_from(order, base, before, after):
    return sha(f"route-1 version\norder {order}\nbase {base}\nbefore {sha(before.encode())}\nafter {sha(after.encode())}\n".encode())
def seal_of(number, r):
    """Everything else that the release page shows about a version: stage, checker, findings, review. It is signed together with the number."""
    return sha(f"route-1 seal\nnumber {number}\nstage {r['stage']}\nprogram {r['program']}\nfindings {sha(chr(10).join(r['findings']).encode())}\nreview {r['review'] or '-'}\nreasons {sha((r.get('reasons') or '').encode())}\n".encode())
def challenge_of(ask, seal):
    """What the device signs: exactly this kind of release, for exactly this number and what was shown with it, this request and this time."""
    return hashlib.sha256(f"route-1 release\nkind {ask['kind']}\nnumber {ask['number']}\nseal {seal}\nask {ask['id']}\nuntil {ask['until']}\n".encode()).digest()


def config(folder=CONTROL):
    c = json.loads((Path(folder) / "config.json").read_text())
    if c["origin"] != c["origin"].lower() or c["rp"] != c["rp"].lower(): raise ValueError("origin and rp must be written in small letters, as a browser does")
    return c
def orders(folder=CONTROL):
    """All orders, or a ValueError in our own words: an order that nobody can carry out must be noticed, not wait for ever."""
    out, stages = {}, config(folder)["stages"]
    for f in sorted((Path(folder) / "orders").glob("*.json")):
        try: o = json.loads(f.read_text())
        except (ValueError, RecursionError): raise ValueError(f"the order {f.name} can't be read") from None
        if not isinstance(o, dict) or not ORDER.fullmatch(f.stem) or not ORDER.fullmatch(str(o.get("stage"))) or "examples" in o: raise ValueError(f"the order {f.name} has no proper name or stage, or shows its hidden examples")
        if o["stage"] not in stages: raise ValueError(f"the order {f.name} names a stage that the settings don't know")
        out[f.stem] = o
    left = set(out)                                              # what can never be finished: an order that waits for an unknown one, for itself or for a later stage
    while ready := {n for n in left if not set(out[n].get("after", [])) & left and set(out[n].get("after", [])) <= set(out)}: left -= ready
    late = {n for n, o in out.items() for m in o.get("after", []) if m in out and stages.index(out[m]["stage"]) > stages.index(o["stage"])}
    if bad := sorted(left | late): raise ValueError(f"the order {bad[0]} waits for an order that is missing or comes later")
    return out
def program(folder=CONTROL):
    """The number of the control side itself. A version that an older program checked is checked again."""
    f = Path(folder); kept = sorted(p for p in [f / "config.json", *(f / "chain").iterdir(), *(f / "orders").glob("*.json"), *(f / "scanners").iterdir()] if p.is_file())
    return sha("".join(f"{sha(p.read_bytes())} {p.relative_to(f)}\n" for p in kept).encode())

def examples(file, folder=CONTROL):
    """The hidden examples lie outside the control repository, because it can be public. Its settings hold their number, so nobody can exchange them."""
    data = json.loads(Path(file).read_text())
    if examples_number(data) != config(folder)["examples"]: raise Broken("these aren't the examples that the settings name")
    return data
def examples_number(data): return sha(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())      # by content, so a lost line end doesn't matter


# ---- git, only as a tool that reads: no settings of the machine, no hooks, no questions
ENV = {"PATH": "/usr/bin:/bin", "HOME": "/var/empty", "LC_ALL": "C.UTF-8", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_ATTR_NOSYSTEM": "1", "GIT_NO_REPLACE_OBJECTS": "1",
       "GIT_AUTHOR_NAME": "chain", "GIT_AUTHOR_EMAIL": "chain@example.invalid", "GIT_COMMITTER_NAME": "chain", "GIT_COMMITTER_EMAIL": "chain@example.invalid", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
GIT = ["/usr/bin/git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "protocol.allow=never", "-c", "fetch.fsckObjects=true", "-c", "transfer.fsckObjects=true", "-c", "gc.auto=0"]


def git(folder, *args, way="file", ok=(0,), raw=False, seconds=120, more={}, hide=str):
    """way: how git may reach another repository, "file" (this machine) or "https". more: only for this one process. hide: takes a key out of its error text, before that is cut."""
    r = subprocess.run([*GIT, "-c", f"protocol.{way}.allow=always", "-C", str(folder), *args], env={**ENV, **more}, stdin=subprocess.DEVNULL, capture_output=True, timeout=seconds)
    if r.returncode not in ok: raise RuntimeError(f"git {args[0]}: {hide(r.stderr.decode(errors='replace')).strip()[-300:]}")
    return r.stdout if raw else r.stdout.decode("utf-8", "strict")
def new_repo(folder): git(folder.parent, "init", "-q", "--bare", "--template=", str(folder)); return folder
def is_in(repo, old, new): return subprocess.run([*GIT, "-C", str(repo), "merge-base", "--is-ancestor", old, new], env=ENV, capture_output=True).returncode == 0
def files_of(repo, commit):
    """{name: (right, content)} straight from git, never from a folder that was checked out."""
    out = {}
    for entry in git(repo, "ls-tree", "-r", "-z", "--full-tree", commit, raw=True).split(b"\0"):
        if entry:
            try: info, name = entry.decode("utf-8").split("\t", 1); mode, kind, blob = info.split()
            except UnicodeDecodeError: raise Failed("a file name that can't be read")
            if kind != "blob": raise Failed(f"{name[:80]!r} is a foreign repository")
            out[name] = (mode, git(repo, "cat-file", "blob", blob, raw=True))
    return out


def together(repo, line, delivery):
    """The version that would arise if the delivery were added to the line as it is now. Runs nothing. Gives (old files, new files)."""
    try: made = git(repo, "merge-tree", "--write-tree", "--no-messages", line, delivery, ok=(0, 1))
    except RuntimeError: raise Again("the delivery doesn't fit the current line: continue the current line and deliver again")
    tree = made.splitlines()[0]
    if not COMMIT.fullmatch(tree) or made.strip() != tree: raise Again("the delivery contradicts work that was finished in the meantime: continue the current line and deliver again")
    return files_of(repo, line), files_of(repo, tree)
