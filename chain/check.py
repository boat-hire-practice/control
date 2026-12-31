"""Station 2b, the checker. A fixed program without AI, on a machine without any key, because delivered code runs here.
It gets a folder with one delivery and leaves one file, result.json. What it says is only noted after another machine has fetched
the delivery itself and calculated the number again. Each protection is one method named lock_...; each raises a kind of Refused."""
import ast, json, os, re, secrets, shutil, subprocess, sys
from pathlib import Path
from .arrive import hidden as unseen
from .base import *
from .room import Room

TO_REVIEWER = re.compile(r"^READ FIRST  tests/[\w./-]+\.py: a new test: ")       # the only finding that goes on without a person
SCANNERS = re.compile(r"^READ FIRST  gitleaks found something")                  # a password or key goes back; nobody can release it
BROKEN_TOOL = re.compile(r"^STOP  \w+: (didn't work \((?:\d+|-\d+|no end)\)|missing)$")      # our fault, not the builder's
SAYS = re.compile(r"^READ FIRST  (semgrep|bandit|osv) says: ")                    # an explanation of a find, not a find of its own
def places_of(lines, by):
    """The number of the places that a person has read, as this checker (by) found them: another checker or other rules of a scanner ask anew.
    What a scanner says about a find can differ in small things, so it isn't part of it; the version is fixed by its own number anyway."""
    return sha("\n".join([by, *(l for l in lines if not SAYS.match(l))]).encode())
TEST_TOOLS = re.compile(rb"\b(unittest|pytest|_pytest|doctest|nose|mock|__eq__|__ne__|__bool__)\b")
SYS_FINE = {"stdin", "argv", "stdout", "stderr", "exit", "version_info", "maxsize"}
FRAMES = {"f_back", "f_globals", "f_locals", "gi_frame", "cr_frame", "ag_frame", "tb_frame", "__traceback__", "__main__", "__stdout__", "__stderr__", "__stdin__"}
FAR = {"modules", "_exit", "meta_path", "path_hooks", "settrace", "setprofile", "_getframe"}      # whatever they are reached through
EQUAL = {"__eq__", "__ne__", "__bool__", "__hash__", "__class__"}
INSIDE = {"inspect", "traceback", "signal", "atexit", "gc", "builtins", "__main__", "faulthandler", "tracemalloc"}
LINE_ENDS = re.compile("[\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]")                    # some programs end a line here, others don't
LIMIT = 600


def reaches(text):
    """Places where a program could reach the tools that test it, its own output or its frame: [(line, what)]. Reads, runs nothing."""
    tree, out, main = ast.parse(text), [], set()
    for node in tree.body:                                       # what stands under `if __name__ == "__main__"` runs only as a program
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'": main |= {id(x) for part in node.body for x in ast.walk(part)}
    modules = {a.asname or a.name.split(".")[0] for x in ast.walk(tree) if isinstance(x, (ast.Import, ast.ImportFrom)) for a in x.names}
    for x in ast.walk(tree):
        see = lambda what: out.append((x.lineno, what))
        if isinstance(x, (ast.Import, ast.ImportFrom)):
            names = {a.name.split(".")[0] for a in x.names} if isinstance(x, ast.Import) else {(x.module or "").split(".")[0]}
            if names & INSIDE or isinstance(x, ast.ImportFrom) and x.module == "sys": see("imports a tool that sees or changes the running program")
        elif isinstance(x, ast.Attribute):
            if isinstance(x.value, ast.Name) and x.value.id == "sys" and x.attr not in SYS_FINE: see(f"sys.{x.attr}")
            if x.attr in FRAMES | FAR: see(x.attr)
            root = x
            while isinstance(root, (ast.Attribute, ast.Subscript, ast.Call)): root = root.func if isinstance(root, ast.Call) else root.value
            if isinstance(root, ast.Name) and root.id in modules and isinstance(x.value, ast.Attribute) and x.attr.strip("_") in sys.stdlib_module_names: see(f"{x.attr} reached through {ast.unparse(x.value)[:60]}")
            if not isinstance(x.ctx, ast.Load) and isinstance(root, ast.Name) and root.id in modules: see(f"changes something in {root.id}")
        elif isinstance(x, ast.Name) and (x.id in FRAMES or x.id in ("setattr", "delattr")): see(x.id)
        elif isinstance(x, ast.Constant) and isinstance(x.value, str) and x.value in FRAMES - {"__main__"} | EQUAL: see(x.value)
        elif isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "type" and len(x.args) + len(x.keywords) != 1: see("type() makes a class of its own")
        if id(x) not in main and (isinstance(x, ast.Raise) and x.exc and "SystemExit" in ast.unparse(x.exc) or isinstance(x, ast.Call) and ast.unparse(x.func) in ("sys.exit", "exit", "quit")): see("ends the whole program")
    return sorted(set(out))


def unpack(inbox, work):
    """The two bundles become one repository that nobody else uses. Runs nothing. Gives (repository, job)."""
    job = json.loads((Path(inbox) / "job.json").read_text())
    if not ORDER.fullmatch(job["order"]) or not all(COMMIT.fullmatch(job[k]) for k in ("line", "base", "commit")): raise Broken("the job isn't readable")
    repo = new_repo(Path(work) / "line.git"); git(repo, "fetch", "-q", "--no-tags", str(Path(inbox) / "line.bundle"), "refs/heads/line:refs/heads/line")
    if git(repo, "rev-parse", "refs/heads/line").strip() != job["line"] or not is_in(repo, job["base"], job["line"]): raise Broken("the job doesn't fit its line")
    return repo, job


# ---- the limits of an order: the checker looks at them, and later the two stations that write look again for themselves
def lock_ordinary(new):
    if out := [n[:80] for n, (m, _) in new.items() if m not in ("100644", "100755") or not plain(n)]: raise Failed(f"not an ordinary file: {', '.join(map(ascii, out))}")
def lock_paths(o, old, new):
    if out := sorted(n for n in {*old, *new} if old.get(n) != new.get(n) and n not in o["files"]): raise Failed(f"changed outside the order: {', '.join(out)}"[:1500])
    if old == new: raise Failed("nothing new in it")
def lock_protected(old, new):
    if out := sorted(n for n in {*old, *new} if old.get(n) != new.get(n) and PROTECTED.search(n)): raise Person(f"changes a protection, only by hand: {', '.join(out)}"[:1500])
def lock_readable(old, new):
    """A person and the reviewer have to see exactly the program that runs, and it must be possible to read all of it."""
    changed = {n: c for n, (_, c) in new.items() if old.get(n) != new[n]}
    if sum(map(len, changed.values())) > MOST_TEXT: raise Failed(f"more than {MOST_TEXT} characters are too much to read at once: deliver smaller pieces")
    for n in {*old, *new}:
        if old.get(n) != new.get(n) and n in old:
            try: old[n][1].decode("utf-8")
            except UnicodeDecodeError: raise Person(f"{n} wasn't a text before, so the change can't be shown: only by hand")
    for n, c in changed.items():
        try: text = c.decode("utf-8")
        except UnicodeDecodeError: raise Failed(f"{n} isn't a text")
        if LINE_ENDS.search(text): raise Failed(f"{n}: a sign that ends a line for some programs and not for others")
        for i, line in enumerate(text.split("\n"), 1):
            if signs := unseen(line): raise Failed(f"{n}, line {i}: signs that nobody sees ({', '.join(signs)[:100]}); if they are needed, write them as an escape")


class Check:
    def __init__(self, inbox, work, control=CONTROL, scanners=None, hidden=None):
        self.inbox, self.work, self.control, self.scanners, self.limit = Path(inbox), Path(work).resolve(), Path(control), scanners, LIMIT
        self.work.mkdir(parents=True, exist_ok=True); self.room, self.orders, self.findings = Room(self.work / "rooms", config(control).get("image", "")), orders(control), []; self.hidden = examples(hidden, control)
        self.lock_ordinary, self.lock_paths, self.lock_protected, self.lock_readable = lock_ordinary, lock_paths, lock_protected, lock_readable

    def run(self):
        """Gives the result as plain data. A fault of the control side stops everything. A delivery that breaks the checker stops only its own order."""
        said = {"id": "", "verdict": "ok", "why": "", "number": "", "program": program(self.control)}
        try:
            self.lock_room(); repo, job = unpack(self.inbox, self.work); said["id"] = job["id"]
            try: said["number"] = self.check(repo, job)
            except (Failed, Again) as e: said.update(verdict="failed" if isinstance(e, Failed) else "again", why=str(e))
            except Trouble as e: said.update(verdict="trouble", why=str(e))
            except Read as e: said.update(verdict="read", why=str(e), number=e.number)
            except Person as e: said.update(verdict="person", why=str(e))
            except Broken: raise
            except Exception as e: said.update(verdict="person", why=f"this delivery broke the checker: {type(e).__name__}: {str(e)[:300]}")
        except (Refused, Broken) as e: said.update(verdict="stop", why=f"the checker isn't in order: {e}")
        return {**said, "findings": self.findings}

    def check(self, repo, job):
        o = self.orders[job["order"]]; self.lock_has_examples(job["order"]); self.lock_arrival(repo, job)
        try: git(repo, "fetch", "-q", "--no-tags", str(self.inbox / "delivery.bundle"), "refs/heads/delivery:refs/heads/delivery")
        except RuntimeError as e: raise Failed(f"the delivery can't be read: {e}")
        if git(repo, "rev-parse", "refs/heads/delivery").strip() != job["commit"]: raise Broken("the job doesn't fit its delivery")
        old, new = together(repo, job["line"], job["commit"])
        self.lock_ordinary(new); self.lock_paths(o, old, new); self.lock_protected(old, new); self.lock_readable(old, new); self.lock_test_tools(old, new)
        number = number_of(job["order"], job["line"], old, new); self.lock_places(); self.lock_read(job, number)      # up to here nothing of the delivery has run
        self.lock_old_tests(old, new); self.lock_new_tests(new); self.lock_examples(job["order"], new, job["done"]); return number

    def lock_room(self): print(f"the closed room proved itself, these ways out were tried: {', '.join(self.room.prove())}", flush=True)      # names, no number: GitHub blackens every number that is also a line of a secret
    def lock_has_examples(self, order):
        """Only what is compared outside the closed room can't be forged in it. So no order goes on without its own hidden examples."""
        if not self.hidden.get(order): raise Person("this order has no hidden examples: write them first and enter their new number in the settings")

    # ---- looking without running
    def lock_arrival(self, repo, job):
        """The arrival check looks at every commit of the delivery, not only at the last state."""
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.work), "LC_ALL": "C.UTF-8", "ARRIVALS": str(self.work / "arrivals"), **({"SCANNERS": str(self.scanners)} if self.scanners else {})}
        if (self.inbox / "delivery.bundle").stat().st_size > MAX_BUNDLE: raise Failed("the delivery is too large")
        try: r = subprocess.run([sys.executable, "-I", "-B", str(HERE / "arrive.py"), "check", str(self.inbox / "delivery.bundle"), "--repo", str(repo), "--base", job["base"]], env=env, capture_output=True, text=True, errors="replace", timeout=self.limit)
        except subprocess.TimeoutExpired: raise Trouble("the arrival check took too long")
        lines = r.stdout.splitlines(); self.findings = [l for l in lines if l.startswith(("STOP  ", "READ FIRST  "))]
        if r.returncode == 4 and (stops := [l for l in self.findings if l.startswith("STOP")]) and all(map(BROKEN_TOOL.match, stops)): raise Trouble("; ".join(stops)[:1500])
        if r.returncode == 4 and lines[0] == "verdict: STOP": raise Failed("; ".join(self.findings)[:1500])
        if any(SCANNERS.match(l) for l in self.findings): raise Failed("a password or key lies in the work, perhaps in an earlier commit: start a new branch without it")
        if r.returncode != 3 or lines[0] not in ("verdict: READ FIRST", "verdict: NOTHING KNOWN FOUND"): raise Person(f"the arrival check couldn't read this delivery: {r.stdout[-200:]}{r.stderr[-300:]}")
        if f"head: {job['commit']}" not in lines: raise Broken("the arrival check looked at something else")
        self.findings += self.places(self.work / "arrivals")
    def places(self, folder):
        """What the scanners say about their finds, so that a person sees the place and not only the name of a file."""
        out = []
        for tool in ("semgrep", "bandit", "osv"):
            if not any(l == f"READ FIRST  {tool} found something: {tool}.txt" for l in self.findings): continue
            said = "\n".join(f.read_text(errors="replace") for f in sorted(folder.glob(f"*/{tool}.txt"))); lines = [" ".join("".join(c if c.isprintable() else " " for c in l).split()) for l in said.splitlines() if not l.startswith("Run started")]
            text = " / ".join(l for l in lines if re.search(r"\w", l)); text = text[:3900] + " ... there is more, cut off here" if len(text) > 4000 else text; out += [f"READ FIRST  {tool} says: {text[i:i + 400]}" for i in range(0, min(len(text), 4000), 400)]
        return out
    def lock_test_tools(self, old, new):
        """Program code has no business with the tools that test it, with its own output or with what 'equal' means: it could blunt the tests or write their report."""
        more = []
        for n, (_, text) in sorted(new.items()):
            if old.get(n) == new[n] or not n.endswith(".py"): continue
            if not n.startswith("tests/") and TEST_TOOLS.search(text): more.append(f"READ FIRST  {n}: touches the test tools or the meaning of equal")
            more += [f"READ FIRST  {n}: {what} (line {line})" for line, what in reaches(text)]
        self.findings = [*more, *self.findings]
    def lock_places(self):
        if len(self.findings) > MOST_PLACES or any(len(f) > 500 for f in self.findings): raise Failed(f"{len(self.findings)} places to read are too many, or one is too long: deliver smaller pieces")
    def lock_read(self, job, number):
        """A person has to read the named places before anything runs. Their biometric "read" counts for exactly this number and these places."""
        hard = [l for l in self.findings if not TO_REVIEWER.match(l)]
        if hard and (job.get("read") or {}).get(number) != places_of(hard, program(self.control)): raise Read("\n".join(hard), number)

    # ---- running, only in the closed room
    def tests(self, files):
        """All tests of these files with our own runner. Raises Failed unless they really ran and passed.
        Delivered code runs beside the runner, so a very elaborate forgery stays possible: the examples and the reviewer count beside it."""
        runner, word = f"_{secrets.token_hex(6)}.py", secrets.token_hex(16); f = self.room.lay_out({**files, runner: ("100644", (HERE / "run_tests.py").read_bytes())})
        try: code, said = self.room.run(f, ["-s", "-E", "-B", "-P", "{room}/" + runner], json.dumps({"word": word}).encode(), seconds=30)
        finally: shutil.rmtree(f)
        if code != 0: raise Failed(f"a test fails ({code}): {said[-600:].decode('utf-8', 'replace')}")
        self.lock_word(said, word, sum(isinstance(x, ast.FunctionDef) and x.name.startswith("test") for n, (_, text) in files.items() if n.startswith("tests/") and n.endswith(".py") for x in ast.walk(ast.parse(text))))
    def lock_word(self, said, word, expected):
        try: r = json.loads(said.decode("utf-8", "replace").strip().splitlines()[-1]); good = r["word"] == word and all(type(r[k]) is int for k in ("ran", "skipped", "bad", "must_fail"))
        except (ValueError, IndexError, KeyError, TypeError, RecursionError): good = False
        if not good: raise Failed("the tests didn't run to the end")
        if r["ran"] < expected or r["skipped"] or r["bad"]: raise Failed(f"only {r['ran'] - r['skipped'] - r['bad']} of {expected} tests ran and passed")
        if r["same"] is not True or r["must_fail"] != 3: raise Failed("the test tool was changed by the delivered code")
    def lock_old_tests(self, old, new):
        """The tests of the known line, from our own copy, against the new code."""
        self.tests({**{n: c for n, c in new.items() if not n.startswith("tests/")}, **{n: c for n, c in old.items() if n.startswith("tests/")}})
    def lock_new_tests(self, new): self.tests(new)
    def lock_examples(self, order, new, done):
        """Fixed before the building starts, never shown to the builder. The answers are compared out here, so what the program says about itself doesn't count.
        The examples of the known version and of every finished order stay in force for all later versions."""
        wanted = [e for n, x in self.hidden.items() if n in ("_known", order) or n in done for e in x]; files = {n: c for n, c in new.items() if not n.startswith("tests/")}
        for i, (name, question, answer) in enumerate(wanted, 1):
            f = self.room.lay_out(files)
            try: code, said = self.room.run(f, ["-s", "-E", "-B", "-m", name.removesuffix(".py").replace("/", ".")], json.dumps(question).encode())
            finally: shutil.rmtree(f)
            try: good = code == 0 and json.dumps(json.loads(said), sort_keys=True) == json.dumps(answer, sort_keys=True)
            except (ValueError, RecursionError): good = False
            if not good: raise Failed(f"hidden example {i} of {len(wanted)} gives a wrong result")


class Read(Person):
    def __init__(self, why, number): super().__init__(why); self.number = number
