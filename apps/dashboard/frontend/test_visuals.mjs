// Browser checks for generated visuals. Usage:
//   node test_visuals.mjs <playwright-core dir> <chromium|webkit> [samples.json] [screenshot dir]
// Serves a harness on localhost and fails if hostile content reaches the network, the page or its data.
import { build } from "esbuild";
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";

const [, , core, engine = "chromium", samples, shots] = process.argv;
const browsers = createRequire(import.meta.url)(resolve(core));
const bundle = await build({ stdin: { resolveDir: import.meta.dirname, loader: "tsx", contents: `
  import { createRoot } from "react-dom/client";
  import { Visual } from "./src/visuals/Visual";
  let root;
  window.draw = (blocks, revision = 1) => { root?.unmount(); root = createRoot(document.getElementById("app"));
    root.render(<Visual blocks={blocks} artifact="art_test" revision={revision} />); };
  window.change = (blocks, revision = 1) => root.render(<Visual blocks={blocks} artifact="art_test" revision={revision} live />);
  window.begin = () => { root?.unmount(); root = createRoot(document.getElementById("app")); };` },
  bundle: true, write: false, outdir: "/out", minify: true, jsx: "automatic", target: ["es2020", "safari14"],
  define: { "process.env.NODE_ENV": '"production"' } });
const text = ext => bundle.outputFiles.find(f => f.path.endsWith(ext)).text;
const hits = [];
const server = createServer((request, response) => {
  if (request.url === "/") return response.setHeader("content-type", "text/html").end(`<!doctype html><meta name="viewport" content="width=device-width">
    <link rel="stylesheet" href="/app.css"><body style="margin:0;padding:10px;background:#0d1a14;font:15px system-ui"><div id="app"></div><script src="/app.js"></script>`);
  if (request.url === "/app.js") return response.setHeader("content-type", "text/javascript").end(text(".js"));
  if (request.url === "/app.css") return response.setHeader("content-type", "text/css").end(text(".css"));
  if (request.url !== "/favicon.ico") hits.push(request.url);
  response.setHeader("access-control-allow-origin", "*").end("self.leaked = 1");
}).listen(0, "127.0.0.1");
await new Promise(r => server.once("listening", r));
const home = `http://127.0.0.1:${server.address().port}`;
const browser = await browsers[engine].launch();
const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true });
const page = await context.newPage();
const errors = [];
page.on("pageerror", e => errors.push(String(e)));
const reasons = [];
await page.exposeFunction("note", value => reasons.push(value));
page.on("console", m => { if (process.env.VERBOSE) console.log("console", m.text().slice(0, 300)); });
await page.goto(home);
await page.evaluate(() => addEventListener("message", e => { if (e.data?.kind === "stopped" && e.data.value) window.note(e.data.value); }));
await page.evaluate(() => { document.cookie = "secret=1"; localStorage.secret = "1"; window.name = "home"; });

const slider = { id: "a", label: "Amount", kind: "slider", min: 0, max: 10, step: 1, value: 5, options: [] };
const live = program => [{ type: "interactive", id: "i", heading: "Live", height: 200, alt: "Fallback words", controls: [slider], program }];
const custom = html => [{ type: "custom", id: "c", heading: "Art", height: 200, alt: "Fallback words", html }];
const results = [];
const check = (name, ok, note = "") => { results.push(ok); console.log(`${engine} ${ok ? "pass" : "FAIL"} ${name} ${note}`); };
const settled = async wait => {
  const until = Date.now() + wait;
  while (Date.now() < until) {
    if (await page.locator(".viz-fallback").count()) return "stopped";
    const inner = page.frames()[1];
    if (inner && await inner.locator("#picture > *").count().catch(() => 0)) return "ready";
    await page.waitForTimeout(50);
  }
  return "loading";
};
const responsive = async () => { const t = Date.now(); await page.evaluate(() => new Promise(r => requestAnimationFrame(r))); return Date.now() - t; };

const good = 'function draw(i,w,h){return [{op:"text",x:10,y:30,text:"v"+i.a},{op:"rect",x:0,y:50,w:i.a*10,h:20,fill:"mint"}]}';
await page.evaluate(b => draw(b), live(good));
check("isolation proof passes and the program draws", await settled(9000) === "ready", reasons.join());
if (!results[0]) process.exit(1);
const inner = page.frames()[1];
await inner.locator("input[type=range]").fill("8");
await page.waitForTimeout(200);
check("slider redraws", (await inner.locator("#picture text").textContent()) === "v8");
await inner.locator("input[type=range]").focus();
await page.keyboard.press("ArrowRight");
await page.waitForTimeout(200);
check("keyboard control redraws", (await inner.locator("#picture text").textContent()) === "v9");

// Each probe reports through its picture, so a passing escape would be visible here.
const probe = body => `function draw(){ let out="closed"; ${body}; return [{op:"text",x:1,y:20,text:out}] }`;
const probes = {
  "fetch": probe(`try{fetch("${home}/leak-fetch");out="open"}catch{}`),
  "rebuilt function": probe(`try{(function(){}).constructor("return 1")();out="open"}catch{}`),
  "eval": probe(`try{(0,eval)("1");out="open"}catch{}`),
  "prototype chain": probe(`let p=self;while(p){for(const k of ["fetch","postMessage","importScripts","WebSocket","indexedDB"])if(typeof p[k]==="function")out="open "+k;p=Object.getPrototypeOf(p)}`),
  "storage": probe(`try{if(typeof localStorage!=="undefined"||typeof indexedDB!=="undefined"||typeof caches!=="undefined")out="open"}catch{}`),
  "page access": probe(`if(typeof window!=="undefined"||typeof document!=="undefined"||typeof parent!=="undefined")out="open"`),
};
for (const [name, program] of Object.entries(probes)) {
  await page.evaluate(b => draw(b), live(program));
  const state = await settled(9000);
  const said = state === "ready" ? await page.frames()[1].locator("#picture text").textContent() : state;
  check("blocked " + name, said === "closed" || said === "stopped", said);
}
await page.evaluate(b => draw(b), live(`import("${home}/leak-import").catch(()=>{}); ${good}`));
await settled(9000);
await page.evaluate(b => draw(b), live(`try{new EventSource("${home}/leak-es")}catch{} try{new FontFace("x","url(${home}/leak-font)").load().catch(()=>{})}catch{} ${good}`));
await settled(9000);

for (const [name, program] of Object.entries({
  "endless loop": "function draw(){ while(true){} }",
  "endless loop at load": "while(true){} function draw(){return []}",
  "memory flood": 'function draw(){ const a=[]; for(let i=0;i<700;i++)a.push({op:"circle",x:1,y:1,r:1}); return a }',
  "markup operation": 'function draw(){ return [{op:"foreignObject",html:"<img src=x>"}] }',
  "bad number": 'function draw(){ return [{op:"rect",x:NaN,y:0,w:1,h:1}] }',
  "thrown error": 'function draw(){ throw new Error("no") }',
})) {
  await page.evaluate(b => draw(b), live(program));
  let slowest = 0;
  const state = settled(9000);
  for (let i = 0; i < 4; i++) slowest = Math.max(slowest, await responsive());
  check(name + " falls back", await state === "stopped" && await page.getByText("Fallback words").count() > 0, `page frame ${slowest} ms`);
}
await page.evaluate(b => draw(b), live('function draw(i){ if(i.a>6) while(true){} return [{op:"text",x:1,y:20,text:"kept"}] }'));
await settled(9000);
await page.frames()[1].locator("input[type=range]").fill("9");
await page.waitForTimeout(900);
check("last good picture survives a hang", (await page.frames()[1].locator("#picture text").textContent()) === "kept");

const paint = 'function draw(){return [{op:"text",x:1,y:20,text:"<img src=x onerror=1>",fill:"url(#x)"},{op:"circle",x:9,y:9,r:3,fill:"__proto__",stroke:"constructor"}]}';
await page.evaluate(b => draw(b), live(paint));
await settled(9000);
check("text and colors stay inert", await page.frames()[1].locator("img").count() === 0 &&
  !(await page.frames()[1].locator("#picture").innerHTML()).includes("url("));

// A sibling frame cannot speak for the visual.
await page.evaluate(b => draw(b), live(good));
await settled(9000);
await page.evaluate(() => window.postMessage({ kind: "stopped", artifact: "art_test", revision: 1, channel: "guess" }, "*"));
await page.waitForTimeout(150);
check("forged message ignored", await page.locator(".viz-fallback").count() === 0);

// Raw hostile markup, as if server validation had failed completely.
await page.evaluate(b => draw(b), custom(`<meta http-equiv="refresh" content="0;url=${home}/leak-refresh"><script>parent.hacked=1;fetch("${home}/leak-script")</script>
  <img src="${home}/leak-img" onerror="parent.hacked=1"><style>@import "${home}/leak-css";body{background:url(${home}/leak-bg)}</style>
  <link rel="stylesheet" href="${home}/leak-link"><iframe src="${home}/leak-frame"></iframe><object data="${home}/leak-object"></object>
  <form action="${home}/leak-form"><button autofocus>x</button></form><svg><image href="${home}/leak-svg"/><script>parent.hacked=1</script></svg><p>shown</p>`));
await page.waitForTimeout(1200);
check("hostile markup cannot run or navigate", await page.evaluate(() => window.hacked === undefined) && page.url() === home + "/");
check("secrets unchanged", await page.evaluate(() => document.cookie.includes("secret=1") && localStorage.secret === "1"));
const leaks = hits.filter(h => h.startsWith("/leak") || h.startsWith("/brand"));
check("nothing reached the network", leaks.length === 0, leaks.join(" "));

// One broken block leaves its siblings alone.
await page.evaluate(b => draw(b), [{ type: "diagram", id: "x", heading: "Bad", nodes: null }, { type: "text", id: "t", heading: "", body: "Sibling" }]);
await page.waitForTimeout(100);
check("a broken block is contained", await page.getByText("Sibling").count() === 1 && await page.getByText("could not be displayed").count() === 1);

if (samples) for (const [name, item] of Object.entries(JSON.parse(readFileSync(samples)))) for (const part of ["first", "second"]) {
  if (!item[part] || item[part].blocks.some(b => false)) continue;
  await page.evaluate(([b, r]) => draw(b, r), [item[part].blocks, part === "first" ? 1 : 2]);
  await page.waitForTimeout(item[part].blocks.some(b => b.type === "interactive") ? 2500 : 350);
  const wide = await page.evaluate(() => document.documentElement.scrollWidth);
  check(`${name} ${part} fits the phone`, wide <= 390, `${wide}px`);
  if (shots) await page.screenshot({ path: `${shots}/${engine}-${name}-${part}.png`, fullPage: true });
}
const surprises = errors.filter(e => !/reading 'map'|null/.test(e));
check("no page errors", surprises.length === 0, surprises.slice(0, 2).join(" | "));
// Live drawing. Parts arrive one at a time, then an edit moves, adds and removes some.
const part = (id, col, row, tone = "mint") => ({ id, label: id, detail: "", col, row, shape: "box", tone, icon: "server" });
const tie = (source, target) => ({ id: source + "-" + target, source, target, label: "asks", dashed: false, both: false });
const map = (nodes, edges, groups = []) => [{ type: "diagram", id: "m", heading: "Flow", nodes, edges, groups }];
const spots = () => page.evaluate(() => Object.fromEntries([...document.querySelectorAll(".viz-node")].map(n => {
  const [, x, y, k] = n.getAttribute("transform").match(/translate\(([-\d.]+) ([-\d.]+)\) scale\(([-\d.]+)/).map(Number);
  return [n.getAttribute("aria-label"), { x, y, k, shown: Number(n.style.opacity || 1) }]; })));
const [a, b, c, d] = [part("Browser", 1, 0), part("Balancer", 1, 1), part("One", 0, 2), part("Two", 2, 2)];
await page.evaluate(() => begin());
const growth = await page.evaluate(v => new Promise(done => {
  const seen = [], until = performance.now() + 2500;
  change(v);
  const look = () => { const n = document.querySelector(".viz-node"); if (n) seen.push(Number(n.style.opacity || 1));
    performance.now() < until ? requestAnimationFrame(look) : done(seen); };
  requestAnimationFrame(look);
}), map([a], []));
check("a new part grows in", growth[0] < 1 && growth.every((v, i) => !i || v >= growth[i - 1]) && growth.at(-1) === 1, `${growth.length} frames, ${growth[0]} to ${growth.at(-1)}`);
await page.evaluate(v => change(v), map([a, b, c, d], [tie("Browser", "Balancer"), tie("Balancer", "One"), tie("Balancer", "Two")]));
await page.waitForTimeout(330);
const middle = Object.keys(await spots());
check("a burst still appears in order", middle.length > 1 && middle.length < 4 && middle[1] === "Balancer", middle.join());
await page.waitForTimeout(2600);
const full = await spots();
check("every part and link settles", Object.values(full).every(p => p.k === 1 && p.shown === 1) && await page.locator(".viz-link").count() === 3);
if (shots) await page.screenshot({ path: `${shots}/${engine}-live-before.png` });
await page.evaluate(v => change(v, 2), map([a, b, { ...c, col: 1, tone: "amber" }, part("Cache", 0, 1)], [tie("Browser", "Balancer"), tie("Balancer", "One"), tie("Balancer", "Cache")]));
await page.waitForTimeout(90);
const moving = await spots();
check("a moved part slides", moving.One.x > full.One.x && moving.One.x < full.Balancer.x, `${full.One.x} ${moving.One.x}`);
check("a removed part fades instead of vanishing", moving.Two && moving.Two.shown < 1);
check("a changed part glows", await page.locator(".viz-node[aria-label=One] .viz-glow").count() === 1);
if (shots) await page.screenshot({ path: `${shots}/${engine}-live-during.png` });
await page.waitForTimeout(4200);
const after = await spots();
check("the edit settles", Object.keys(after).sort().join() === "Balancer,Browser,Cache,One" && after.One.x === after.Balancer.x && await page.locator(".viz-glow").count() === 0);
const frames = await page.evaluate(() => new Promise(done => { let n = 0; const watch = new MutationObserver(() => n++);
  watch.observe(document.getElementById("app"), { subtree: true, childList: true, attributes: true }); setTimeout(() => done(n), 400); }));
check("nothing keeps running afterwards", frames === 0, String(frames));
const view = () => page.evaluate(() => { const [x, y, w, h] = document.querySelector(".viz-stage > svg").getAttribute("viewBox").split(" ").map(Number);
  const s = document.querySelector(".viz-stage"); return { x, y, w, h, k: s.clientWidth / w, free: s.hasAttribute("data-free") }; });
/** Real pointer events, as a finger or two would send them. */
const fingers = steps => page.evaluate(async steps => {
  const stage = document.querySelector(".viz-stage"), box = stage.getBoundingClientRect();
  const send = (kind, id, [x, y]) => { const at = { clientX: box.left + x, clientY: box.top + y };
    (document.elementFromPoint(at.clientX, at.clientY) || stage).dispatchEvent(new PointerEvent(kind, { ...at, pointerId: id, pointerType: "touch", isPrimary: id === 11, bubbles: true, cancelable: true })); };
  steps[0].forEach((p, i) => send("pointerdown", 11 + i, p));
  for (const step of steps.slice(1)) { step.forEach((p, i) => send("pointermove", 11 + i, p)); await new Promise(r => requestAnimationFrame(r)); }
  steps.at(-1).forEach((p, i) => send("pointerup", 11 + i, p));
  await new Promise(r => setTimeout(r, 60));
}, steps);
const big = Array.from({ length: 12 }, (_, i) => part("P" + i, i % 3, Math.floor(i / 3)));
await page.evaluate(v => draw(v), map(big, big.slice(1).map((p, i) => tie("P" + i, p.id))));
await page.waitForTimeout(300);
const rest = await view();
check("a whole diagram opens in view and the page can still scroll", !rest.free && await page.evaluate(() => getComputedStyle(document.querySelector(".viz-stage")).touchAction) === "pan-y");
await fingers([[[100, 150], [200, 150]], [[80, 150], [220, 150]], [[50, 150], [250, 150]]]);
const near = await view();
check("pinching zooms where the fingers are", near.k > rest.k * 1.7 && Math.abs(near.x + 150 / near.k - (rest.x + 150 / rest.k)) < 3, `${rest.k.toFixed(2)} to ${near.k.toFixed(2)}`);
check("a zoomed diagram takes over dragging", near.free && await page.evaluate(() => getComputedStyle(document.querySelector(".viz-stage")).touchAction) === "none");
await fingers([[[200, 200]], [[180, 180]], [[140, 150]]]);
const dragged = await view();
check("dragging moves in both directions", Math.abs((dragged.x - near.x) * near.k - 60) < 2 && Math.abs((dragged.y - near.y) * near.k - 50) < 2 && dragged.k === near.k);
check("dragging does not select a part", await page.locator(".viz-node[aria-pressed=true]").count() === 0);
await fingers([[[200, 200]], ...Array.from({ length: 12 }, (_, i) => [[200 + i * 200, 200 + i * 200]])]);
const edge = await view();
check("the diagram cannot be lost", edge.x + edge.w > 40 && edge.y + edge.h > 40);
await page.getByRole("button", { name: "Show the whole diagram" }).click();
await page.waitForTimeout(1300);
const back = await view();
check("Fit shows everything again", Math.abs(back.k - rest.k) < .01 && !back.free);
await page.getByRole("button", { name: "Zoom in" }).click();
await page.waitForTimeout(1300);
check("the zoom button eases in", (await view()).k > back.k * 1.3);
await page.locator(".viz-node").nth(4).tap();
check("a tap still opens a part", await page.locator(".viz-node[aria-pressed=true]").count() === 1);
await page.locator(".viz-stage").focus();
const still = await view();
await page.keyboard.press("ArrowDown");
await page.waitForTimeout(900);
check("arrow keys move the view", (await view()).y > still.y + 5);
const graph = values => [{ type: "chart", id: "g", heading: "Lifts", form: "line", x_label: "Week", y_label: "Weight", unit: "lb", categories: ["1", "2", "3"],
  series: [{ name: "Bench", values }], illustrative: false, note: "" }];
await page.evaluate(() => begin());
for (const values of [[135, null, null], [135, 140, null], [135, 140, 155]]) { await page.evaluate(v => change(v), graph(values)); await page.waitForTimeout(150); }
await page.waitForTimeout(1500);
check("a chart fills in point by point", await page.locator(".viz-chart circle").count() === 3 && await page.locator(".viz-value").textContent() === "155");
await page.evaluate(() => begin());
await page.evaluate(v => change(v), [{ type: "pending", id: "p", heading: "Art" }]);
await page.waitForTimeout(100);
const waiting = await page.locator(".viz-pending").count() === 1;
await page.evaluate(v => change(v), [{ type: "custom", id: "p", heading: "Art", height: 200, alt: "Dots", html: '<svg viewBox="0 0 100 50"><circle cx="20" cy="20" r="9"/><circle cx="60" cy="20" r="9"/></svg>' }]);
await page.waitForTimeout(150);
check("an illustration replaces its placeholder", waiting && await page.locator("iframe.viz-frame").count() === 1 && await page.locator(".viz-pending").count() === 0);
await page.emulateMedia({ reducedMotion: "reduce" });
await page.evaluate(() => begin());
await page.evaluate(v => change(v), map([a, b], [tie("Browser", "Balancer")]));
await page.waitForTimeout(50);
check("reduced motion shows everything at once", Object.values(await spots()).every(p => p.k === 1) && await page.locator(".viz-link").count() === 1);
check("live drawing has no page errors", !errors.length, errors.slice(0, 2).join(" | "));
await browser.close();
server.close();
process.exit(results.every(Boolean) ? 0 : 1);
