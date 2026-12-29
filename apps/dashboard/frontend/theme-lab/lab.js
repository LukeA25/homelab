const KEY = "nova-theme-lab-1", $ = q => document.querySelector(q), narrow = matchMedia("(max-width: 860px)");
const fresh = () => ({ at: "circuit", view: "phone", all: false, still: false, note: "", themes: Object.fromEntries([...THEMES, { ...THEMES[1], id: "mix", name: "Your mix", note: "Parts you pick from any look" }].map(t => [t.id, { ...t, verdict: "", said: "" }])) });
let S = fresh(), ui = { app: "", sheet: false, nova: "idle", rooms: { bedroom: true } }, timer;
try { const old = JSON.parse(localStorage.getItem(KEY)); if (old?.themes?.mix) S = { ...S, ...old }; } catch { /* Start fresh. */ }
const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch { /* Private browsing. */ } };
const now = () => S.themes[S.at], VIEWS = { phone: "Phone", desktop: "Desktop", tv: "TV", icon: "Icon" };
const seg = (name, options, on) => `<div class="seg" data-seg="${name}">${Object.entries(options).map(([k, v]) => `<button aria-pressed="${k === String(on)}" data-v="${k}">${v}</button>`).join("")}</div>`;

function stage() {
  const box = $("#stage"), all = S.all && !narrow.matches, list = all ? Object.values(S.themes).filter(t => t.id !== "mix" || t.verdict || t.said || S.at === "mix") : [now()], [w, h] = SIZE[S.view];
  const scrolls = [...box.querySelectorAll(".body")].map(b => b.scrollTop);
  const full = narrow.matches && S.view === "phone", room = [box.clientWidth - (narrow.matches ? 0 : 40), box.clientHeight - (narrow.matches ? 0 : 76)];
  const scale = full ? 1 : all ? { phone: .74, icon: .74, desktop: .42, tv: .28 }[S.view] : Math.min(S.view === "phone" || S.view === "icon" ? 1.15 : 1.4, room[0] / w, narrow.matches ? 9 : room[1] / h);
  const W = full ? box.clientWidth : w, H = full ? box.clientHeight : h;
  box.className = all ? "all" : ""; box.style.setProperty("--w", w * scale + 12 + "px");
  box.innerHTML = list.map(t => `<div class="shot">${narrow.matches ? "" : `<button data-pick="${t.id}">${t.name}</button>`}<div class="hold ${S.view}" style="width:${W * scale}px;height:${H * scale}px"><div style="width:${W}px;height:${H}px;transform:scale(${scale})">${render(t, S.view, ui)}</div></div></div>`).join("");
  [...box.querySelectorAll(".body")].forEach((b, i) => b.scrollTop = ui.keep ? scrolls[i] || 0 : 0); ui.keep = false;
  if (narrow.matches && !full) box.scrollLeft = 0;
}
function side() {
  $("#views").innerHTML = seg("view", VIEWS, S.view); $("#count").innerHTML = seg("all", { false: "One look", true: "All looks" }, S.all);
  $("#list").innerHTML = Object.values(S.themes).map(t => `<button data-pick="${t.id}" aria-pressed="${t.id === S.at}"><span class="sw"><span class="ui" style="${styleOf(t)}" data-mode="${t.mode}">${core(t.core, "small")}</span></span><b>${t.name}</b><small>${t.note}</small>${t.verdict ? `<span></span><span class="v">${{ yes: "Like it", maybe: "Maybe", no: "Not for me" }[t.verdict]}</span>` : ""}</button>`).join("");
  $("#name").innerHTML = `<b>${now().name}</b><small>${Object.keys(S.themes).indexOf(S.at) + 1} of 7</small>`;
}
function tools() {
  const t = now(), pick = ([key, [label, from]]) => `<label>${label}<select data-part="${key}">${THEMES.map(x => `<option value="${x.id}" ${t[key] === x.id ? "selected" : ""}>${x.name}: ${from[x.id].name || from[x.id]}</option>`).join("")}</select></label>`;
  const slide = (key, label, max) => `<label>${label}<input type="range" data-n="${key}" min="${key === "size" ? 85 : 0}" max="${max}" value="${t[key]}"></label>`;
  $("#tools").innerHTML = `<div class="only-phone">${seg("view", VIEWS, S.view)}</div><h2>${t.name}</h2>${t.id === "mix" ? Object.entries(PARTS).map(pick).join("") : `<button class="lab-b" data-mix>Start a mix from this look</button>`}
    ${seg("mode", { dark: "Dark", light: "Light" }, t.mode)}<fieldset><legend>Main color</legend>${seg("accent", Object.fromEntries(COLORS[t.color].accents.map((a, i) => [i, a[0]])), t.accent)}</fieldset>
    ${slide("detail", "Background detail", 100)}${slide("round", "Corners", 180)}${slide("size", "Text size", 120)}
    <label class="chk"><input type="checkbox" data-c="tint" ${t.tint ? "checked" : ""}>Give each app its own color</label><label class="chk"><input type="checkbox" data-still ${S.still ? "checked" : ""}>Stop all motion</label>
    <fieldset><legend>What do you think of ${t.name}?</legend>${seg("verdict", { yes: "Like it", maybe: "Maybe", no: "Not for me" }, t.verdict)}</fieldset>
    <label>Notes on this look<textarea data-said placeholder="What you like, what feels off">${esc(t.said)}</textarea></label><label>Notes on anything else<textarea data-note placeholder="Layout, where things are, what's missing">${esc(S.note)}</textarea></label>
    <button class="lab-b go" data-save>Save for Claude</button><p id="done" role="status"></p><button class="lab-b" data-reset>Reset this look</button><button class="lab-b only-phone" data-tools>Close</button>`;
}
const draw = () => { document.body.classList.toggle("still", S.still); side(); tools(); stage(); keep(); };
const choose = id => { S.at = id; draw(); };
const step = n => { const ids = Object.keys(S.themes); choose(ids[(ids.indexOf(S.at) + n + ids.length) % ids.length]); };
function speak(state) { clearTimeout(timer); ui.nova = state; ui.keep = true; stage(); if (state !== "idle") timer = setTimeout(() => speak(state === "listen" ? "speak" : "idle"), state === "listen" ? 2600 : 4200); }

document.addEventListener("click", async e => {
  const on = q => e.target.closest(q); let x;
  if (x = on("[data-seg] button")) {
    const key = x.parentNode.dataset.seg, v = x.dataset.v, t = now();
    if (key === "view") { S.view = v; ui.sheet = false; } else if (key === "all") S.all = v === "true"; else if (key === "accent") t.accent = Number(v); else if (key === "verdict") t.verdict = t.verdict === v ? "" : v; else t[key] = v;
    ui.keep = true; draw();
  } else if (x = on("[data-pick]")) { S.all = S.all && !on("#stage"); choose(x.dataset.pick); }
  else if (x = on("[data-step]")) step(Number(x.dataset.step));
  else if (on("[data-tools]")) document.body.classList.toggle("tools");
  else if (on("[data-mix]")) { const t = now(), m = S.themes.mix; for (const k of ["color", "type", "shape", "back", "core", "accent", "detail", "round", "size", "mode", "tint"]) m[k] = t[k]; choose("mix"); }
  else if (on("[data-reset]")) { S.themes[S.at] = { ...fresh().themes[S.at], verdict: now().verdict, said: now().said }; draw(); }
  else if (on("[data-save]")) {
    const say = m => $("#done").textContent = m; say("Saving…");
    try { const r = await fetch("/save", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(S) }); say(r.ok ? "Saved. Tell Claude you're ready." : "That didn't save. Try again."); } catch { say("Can't reach the homelab. Your choices are still on this device."); }
  } else if (x = on("[data-go]")) { ui.app = x.dataset.go === "home" ? "" : x.dataset.go; ui.nova = "idle"; clearTimeout(timer); stage(); }
  else if (on("[data-sheet]")) { ui.sheet = true; ui.keep = true; speak("listen"); }
  else if (on("[data-close]")) { ui.sheet = false; speak("idle"); }
  else if (on("[data-nova]")) speak(ui.nova === "idle" ? "listen" : "idle");
  else if (on("[data-tip]")) speak("speak");
  else if (x = on("[data-room]")) { ui.rooms[x.dataset.room] = !ui.rooms[x.dataset.room]; ui.keep = true; stage(); }
});
document.addEventListener("input", e => {
  const d = e.target.dataset, t = now(); ui.keep = true;
  if (d.n) t[d.n] = Number(e.target.value); else if (d.c) t[d.c] = e.target.checked; else if (d.part) { t[d.part] = e.target.value; if (d.part === "color") t.accent = 0; draw(); return; }
  else if ("still" in d) { S.still = e.target.checked; document.body.classList.toggle("still", S.still); keep(); return; } else { if ("said" in d) t.said = e.target.value.slice(0, 1500); if ("note" in d) S.note = e.target.value.slice(0, 3000); keep(); return; }
  stage(); side(); keep();
});
document.addEventListener("keydown", e => {
  if (e.target.matches("input, textarea, select")) return;
  if (e.key === "Escape" && ui.sheet) { ui.sheet = false; speak("idle"); } else if (e.key === "ArrowRight" || e.key === "ArrowLeft") step(e.key === "ArrowRight" ? 1 : -1);
});
let wide = innerWidth; addEventListener("resize", () => { if (document.activeElement?.matches("textarea") && innerWidth === wide) return; wide = innerWidth; ui.keep = true; stage(); });
draw();
