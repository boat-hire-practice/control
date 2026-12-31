"""The memory of the control side: the branch `records` of the control repository. One change is one commit.

If two runs want to change something at the same moment, only one commit fits; the other one reads again and decides again.
So a release can be used once, and two runs can't both believe that they are alone.

  orders.json              every order: status (open, read, review, release, uploading, done, person, stopped), attempts, the last reason
  seen/ORDER/COMMIT.json   a delivery that was looked at already; seen/verdict/COMMIT.json: a verdict
  versions/NUMBER.json     what was checked, with which result
  asks/ID.json             a question to a person; used/ID.json: it was answered. open.json: the list for the release page
  day/DATE.json            checks on that day; notices.json: what doesn't work at the moment, and since when
  check.json, upload.json  a run that hasn't ended; STOP.json: the emergency stop
"""
import json, secrets, time
from .base import *
from .github import Conflict

BRANCH = "records"


class View:
    """The state at one moment, plus the changes that are wanted."""
    def __init__(self, repo, known):
        self.repo, self.known, self.new = repo, known, {}; self.at = repo.head(BRANCH); self.there = repo.tree(self.at) if self.at else {}
    def has(self, path): return self.new[path] is not None if path in self.new else path in self.there
    def text(self, path):
        blob = self.there[path][1]
        if blob not in self.known: self.known[blob] = self.repo.blob(blob)      # the same number is always the same content
        return self.known[blob]
    def get(self, path, default=None):
        if not self.has(path): return default
        return json.loads(self.new[path] if path in self.new else self.text(path))
    def names(self, folder): return sorted(n for n in {*self.there, *self.new} if n.startswith(folder + "/") and self.has(n))
    def put(self, path, value): self.new[path] = json.dumps(value, indent=1, sort_keys=True).encode()
    def create(self, path, value, why):
        if self.has(path): raise Refused(why)
        self.put(path, value)
    def drop(self, path):
        if self.has(path): self.new[path] = None

    # ---- orders
    def orders(self): return self.get("orders.json", {})
    def order(self, name): return {"status": "open", "failed": 0, "again": 0, "why": "", **self.orders().get(name, {})}
    def note(self, name, **new): self.put("orders.json", {**self.orders(), name: {**self.order(name), **new, "at": int(time.time())}})
    def done(self): return {n for n, o in self.orders().items() if o["status"] == "done"}
    def failed(self, name, why):
        n = self.order(name)["failed"] + 1                       # the first attempt and three corrections
        self.note(name, failed=n, status="stopped" if n > CORRECTIONS else "open", why=why[:2000])
    def again(self, name, why):
        """Not the fault of the work. It doesn't count as a failed attempt, but it can't go on for ever either."""
        n = self.order(name)["again"] + 1; self.note(name, again=n, status="person" if n > AGAIN else "open", why=why[:2000])

    def person(self, name, why, redo=False):
        """This order waits for a person. redo: after their "go on" the same delivery is looked at again, because the fault wasn't its own."""
        self.note(name, status="person", why=why[:2000], redo=redo)

    # ---- questions to a person
    def ask(self, kind, number, about):
        """One open question per number and kind; one that is too old is asked anew."""
        for path in self.names("asks"):
            a = self.get(path)
            if a["kind"] == kind and a["number"] == number and a["until"] > time.time() and not self.has(f"used/{a['id']}.json"): return a
        a = {"id": secrets.token_hex(16), "kind": kind, "number": number, "until": int(time.time()) + VALID, "about": about}
        self.put(f"asks/{a['id']}.json", a); return a
    def list_open(self):
        """The list that the release page shows. It decides nothing: the upload looks at the questions themselves."""
        now, out = time.time(), []
        for path in self.names("asks"):
            if self.has("used/" + path[5:]): self.drop(path)                    # answered; the mark in used/ stays
            elif (a := self.get(path))["until"] <= now: self.drop(path)
            else: out.append(a)
        self.put("open.json", {"asks": out, "orders": {n: {k: o.get(k) for k in ("status", "failed", "why")} for n, o in self.orders().items()}, "stopped": self.has("STOP.json"), "notices": sorted(t for t, since in self.get("notices.json", {}).items() if now - since >= NOTICE), "running": self.has("check.json") or self.has("upload.json")})


class Records:
    def __init__(self, repo): self.repo, self.known = repo, {}
    def view(self): return View(self.repo, self.known)
    def change(self, what, message):
        """what(view) wants changes or raises Refused. It is asked again if somebody else was faster, so it never decides on old notes."""
        for turn in range(8):
            v = self.view(); result = what(v); v.list_open()
            wanted = {n: None if c is None else ("100644", c) for n, c in v.new.items() if (n in v.there if c is None else n not in v.there or v.text(n) != c)}
            if not wanted: return result
            try: self.repo.commit(BRANCH, v.at, wanted, f"{message}\n\n{secrets.token_hex(16)}"); return result      # two machines that write the same in the same second would otherwise make one and the same commit, and both would believe they were first
            except Conflict: time.sleep(0.2 * 2**min(turn, 4) * (0.5 + secrets.randbelow(100) / 100))
        raise RuntimeError("the notes couldn't be written")
