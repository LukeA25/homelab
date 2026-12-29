// The main address shows the current design. /earlier shows the ones tried before it.
const EARLIER = /earlier/.test(location.href), FRONTS = EARLIER ? [...LETTERS, ...STRENGTHS, ...TRIED] : NEW, START = FRONTS[0].id;
const KEEP = "nova-front-lab-1", q = s => document.querySelector(s), slim = matchMedia("(max-width: 760px)"), still = matchMedia("(prefers-reduced-motion: reduce)");
let mine = { at: START, votes: {} }, tipTimer; try { mine = { ...mine, ...JSON.parse(localStorage.getItem(KEEP)) }; } catch { /* Start fresh. */ }
if (!FRONTS.some(f => f.id === mine.at)) mine.at = START;
const remember = () => { try { localStorage.setItem(KEEP, JSON.stringify(mine)); } catch { /* Private browsing. */ } }, vote = id => mine.votes[id] ||= { rate: "", note: "" };
const tip = s => { clearTimeout(tipTimer); q("#tip").textContent = s; tipTimer = setTimeout(() => q("#tip").textContent = "", 1800); };
q("#bar a").href = EARLIER ? "/" : "/earlier"; q("#bar a").textContent = EARLIER ? "Back to the new design" : "Earlier looks";
const live = new Map();
for (const f of FRONTS) {
  const one = document.createElement("article"); one.className = "one"; one.id = "one-" + f.id;
  one.innerHTML = `<div class="phone"><div><div class="host"></div></div></div><div class="say2"><h2>${f.name}</h2><p class="from">${f.from}</p><p>${f.idea}</p><div class="rate">${[["yes", "Like it"], ["maybe", "Maybe"], ["no", "Not for me"]].map(([k, v]) => `<button data-rate="${k}" data-id="${f.id}">${v}</button>`).join("")}</div><textarea data-note="${f.id}" aria-label="Notes on ${f.name}" placeholder="What you like, what feels off"></textarea><div class="phoneonly"><button class="b" data-panel>Close</button><button class="b go" data-save>Save for Claude</button></div></div>`;
  one.querySelector("textarea").value = vote(f.id).note; q("#all").append(one);
  const host = one.querySelector(".host"), root = host.attachShadow({ mode: "open" }); host.dataset.bedroom = ""; root.innerHTML = `<style>${BASE}${f.css}</style>${f.html}`;
  let quiet; root.addEventListener("click", e => {
    const b = e.target.closest("button, [data-room]"); if (!b) return;
    if (b.dataset.room) { const k = b.dataset.room, on = !host.hasAttribute("data-" + k); host.toggleAttribute("data-" + k, on); root.querySelectorAll(`[data-room="${k}"]`).forEach(x => x.setAttribute("aria-pressed", on)); root.querySelectorAll(`[data-say="${k}"]`).forEach(x => x.textContent = on ? x.dataset.on || "On, 60%" : x.dataset.off || "Off"); }
    else if ("nova" in b.dataset) { clearTimeout(quiet); const on = host.toggleAttribute("data-nova"); tip(on ? "NOVA is listening" : "NOVA stopped listening"); if (on) quiet = setTimeout(() => host.removeAttribute("data-nova"), 6000); }
    else if (b.dataset.go) tip(b.dataset.go === "Home" ? "You're on Home" : `This would open ${b.dataset.go}`);
  });
  live.set(host, { host, frame: f.run?.(root, host), seen: false }); 
}
// Only what's on screen moves, at up to 30 frames a second.
const watch = new IntersectionObserver(list => list.forEach(e => live.get(e.target).seen = e.isIntersecting), { rootMargin: "80px" }); live.forEach((_, h) => watch.observe(h));
// The first picture is drawn at once, so nothing starts out empty on a busy page.
const first = () => { for (const v of live.values()) if (v.frame && !v.drawn && v.host.clientWidth) { v.frame(4); v.drawn = true; } };
let before = -1; const loop = ms => { requestAnimationFrame(loop); if (ms - before < 32) return; before = ms; for (const v of live.values()) if (v.frame && (v.drawn ? v.seen && !still.matches : v.host.clientWidth)) { v.frame(ms / 1000 + 4); v.drawn = true; } }; requestAnimationFrame(loop);
function show() {
  const i = Math.max(0, FRONTS.findIndex(f => f.id === mine.at)); q("#name").innerHTML = `<b>${FRONTS[i].name}</b><small>${i + 1} of ${FRONTS.length}</small>`;
  FRONTS.forEach((f, n) => q("#one-" + f.id).classList.toggle("on", n === i)); document.querySelectorAll("[data-rate]").forEach(b => b.setAttribute("aria-pressed", vote(b.dataset.id).rate === b.dataset.rate)); first(); remember();
}
const move = n => { const i = FRONTS.findIndex(f => f.id === mine.at); mine.at = FRONTS[(i + n + FRONTS.length) % FRONTS.length].id; document.body.classList.remove("rating"); show(); };
document.addEventListener("click", async e => {
  const b = e.target.closest("button"); if (!b) return; const d = b.dataset;
  if (d.step) move(Number(d.step)); else if ("panel" in d) document.body.classList.toggle("rating"); else if (d.rate) { const v = vote(d.id); v.rate = v.rate === d.rate ? "" : d.rate; show(); }
  else if ("save" in d) { tip("Saving…"); try { const r = await fetch("/save-front", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(mine) }); tip(r.ok ? "Saved. Tell Claude you're ready." : "That didn't save. Try again."); } catch { tip("Can't reach the homelab. Your notes are still on this device."); } }
});
document.addEventListener("input", e => { if (e.target.dataset.note) { vote(e.target.dataset.note).note = e.target.value.slice(0, 1500); remember(); } });
document.addEventListener("keydown", e => { if (slim.matches && !e.target.matches("textarea") && /^Arrow(Left|Right)$/.test(e.key)) move(e.key === "ArrowRight" ? 1 : -1); });
show();
