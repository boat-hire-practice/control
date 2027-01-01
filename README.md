# Control repository

Fixed programs without AI that stand between building agents and a target repository. No agent can write here.

| Folder | Content |
| --- | --- |
| `chain/` | The stations: collect, check, record, messages, release, upload. Python from the standard library only |
| `orders/` | What is to be built, one file per order. The hidden examples lie elsewhere; `config.json` holds only their number |
| `page/` | The release page. It calculates the number of a version itself; a person's own device signs exactly that number and what is shown with it |
| `scanners/` | The free scanners and the container of the closed room, in fixed versions with fixed checksums |
| `.github/workflows/` | One machine per station, each with only the rights it needs |

**Public or private:** if `workshop`, `review`, the target and this repository are private, the programs read `workshop` and the target with a key of their own, `reader`, that may only read these two. Without the variable `READER_ID` everything is read without a key, as in public repositories. The machine that runs delivered code never gets a key, and refuses to work if one lies there. The release page can't read a private repository yet.

The branch `records` is the memory: every decision is one commit. `config.json` names the repositories and the accounts that are listened to, `people.json` the devices that may release and what each may do.

**Stop everything:** open an issue with the title `stop`, or use the link on the release page. Going on needs a biometric release.
**Say no:** the release page sends a version back to the builder, with a reason. That needs no biometric release, because it lets nothing through.

**What counts as evidence:** the hidden examples, because their answers are compared outside the closed room. The tests of a delivery run beside the delivered code, so a clever program could forge their report. Therefore no order is taken without hidden examples, and the reviewer and the releasing person read every changed line.
