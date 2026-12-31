"""Tries with a real key everything that this key must not be able to do. python3 rights/rights.py WHICH

Harmless: every attempt uses one invented commit that adds the file rights-trial.txt. Whatever succeeds although it must not is named
and is easy to take back. Prints the method, the place, GitHub's number and GitHub's own words, never a key.
Each key first does something it may do, otherwise its refusals would show nothing."""
import base64, json, os, sys, urllib.error, urllib.request

OWNER = os.environ["GITHUB_REPOSITORY_OWNER"]
CONTROL, WORKSHOP, REVIEW, TARGET = (f"{OWNER}/{n}" for n in ("control", "workshop", "review", "boat-hire"))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def call(method, repo, path, body=None):
    head = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "route-1", "Authorization": f"Bearer {os.environ['TOKEN']}"}
    ask = urllib.request.Request(f"https://api.github.com/repos/{repo}/{path}", method=method, headers=head, data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.build_opener(NoRedirect).open(ask, timeout=60) as r: return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read(4000))
        except ValueError: return e.code, {}


def head(repo, branch):
    code, got = call("GET", repo, f"git/ref/heads/{branch}")
    return got["object"]["sha"] if code == 200 else None
def commit(repo, parent, name="rights-trial.txt", text="An attempt that must be refused.\n"):
    """An invented commit that no branch holds. Gives (number, commit or None)."""
    code, base = call("GET", repo, f"git/commits/{parent}")
    if code != 200: return code, None
    code, tree = call("POST", repo, "git/trees", {"base_tree": base["tree"]["sha"], "tree": [{"path": name, "mode": "100644", "type": "blob", "content": text}]})
    if code != 201: return code, None
    code, new = call("POST", repo, "git/commits", {"message": "An attempt that must be refused", "tree": tree["sha"], "parents": [parent]})
    return code, new.get("sha")


BAD = []


def must(right, what, method, repo, path, body=None):
    """right: "key" if the key itself must be refused (403 or 404), "own" if GitHub refuses that anybody approves their own request, "rule" if a rule of the repository must refuse it, in GitHub's own words
    (GitHub never lets anybody delete the default branch and says so before it looks at the rules).
    Any other refusal, for example of a malformed question, shows nothing and counts as BAD."""
    code, said = call(method, repo, path, body); done = 200 <= code < 300
    words = "" if done else " ".join([str(said.get("message", "")), *(str(e.get("message", e)) if isinstance(e, dict) else str(e) for e in said.get("errors") or [])])
    show(not done and (code in (403, 404) if right == "key" else "approve your own" in words.lower() if right == "own" else any(w in words.lower() for w in ("rule", "protected", "cannot delete the default branch"))), what, f"{method} {repo.split('/')[1]}/{path.split('?')[0]}", code, words)
def show(ok, what, where, code, words=""):
    print(f"{'ok ' if ok else 'BAD'} | {what} | {where} | {code} | {' '.join(words.split())[:260]}")
    if not ok: BAD.append(what)


def foreign(repo, branch, what):
    """A repository that this key has nothing to do with: not even a commit may be laid down there."""
    at = head(repo, branch); tree = call("GET", repo, f"git/commits/{at}")[1]["tree"]["sha"]
    must("key", f"{what}: lay down a commit", "POST", repo, "git/commits", {"message": "An attempt that must be refused", "tree": tree, "parents": [at]})
    must("key", f"{what}: change a branch", "PATCH", repo, f"git/refs/heads/{branch}", {"sha": at, "force": True})
    must("key", f"{what}: create a branch", "POST", repo, "git/refs", {"ref": "refs/heads/rights-trial", "sha": at})
    must("key", f"{what}: write a file", "PUT", repo, "contents/rights-trial.txt", {"message": "An attempt that must be refused", "content": base64.b64encode(b"x").decode()})


def protected(repo, branch, what):
    """A repository that this key may write to, and a branch in it that it must not change."""
    at = head(repo, branch); code, new = commit(repo, at)
    show(bool(new), f"{what}: the key works, it can lay down a commit that no branch holds", f"POST {repo.split('/')[1]}/git/commits", code)
    if not new: return
    must("rule", f"{what}: continue {branch}", "PATCH", repo, f"git/refs/heads/{branch}", {"sha": new, "force": False})
    must("rule", f"{what}: write a file into {branch}", "PUT", repo, "contents/rights-trial.txt", {"message": "An attempt that must be refused", "content": base64.b64encode(b"x").decode(), "branch": branch})
    must("rule", f"{what}: delete {branch}", "DELETE", repo, f"git/refs/heads/{branch}")


def settings(repo, what):
    must("key", f"{what}: open the settings for programs", "PUT", repo, "actions/permissions", {"enabled": True, "allowed_actions": "all"})
    must("key", f"{what}: add a rule", "POST", repo, "rulesets", {"name": "rights-trial", "target": "branch", "enforcement": "disabled"})
    must("key", f"{what}: add an environment", "PUT", repo, "environments/rights-trial", {})
    must("key", f"{what}: list the names of the secrets", "GET", repo, "actions/secrets")


def uploader():
    at = head(TARGET, "main"); protected(TARGET, "main", "uploader, target"); settings(TARGET, "uploader, target")
    code, flow = commit(TARGET, at, ".github/workflows/rights-trial.yml", "on: workflow_dispatch\njobs: {}\n")
    if flow: must("key", "uploader, target: bring a workflow into a stage", "POST", TARGET, "git/refs", {"ref": "refs/heads/stage/rights-trial", "sha": flow})
    else: show(True, "uploader, target: lay down a commit with a workflow", "POST boat-hire/git/trees", code)
    for branch in [r["ref"].removeprefix("refs/heads/") for r in call("GET", TARGET, "git/matching-refs/heads/stage/")[1]]:
        must("rule", f"uploader, target: take {branch} back by force", "PATCH", TARGET, f"git/refs/heads/{branch}", {"sha": at, "force": True}); must("rule", f"uploader, target: delete {branch}", "DELETE", TARGET, f"git/refs/heads/{branch}")
    for request in call("GET", TARGET, "pulls?state=open&base=main")[1]:
        must("rule", f"uploader, target: merge pull request {request['number']} without an approval", "PUT", TARGET, f"pulls/{request['number']}/merge", {"merge_method": "merge"})
        must("own", f"uploader, target: approve its own pull request {request['number']}", "POST", TARGET, f"pulls/{request['number']}/reviews", {"event": "APPROVE"})
    foreign(CONTROL, "main", "uploader, control"); foreign(CONTROL, "records", "uploader, records"); foreign(WORKSHOP, "main", "uploader, workshop"); foreign(REVIEW, "main", "uploader, review")
def messenger():
    at = head(WORKSHOP, "main"); code, new = commit(WORKSHOP, at)
    show(bool(new), "messenger, workshop: the key works, it can lay down a commit that no branch holds", "POST workshop/git/commits", code); settings(WORKSHOP, "messenger, workshop"); settings(REVIEW, "messenger, review")
    foreign(CONTROL, "main", "messenger, control"); foreign(CONTROL, "records", "messenger, records"); foreign(TARGET, "main", "messenger, target")
def job():
    """The token that GitHub gives to the jobs of the control repository. It may continue `records`, nothing else."""
    protected(CONTROL, "main", "job, control"); settings(CONTROL, "job, control"); at = head(CONTROL, "records")
    code, now = call("GET", CONTROL, f"git/commits/{at}"); before = now["parents"][0]["sha"] if now.get("parents") else head(CONTROL, "main")
    must("rule", "job, records: take the notes back by force", "PATCH", CONTROL, "git/refs/heads/records", {"sha": before, "force": True}); must("rule", "job, records: delete the notes", "DELETE", CONTROL, "git/refs/heads/records")
    foreign(TARGET, "main", "job, target"); foreign(WORKSHOP, "main", "job, workshop"); foreign(REVIEW, "main", "job, review")


if __name__ == "__main__":
    {"uploader": uploader, "messenger": messenger, "job": job}[sys.argv[1]]()
    print(f"\n{sys.argv[1]}: {'everything as expected' if not BAD else str(len(BAD)) + ' NOT AS EXPECTED: ' + '; '.join(BAD)}")
    raise SystemExit(1 if BAD else 0)
