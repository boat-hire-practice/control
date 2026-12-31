// Makes a passkey on this device and shows its public half. It sends nothing anywhere.
const $ = id => document.getElementById(id), b64 = b => btoa(String.fromCharCode(...new Uint8Array(b)));
$("setup").onsubmit = async e => {
  e.preventDefault(); $("said").textContent = "";
  try {
    if (top !== self) throw Error("This page doesn't work inside another page.");
    const config = await (await fetch("config.json", { cache: "no-store" })).json(), name = $("name").value.trim();
    const c = await navigator.credentials.create({ publicKey: { rp: { id: config.rp, name: "Release page" }, user: { id: crypto.getRandomValues(new Uint8Array(16)), name, displayName: name }, challenge: crypto.getRandomValues(new Uint8Array(32)),
      pubKeyCredParams: [{ type: "public-key", alg: -7 }], authenticatorSelection: { residentKey: "required", userVerification: "required" }, attestation: "none", timeout: 120000 } });
    if (c.response.getPublicKeyAlgorithm() !== -7) throw Error("The device made another kind of key.");
    $("entry").textContent = JSON.stringify({ name, id: c.id, key: b64(c.response.getPublicKey()), may: ["read", "release", "go-on"] }, null, 2); $("result").hidden = false;
  } catch (x) { $("said").textContent = x.name === "NotAllowedError" ? "The device didn't confirm it. Nothing was set up." : x.message; }
};
