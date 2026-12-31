"""python3 -m chain STEP      The steps that the workflows start, one per machine.

  line           brings main and the stages to the workshop   a key only for the workshop
  messages       orders, verdicts, questions                  control repository and messenger
  collect IN     takes the next delivery                      control repository
  check IN OUT   checks it in the closed room                 no key at all; EXAMPLES names the file with the hidden examples
  record OUT     notes the result                             control repository
  answered       an answer from the release page, "back", or the stop      control repository
  upload         puts a released version into the target, or finishes an upload that broke off      the only step with the target's key
"""
import json, os, sys
from pathlib import Path
from .base import Broken, Refused


def tell(name, value):
    if f := os.environ.get("GITHUB_OUTPUT"):
        with open(f, "a") as o: o.write(f"{name}={value}\n")
    print(f"{name}: {value}")


def main(step, *folders):
    tokens = {k: os.environ.get(f"TOKEN_{k.upper()}", "") for k in ("control", "messenger", "target")}
    if step == "check":
        if any(tokens.values()): raise SystemExit("a key lies on the machine that runs delivered code: nothing is checked")
        from .check import Check
        inbox, out = map(Path, folders); out.mkdir(parents=True, exist_ok=True); hidden = Path(os.environ["EXAMPLES"])
        c = Check(inbox, out / "work", scanners=os.environ.get("SCANNERS"), hidden=hidden); hidden.unlink(); result = c.run()      # nothing hidden is left when delivered code runs
        (out / "result.json").write_text(json.dumps(result)); return tell("verdict", result["verdict"])
    from .stations import ISSUE, Chain
    chain = Chain(tokens)
    if step == "line": chain.bring_line(); return tell("line", "brought")
    if step == "messages":
        if bad := chain.messages(): raise Refused(" ".join(bad))
        return tell("messages", "done")
    if step == "collect": Path(folders[0]).mkdir(parents=True, exist_ok=True); return tell("order", chain.collect(folders[0]) or "")
    if step == "record": return tell("verdict", chain.record(folders[0]))
    issue = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["issue"]; chain.lock_member(issue["user"]["id"])      # read from the file, never put into a command
    if step not in ("answered", "upload"): raise SystemExit(__doc__)
    what = issue["title"].strip().lower() if step == "answered" else ""
    try:
        if what == "stop": chain.stop(issue["user"]["login"]); chain.notes.answer(issue["number"], "Everything is stopped. It goes on only with a biometric release."); return tell("kind", "stop")
        answer = read(issue["body"] or "", ISSUE)
        if what == "back": order = chain.back(answer); chain.notes.answer(issue["number"], f"Sent back: {order}."); return tell("kind", "back")
        if step == "answered":
            kind = chain.answered(answer)
            if kind not in ("release", "finish"): chain.notes.answer(issue["number"], f"Accepted: {kind}.")
            return tell("kind", kind)
        commit, request = chain.upload(answer)
        if not commit: chain.notes.answer(issue["number"], "The broken upload hadn't changed anything. The version waits for a new release."); return tell("commit", "none")
        chain.notes.answer(issue["number"], f"Uploaded as {commit[:12]}." + (f" The stage is complete: pull request {request}." if request else "")); return tell("commit", commit)
    except Exception as e:
        # an issue can be read by everybody: only our own words go there, never the text of an unknown error, which could quote a key
        kind = f"{type(e).__name__}: {e}" if isinstance(e, Broken) else type(e).__name__
        said = f"Not accepted: {e}. Nothing was uploaded." if isinstance(e, Refused) else f"NOT STOPPED ({kind}). Try again, or switch off the workflows in the settings of this repository." if what == "stop" else f"This broke off ({kind}). Look at the release page: if an upload was at work, it asks there how to go on."
        try: chain.notes.answer(issue["number"], said)
        except Exception as x: print(f"the answer couldn't be written: {x}")
        raise e
def read(text, most):
    if len(text) > most: raise Refused("too long")
    try: return json.loads(text[text.find("{"):text.rfind("}") + 1])
    except (ValueError, RecursionError): raise Refused("no readable release")


if __name__ == "__main__":
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    try: main(*sys.argv[1:])
    except Refused as e: print(f"refused: {e}"); raise SystemExit(3)
