"""One repository at GitHub, over its documented interface. Only what the stations need, nothing that changes settings."""
import base64, json, re, time, urllib.error, urllib.request
from .base import hide

API = "https://api.github.com"
UNSEEN = "It isn't there, or it is private and the key for reading is missing or doesn't reach it."      # GitHub answers both with 404, on purpose


class Conflict(Exception): "Somebody else was faster: read again, decide again."
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None                  # a token never follows to another address


class Repo:
    def __init__(self, name, token="", api=API):
        if not (api == API or api.startswith("http://127.0.0.1:")): raise ValueError("another address than GitHub's")
        self.lock_key(token); self.name, self.token, self.api = name, token, api
        self.open = urllib.request.build_opener(NoRedirect, urllib.request.ProxyHandler({}) if api != API else urllib.request.ProxyHandler()).open

    def lock_key(self, token):
        """Python would quote a key with a line end in its own error text."""
        if token and not re.fullmatch(r"[!-~]+", token): raise ValueError("a key with signs that no key has")
    def lock_quote(self, text): return hide(text, self.token)

    def call(self, method, path, body=None, missing=False):
        head = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "route-1", **({"Authorization": f"Bearer {self.token}"} if self.token else {})}
        ask = urllib.request.Request(f"{self.api}/repos/{self.name}/{path}", method=method, headers=head, data=None if body is None else json.dumps(body).encode())
        for turn in range(4 if method == "GET" else 1):          # reading may be repeated, writing never
            try:
                with self.open(ask, timeout=60) as r: return json.loads(r.read() or b"null")
            except urllib.error.HTTPError as e:
                if e.code < 500 or method != "GET" or turn == 3: return self.no(e, method, path, missing)
            except (urllib.error.URLError, TimeoutError) as e:
                if method != "GET" or turn == 3: raise RuntimeError(f"GitHub can't be reached: {e}") from None
            time.sleep(2**turn)
    def no(self, e, method, path, missing):
        said = self.lock_quote(e.read(2000).decode(errors="replace"))
        if e.code == 404 and missing: return None
        if e.code in (409, 422) and method in ("PATCH", "POST") and path.startswith("git/refs"): raise Conflict(said)
        raise RuntimeError(f"GitHub {e.code} at {method} {self.name}/{path.split('?')[0]}: {said[:300]}{' ' + UNSEEN if e.code == 404 and method == 'GET' else ''}") from None

    # ---- read
    def branches(self, start=""):
        """Branches whose names begin like this. At most a thousand, so a flood of them can't use up our requests."""
        out = {}
        for page in range(1, 11):
            new = {r["ref"].removeprefix("refs/heads/"): r["object"]["sha"] for r in self.call("GET", f"git/matching-refs/heads/{start}?per_page=100&page={page}")}
            if new.items() <= out.items(): break
            out.update(new)
            if len(new) < 100: break
        return out
    def head(self, branch):
        got = self.call("GET", f"git/ref/heads/{branch}", missing=True); return got["object"]["sha"] if got else None
    def holds(self, branch, other):
        """Does this branch contain everything of the other one?"""
        return self.call("GET", f"compare/{other}...{branch}")["status"] in ("ahead", "identical")
    def tree(self, commit):
        """{name: (right, blob)} of a commit."""
        got = self.call("GET", f"git/trees/{self.call('GET', f'git/commits/{commit}')['tree']['sha']}?recursive=1")
        if got["truncated"]: raise RuntimeError("too many files for one answer")
        return {e["path"]: (e["mode"], e["sha"]) for e in got["tree"] if e["type"] != "tree"}
    def folder(self, commit, name):
        """{name: (right, blob, size)} of the files right in one folder. Never reads the rest, however large it is."""
        look = lambda tree: self.call("GET", f"git/trees/{tree}")["tree"]; top = look(self.call("GET", f"git/commits/{commit}")["tree"]["sha"])
        inner = next((e["sha"] for e in top if e["path"] == name and e["type"] == "tree"), None)
        return {e["path"]: (e["mode"], e["sha"], e.get("size", 0)) for e in look(inner) if e["type"] == "blob"} if inner else {}
    def blob(self, sha): return base64.b64decode(self.call("GET", f"git/blobs/{sha}")["content"])

    # ---- write: always one commit that continues what was read, never by force
    def commit(self, branch, parent, changes, message):
        """changes: {name: (right, content) or None}. Raises Conflict if the branch isn't at parent any more."""
        base = self.call("GET", f"git/commits/{parent}")["tree"]["sha"] if parent else None
        entries = [{"path": n, "type": "blob", "mode": v[0] if v else "100644", "sha": self.call("POST", "git/blobs", {"content": base64.b64encode(v[1]).decode(), "encoding": "base64"})["sha"] if v else None} for n, v in sorted(changes.items())]
        tree = self.call("POST", "git/trees", {**({"base_tree": base} if base else {}), "tree": entries})["sha"]
        new = self.call("POST", "git/commits", {"message": message, "tree": tree, "parents": [parent] if parent else []})["sha"]
        if self.head(branch) is None: self.call("POST", "git/refs", {"ref": f"refs/heads/{branch}", "sha": new})
        else: self.call("PATCH", f"git/refs/heads/{branch}", {"sha": new, "force": False})
        return new
    def pull_request(self, head, base, title, body):
        """There is one open request per branch. If it exists already, that one."""
        if there := self.call("GET", f"pulls?state=open&base={base}&head={self.name.split('/')[0]}:{head}"): return there[0]["number"]
        return self.call("POST", "pulls", {"head": head, "base": base, "title": title, "body": body})["number"]
    def answer(self, issue, text):
        self.call("POST", f"issues/{issue}/comments", {"body": text}); self.call("PATCH", f"issues/{issue}", {"state": "closed"})
