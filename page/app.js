// The release page. It believes nothing: it calculates the number of the version itself from what it shows,
// and the device signs exactly this number. All texts are put in as text, never as page code.
const $ = id => document.getElementById(id), text = new TextEncoder();
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, "0")).join("");
const sha = async s => hex(await crypto.subtle.digest("SHA-256", typeof s === "string" ? text.encode(s) : s));
const b64 = b => btoa(String.fromCharCode(...new Uint8Array(b)));
const b64url = b => b64(b).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
const make = (tag, words, cls) => { const e = document.createElement(tag); if (words !== undefined) e.textContent = words; if (cls) e.className = cls; return e; };
const KINDS = {
  release: ["Release", "Release this version", "Your release puts exactly this version on the branch of its stage. Main stays as it is."],
  read: ["Read first", "I have read it, go on", "A person must read a few places before anything of this version runs. Nothing is uploaded yet."],
  "go-on": ["Go on", "Go on", "Work has stopped and waits for a person. Look at the reason before you let it go on."] };
/** The way of a version, and where a person decides on it. */
const WAY = { read: ["Built", "You read", "Tested", "Reviewed", "Released"], release: ["Built", "Checked", "Reviewed", "You release"] }, HERE = { read: 1, release: 3 };
/** What a note of the check means, in plain words. The note itself always stands next to it. */
const MEANS = [[/: a new test: /, "A test is new. Whether it is a good one is for the reviewer to judge."], [/unittest\.mock/, "The test puts a stand-in in place of a real part. Look whether it still tests the real thing."],
  [/carries extra data: gpgsig$/, "The change carries a signature. Every delivery from the cloud has one."], [/subprocess|os\.system/, "This starts another program. Look which one, and why."], [/socket|urllib|requests|http/, "This may reach the network. Look where to, and why."]];
const STATUS = { open: "is being built", read: "waits for you", review: "is with the reviewer", release: "waits for you", done: "is released", person: "waits for you", stopped: "is stopped" };
let config, chosen, asked, turn = 0, looked = 0;

export async function numberOf(v) {
  const before = await sha(v.before), after = await sha(v.after);
  return sha(`route-1 version\norder ${v.order}\nbase ${v.line}\nbefore ${before}\nafter ${after}\n`);
}
/** Everything else that is shown about a version. The device signs it together with the number. */
export async function sealOf(number, v) {
  return sha(`route-1 seal\nnumber ${number}\nstage ${v.stage}\nprogram ${v.program}\nfindings ${await sha(v.findings.join("\n"))}\nreview ${v.review ?? "-"}\nreasons ${await sha(v.reasons ?? "")}\n`);
}
const lines = m => new Map(m.split("\n").filter(Boolean).map(l => { const [, h, r, n] = l.match(/^([0-9a-f]{64}) (\d{6}) (.+)$/); return [n, `${h} ${r}`]; }));
/** Raises an error unless everything that changes is shown, with exactly the content that the number stands for. */
export async function proven(v, number) {
  if (await numberOf(v) !== number) throw Error("The number doesn't fit the content.");
  const before = lines(v.before), after = lines(v.after), shown = new Map(v.changed.map(c => [c.name, c]));
  const differ = [...new Set([...before.keys(), ...after.keys()])].filter(n => before.get(n) !== after.get(n));
  if (differ.length !== shown.size || shown.size !== v.changed.length || differ.some(n => !shown.has(n))) throw Error("A change isn't shown.");
  for (const c of v.changed) for (const [side, list] of [[c.old, before], [c.new, after]]) {
    const wanted = list.get(c.name)?.split(" ")[0]; if ((side === null) !== (wanted === undefined) || side !== null && await sha(side) !== wanted) throw Error(`${c.name} isn't shown as it is.`);
  }
  for (const n of differ) if (after.has(n) && !ORDINARY.includes(after.get(n).split(" ")[1])) throw Error(`${n} isn't an ordinary file.`);
  for (const c of v.changed) if (UNSEEN.test(c.name + (c.new ?? ""))) throw Error(`${c.name} holds signs that nobody sees.`);
  return differ.map(n => ({ ...shown.get(n), right: (after.get(n) ?? "").split(" ")[1], was: (before.get(n) ?? "").split(" ")[1] }));
}
/** Which lines are new, gone or the same. */
export function compare(old, now) {
  const a = old === null ? [] : old.split("\n"), b = now === null ? [] : now.split("\n"); let s = 0, e = 0;
  while (s < a.length && s < b.length && a[s] === b[s]) s++;
  while (e < a.length - s && e < b.length - s && a[a.length - 1 - e] === b[b.length - 1 - e]) e++;
  const x = a.slice(s, a.length - e), y = b.slice(s, b.length - e), out = a.slice(0, s).map(l => [" ", l]);
  if (x.length * y.length > 4e6) out.push(...x.map(l => ["-", l]), ...y.map(l => ["+", l]));
  else {
    const t = Array.from({ length: x.length + 1 }, () => new Uint32Array(y.length + 1));
    for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) t[i][j] = x[i] === y[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
    for (let i = 0, j = 0; i < x.length || j < y.length;) if (i < x.length && j < y.length && x[i] === y[j]) out.push([" ", x[i++]]), j++; else if (i < x.length && (j === y.length || t[i + 1][j] >= t[i][j + 1])) out.push(["-", x[i++]]); else out.push(["+", y[j++]]);
  }
  return [...out, ...a.slice(a.length - e).map(l => [" ", l])];
}

async function get(path) {
  const r = await fetch(`${config.api ?? "https://api.github.com"}/repos/${config.control}/contents/${path}?ref=records`, { headers: { Accept: "application/vnd.github.raw+json" }, cache: "no-store", credentials: "omit", redirect: "error" });
  if (!r.ok) throw Error(r.status === 404 ? "There are no notes yet." : `GitHub answers ${r.status}. Try again in a few minutes.`);
  return r.json();
}
const issue = (title, body = "") => `https://github.com/${config.control}/issues/new?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
const UNSEEN = /[\p{Cf}\p{Co}\p{Cs}\u2028\u2029\ufe00-\ufe0f]|(?![\t\n])\p{Cc}/u, ORDINARY = ["100644", "100755"];
const until = a => new Date(a.until * 1000).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" });

/** What was ordered, in the words of the order on main. It is only shown. Nothing depends on it, and without it the page works as well. */
async function ordered(name) {
  if (!/^[\w-]{1,60}$/.test(name ?? "")) return null;
  try { const r = await fetch(`${config.api ?? "https://api.github.com"}/repos/${config.control}/contents/orders/${name}.json?ref=main`, { headers: { Accept: "application/vnd.github.raw+json" }, cache: "no-store", credentials: "omit", redirect: "error" }), o = r.ok ? await r.json() : {}; return typeof o.title === "string" && typeof o.text === "string" ? o : null; } catch { return null; }
}

/** When the last check ran and how it ended. A chain that stands still must not look like a quiet one. [words, is it bad?] */
async function last() {
  try {
    const r = await fetch(`${config.api ?? "https://api.github.com"}/repos/${config.control}/actions/workflows/check.yml/runs?branch=main&per_page=5`, { headers: { Accept: "application/vnd.github+json" }, cache: "no-store", credentials: "omit", redirect: "error" });
    if (!r.ok) throw Error(); const runs = (await r.json()).workflow_runs, run = runs.find(x => x.status === "completed"); if (!run) return ["No check has run yet.", false];
    const at = Date.parse(run.updated_at), when = new Date(at).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" });
    if (run.conclusion !== "success" && runs.some(x => x.status !== "completed")) return ["The next check is at work.", false];      // two machines met; the later one goes on
    if (run.conclusion !== "success") return [`The last check (${when}) broke off. Until this is repaired, nothing new arrives here.`, true, Date.now() - at < 600000];
    if (run.event === "schedule" && Date.now() - at > 3600000) return [`No check has run since ${when}. Until this is repaired, nothing new arrives here.`, true];
    return [`Last check: ${when}`, false];
  } catch { return ["When the last check ran can't be seen at the moment.", false]; }
}

/** What was handed in from this device and isn't answered yet: {question: {kind, name, link, at}}. It only changes what this page shows; whether an answer counts is decided at GitHub. */
let memory = {};
function sent() { try { memory = JSON.parse(localStorage.getItem("sent")) ?? {}; } catch { /* without storage it is remembered until the page is closed */ } return { ...memory }; }
/** Fingerprints of the changes that were read on this device. So the page can say why a question comes again. It never answers one. */
const readHere = () => { try { const l = JSON.parse(localStorage.getItem("read")); return Array.isArray(l) ? l : []; } catch { return []; } };
function keep(all) { memory = all; try { localStorage.setItem("sent", JSON.stringify(all)); } catch { /* see above */ } }
/** What became of the answers, in words. What is settled is forgotten, and so is what GitHub hasn't taken after twelve looks (four minutes): then the question can be answered again. */
function settle(open) {
  const all = sent(), says = [];
  for (const [id, x] of Object.entries(all)) {
    const now = open.orders?.[x.name]?.status, asks = open.asks.some(q => q.id === id), works = x.kind === "release" && now !== "done" && (now === "release" || open.running), late = !(Date.now() - x.at < (config.look ?? 20) * 12000);
    if ((asks || works) && !late) continue;
    says.push(asks ? `GitHub hasn't taken your answer for ${x.name}. You can give it again.` : works ? `${x.name} isn't released yet. Look again in a few minutes.` : x.kind !== "release" ? `Your answer for ${x.name} has arrived.` : now === "done" ? `${x.name} is released.` : `${x.name} wasn't released.`); delete all[id];
  }
  if (says.length) keep(all); return says;
}
async function start() {
  if (top !== self) throw Error("This page doesn't work inside another page.");
  config = await (await fetch("config.json", { cache: "no-store" })).json(); $("stop").href = issue("stop", "Stop everything.");
  const [open, ran] = await Promise.all([get("open.json"), last()]); looked = Date.now(); draw(open, ran, settle(open)); follow();
}
let drawn = null;
/** Shows how things stand. busy: a person is answering a question at the moment, and it stays as it is. */
function draw(open, run, says = [], busy = false) {
  drawn = [open, run]; let [ran, bad, justNow] = run; if (bad && justNow && open.running) [ran, bad] = ["An upload is at work. The next check follows it.", false];      // the check only made way for it
  const all = sent(), waits = open.asks.filter(a => !all[a.id]), way = open.asks.filter(a => all[a.id]), n = waits.length, notices = [...(bad ? [ran] : []), ...(open.notices ?? [])];
  $("state").textContent = [...says, open.stopped && "Everything is stopped.", n ? `${n} ${n === 1 ? "question waits" : "questions wait"} for you.` : !way.length && "Nothing waits for you.", way.length && `${n ? way.length : "Your"} answer${way.length === 1 ? " is" : "s are"} on the way.`, way.length && !n && "GitHub needs about a minute.", open.running && !way.length && "A run is at work."].filter(Boolean).join(" ");
  document.body.dataset.state = open.stopped ? "stopped" : n ? "waiting" : "calm";
  $("notices").replaceChildren(...notices.map(t => make("li", t))); $("notices").hidden = !notices.length; $("last").textContent = bad ? "" : ran;
  const card = (a, tag, note) => { const b = make(tag, undefined, "ask"); b.append(make("strong", KINDS[a.kind][0]), make("span", a.about.order ?? a.about.what), make("small", note)); return b; };
  const open1 = waits.map(a => { const b = card(a, "button", `until ${until(a)}`); b.type = "button"; b.onclick = () => show(a, b); if (busy && asked?.id === a.id) b.setAttribute("aria-current", "true"); return b; });
  $("list").replaceChildren(...open1, ...way.map(a => { const b = card(a, "div", "handed in"), l = make("a", "GitHub didn't take it? Open the form again"); b.classList.add("sent"); l.href = all[a.id].link; l.target = "_blank"; l.rel = "noopener noreferrer"; b.append(l); return b; }));
  const orders = Object.entries(open.orders ?? {}); $("orders").replaceChildren(...orders.map(([name, o]) => { const e = make("li"); e.dataset.status = o.status; const gone = way.some(a => a.about.order === name); if (gone) e.dataset.status = "sent"; e.append(make("strong", name), " ", make("span", gone ? "is handed in" : STATUS[o.status] ?? o.status)); return e; })); $("orders-box").hidden = !orders.length;
  $("list").hidden = n === 1 && !way.length; if (busy) return;
  turn++; chosen = asked = null; $("question").hidden = true; if (n === 1) show(waits[0], open1[0], true);      // a single question needs no choice
}
/** The person goes to GitHub with an answer: from now on this question counts as answered here, and the next one comes up. */
function handIn(a, kind, link) {
  if (kind === "read") try { localStorage.setItem("read", JSON.stringify([...readHere(), a.mark].slice(-50))); } catch { /* then it just doesn't say so */ }
  keep({ ...sent(), [a.id]: { kind, name: a.about.order ?? a.about.what, link, at: Date.now() } }); draw(...drawn); scrollTo(0, 0); follow();
}
let following = 0;
/** As long as an answer is on the way, the page looks by itself, more and more rarely. It sends nothing. GitHub allows 60 looks an hour. */
async function follow() {
  const mine = ++following, pause = ms => new Promise(r => setTimeout(r, ms));
  for (const times of [1, 1, 1, 1.5, 3, 3, 4]) {
    if (!Object.keys(sent()).length) return; await pause((config.look ?? 20) * 1000 * times); while (document.hidden) await pause(500); if (mine !== following) return;
    try { const open = await get("open.json"); if (mine !== following) return; const says = settle(open); if (says.length) { const ran = await last(); if (mine === following) draw(open, ran, says, Boolean(asked && open.asks.some(q => q.id === asked.id))); } } catch { /* the next look may reach it */ }
  }
}
function fail(e) { chosen = null; $("facts").replaceChildren(); $("files").replaceChildren(); $("places-box").hidden = $("review-box").hidden = $("way").hidden = $("proof").hidden = $("ordered").hidden = true; $("go").disabled = true; $("back-box").hidden = true; $("said").textContent = e.message; if ($("question").hidden) $("state").textContent = e.message; }
/** Collects and checks everything first and shows it in one go. If another question was chosen in the meantime, nothing of this one appears. */
async function show(a, button, byItself) {
  const mine = ++turn; chosen = null; asked = a; for (const b of $("list").children) b.removeAttribute("aria-current"); button.setAttribute("aria-current", "true");
  const [title, press, meaning] = KINDS[a.kind]; $("question").hidden = false; $("question").dataset.kind = a.kind; $("title").replaceChildren(make("span", `${title}: `, "unseen"), a.about.order ?? a.about.what); $("meaning").textContent = meaning; $("press").textContent = press; $("number").textContent = ""; $("go").hidden = false; $("way").hidden = $("proof").hidden = $("ordered").hidden = true;
  $("go").disabled = true; $("said").textContent = ""; $("hand-in").hidden = $("back-box").hidden = true; $("back-box").open = false; $("reason").value = ""; $("files").replaceChildren(); $("facts").replaceChildren(); $("read").checked = false; $("read-box").hidden = true; $("places-box").hidden = $("review-box").hidden = true;
  try { const s = await collect(a); if (mine !== turn) return; s.show(); $("read-box").hidden = a.kind !== "read"; chosen = { ...a, seal: s.seal, mark: s.mark }; if (a.kind === "read" && readHere().includes(s.mark)) $("meaning").textContent = "You have read the same changes before. Since then the stage or the checks have moved on, so your word is needed once more."; ready(); if (!byItself) $("question").focus(); } catch (e) { if (mine === turn) fail(e); }
  if (mine === turn) { $("back-box").hidden = a.kind === "go-on"; backLink(); }      // also when something can't be shown: a "no" is always possible
}
async function collect(a) {
  const steps = [], fact = (k, v, cls) => steps.push(() => $("facts").append(make("dt", k), make("dd", v, cls))); let seal = a.number, mark;
  if (a.until * 1000 < Date.now()) throw Error("This question is too old. A new one comes by itself.");
  if (a.kind === "go-on") {
    if (await sha(a.about.text) !== a.number) throw Error("The reason doesn't fit the question."); steps.push(() => $("files").append(make("h3", "Why it waits"), make("pre", a.about.text)));
  } else {
    const [v, order] = await Promise.all([get(`versions/${a.number}.json`), ordered(a.about.order)]), files = await proven(v, a.number);
    if (v.order !== a.about.order) throw Error("The question is about another order.");
    if (a.kind === "release" && v.review !== "CLEAN") throw Error("The reviewer hasn't found it clean.");
    seal = await sealOf(a.number, v);
    const sides = files.map(f => compare(f.old, f.new)); mark = await sha(JSON.stringify([a.about.order, files.map((f, i) => [f.name, f.right, sides[i].filter(([s]) => s !== " ")]), v.findings.map(f => f.replace(/\(line \d+/g, "(line"))]));
    const many = sign => sides.reduce((n, r) => n + r.filter(([s, l], i) => s === sign && (l || i < r.length - 1)).length, 0);
    steps.push(() => { $("number").textContent = a.number.match(/.{8}/g).join(" "); $("proof").hidden = false; $("way").replaceChildren(...WAY[a.kind].map((w, i) => { const e = make("li", w); if (i === HERE[a.kind]) e.setAttribute("aria-current", "step"); return e; })); $("way").hidden = false; });
    if (order) steps.push(() => { $("ordered-title").textContent = order.title; $("ordered-text").textContent = order.text; $("ordered").open = false; $("ordered").hidden = false; });
    fact("Stage", v.stage); fact("Files", String(files.length)); fact("Lines", `+${many("+")} \u2212${many("-")}`);
    if (v.findings.length) steps.push(() => { $("places-box").hidden = false; $("places-title").textContent = `${a.kind === "read" ? "Read these places first" : "What the check noticed"} (${v.findings.length})`; $("places").replaceChildren(...v.findings.map(f => place(f.replace(/^READ FIRST\s+/, ""), files, sides))); });
    if (a.kind === "release") steps.push(() => { $("review-box").hidden = false; $("review").textContent = `No faults found. ${v.reasons ?? ""}`; });
    const count = r => ["+", "-"].map(sign => [sign === "+" ? "+" : "\u2212", r.filter(([s, l], i) => s === sign && (l || i < r.length - 1)).length]).filter(([, n]) => n).map(p => p.join("")).join(" ");
    if (files.length > 3) steps.push(() => { const l = make("ul", undefined, "index"); l.append(...files.map((f, i) => { const e = make("li"), a = make("a", f.name); a.href = `#file-${i}`; e.append(a, " ", make("small", count(sides[i]))); return e; })); $("files").append(l); });
    for (const [i, f] of files.entries()) {
      const box = make("details"), body = make("pre"); box.open = true; box.id = `file-${i}`; box.append(make("summary", `${f.name}${f.new === null ? " (removed)" : f.old === null ? " (new)" : ""}${f.right !== f.was && f.right && f.was ? ` (right ${f.was} → ${f.right})` : f.right === "100755" ? " (a program)" : ""}`), body);
      body.append(...rows(sides[i], i, new Set(v.findings.filter(t => t.replace(/^READ FIRST\s+/, "").startsWith(`${f.name}: `)).map(lineOf)))); steps.push(() => $("files").append(box));
    }
  }
  fact("Valid until", until(a)); return { seal, mark, show: () => steps.forEach(s => s()) };
}
const lineOf = t => Number(t.match(/\(line (\d+)/)?.[1] ?? 0);
/** A note of the check: where (one tap goes there), what, the line itself, and what it means. */
function place(t, files, sides) {
  const e = make("li"), i = files.findIndex(f => t.startsWith(`${f.name}: `)), means = MEANS.find(([m]) => m.test(t))?.[1];
  if (i < 0) e.append(t); else { const a = make("a", files[i].name); a.href = lineOf(t) ? `#line-${i}-${lineOf(t)}` : `#file-${i}`; e.append(a, t.slice(files[i].name.length)); }
  const line = i < 0 ? undefined : sides[i].filter(([s]) => s !== "-")[lineOf(t) - 1]?.[1]; if (line) e.append(make("code", line.trim()));
  if (means) e.append(make("small", means)); return e;
}
/** The lines of a file with their numbers. New and gone lines always stand there. Longer stretches in which nothing changes are folded; one tap opens them. */
function rows(all, file, named) {
  let n = 0; const near = all.map(([sign], i) => all.slice(Math.max(0, i - 3), i + 4).some(r => r[0] !== " ")), out = []; let fold = [];
  const close = () => { if (fold.length > 4) { const box = make("span"), b = make("button", `Show ${fold.length} unchanged lines`, "fold"); b.type = "button"; box.append(...fold); box.hidden = true; b.onclick = () => { box.hidden = false; b.remove(); }; out.push(b, box); } else out.push(...fold); fold = []; };
  all.forEach(([sign, l], i) => { const e = make("span", `${sign} ${l}\n`, sign === "+" ? "new" : sign === "-" ? "gone" : undefined); let here = false; if (sign !== "-") { e.dataset.n = ++n; here = named.has(n); if (here) { e.id = `line-${file}-${n}`; e.classList.add("named"); } } if (near[i] || here) { close(); out.push(e); } else fold.push(e); });
  close(); return out;
}
const ready = () => { $("go").disabled = !chosen || chosen.kind === "read" && !$("read").checked; };
$("read").onchange = ready;
/** A "no" needs no fingerprint: it can only send work back. */
const backLink = () => { const why = $("reason").value.trim(), a = $("back"); if (asked && why) a.href = issue("back", JSON.stringify({ ask: asked.id, reason: why })); else a.removeAttribute("href"); };
$("reason") && ($("reason").oninput = backLink);
$("sign").onsubmit = async e => {
  e.preventDefault(); const a = chosen; if (!a) return;
  try {
    const challenge = await crypto.subtle.digest("SHA-256", text.encode(`route-1 release\nkind ${a.kind}\nnumber ${a.number}\nseal ${a.seal}\nask ${a.id}\nuntil ${a.until}\n`));
    const c = await navigator.credentials.get({ publicKey: { challenge, rpId: config.rp, userVerification: "required", timeout: 120000 } }), r = c.response; if (chosen !== a) return;
    $("link").href = issue("release", JSON.stringify({ ask: a.id, person: c.id, client: b64(r.clientDataJSON), auth: b64(r.authenticatorData), signature: b64(r.signature) }));
    $("said").textContent = ""; $("go").hidden = $("read-box").hidden = true; $("hand-in").hidden = false; $("link").focus();
  } catch (x) { $("said").textContent = x.name === "NotAllowedError" ? "Nothing was released. The device didn't confirm it." : x.message; }
};
$("link") && ($("link").onclick = () => { const a = chosen, link = $("link").href; if (a) setTimeout(handIn, 0, a, a.kind, link); });      // afterwards, so that the browser follows the link first
$("back") && ($("back").onclick = () => { const a = asked, link = $("back").getAttribute("href"); if (a && link) setTimeout(handIn, 0, a, "back", link); });
/** Whoever comes back to the page sees how things stand now. A question that is open stays as it is. */
document.addEventListener("visibilitychange", () => { if ($("state") && !document.hidden && !chosen && looked && Date.now() - looked > 60000) start().catch(fail); });
if ($("state")) start().catch(fail);
