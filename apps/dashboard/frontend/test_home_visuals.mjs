// Home checks for visuals and check-ins against a mock gateway.
//   node test_home_visuals.mjs <playwright-core dir> <chromium|webkit> <built Home dir> <key.pem> <cert.pem> [screenshot dir]
// Needs nova.home.arpa to resolve to 127.0.0.1, for example with docker --add-host.
import { createServer } from "node:https";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { extname, join, normalize, resolve } from "node:path";

const [, , core, engine, dist, key, cert, shots] = process.argv;
const browsers = createRequire(import.meta.url)(resolve(core));
const node = (id, col, row) => ({ id, label: id, detail: "Explains " + id, col, row, shape: "box", tone: "mint", icon: "server" });
const map = { type: "diagram", id: "map", heading: "Voice path", groups: [], nodes: [node("Phone", 0, 0), node("Gateway", 0, 1), node("Engine", 1, 1)],
  edges: [{ id: "a", source: "Phone", target: "Gateway", label: "requests", dashed: false, both: false }] };
const art = { id: "art_" + "a".repeat(32), title: "NOVA voice path", revision: 0, history: [] };
const settings = { morning_checkin: "preview", evening_checkin: "preview", weekly_checkin: "preview", adaptive_checkin: "preview",
  morning_checkin_time: "08:00", evening_checkin_time: "23:00", weekly_checkin_time: "10:00", weekly_checkin_day: "saturday" };
const posts = [], unknown = [];
let stream, building = [], revisions = {}, cursor = 0;
const job = (id, status, revision) => { cursor++; stream.write(`id: ${cursor}\nevent: job\ndata: ${JSON.stringify({ id, title: "Visual “Voice path”",
  kind: "visual", revision, status, cancelable: status === "running", updated: Date.now() / 1000, created: Date.now() / 1000, progress: null })}\n\n`); };
const send = (name, value) => stream.write(`event: ${name}\ndata: ${JSON.stringify(value)}\n\n`);
const read = (revision = art.revision) => ({ ...art, ...(revisions[revision] ? { shown: revision, spec: revisions[revision], sources: [{ name: "NOVA architecture", kind: "reviewed" }] } : {}),
  ...(building[0] ? { building: { job: building[0].job, title: "", blocks: building[0].blocks } } : {}) });
const checkins = () => ({ zone: "America/Chicago", settings, upcoming: [], recent: [{ kind: "morning", mode: "preview", action: "quiet", reason: "no_change",
  rationale: "Your day already matches the plan.", title: "", body: "", at: "2026-12-28T08:00:00-06:00", facts: ["No conflicts"] }] });
const types = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".png": "image/png", ".woff2": "font/woff2" };
const server = createServer({ key: readFileSync(key), cert: readFileSync(cert) }, async (request, response) => {
  const url = new URL(request.url, "https://nova.home.arpa"), path = url.pathname;
  const json = (value, status = 200) => { response.writeHead(status, { "content-type": "application/json" }); response.end(JSON.stringify(value)); };
  let body = "";
  for await (const part of request) body += part;
  if (request.method === "POST") posts.push({ path, body: body && JSON.parse(body), token: request.headers["idempotency-key"] });
  if (path === "/api/v2/jobs") return json({ jobs: [], cursor });
  if (path === "/api/v2/jobs/stream") { response.writeHead(200, { "content-type": "text/event-stream" }); response.write(": ok\n\n"); stream = response; return; }
  if (path === "/api/v2/artifacts" && request.method === "GET") return json({ building: building.map(b => ({ job: b.job, id: art.id, request: "Voice path" })),
    visuals: art.revision ? [{ id: art.id, title: art.title, revision: art.revision, updated: 1798440000, outline: [] }] : [] });
  if (path === "/api/v2/artifacts/" + art.id) return json(read(Number(url.searchParams.get("revision")) || undefined));
  if (path === `/api/v2/artifacts/${art.id}/revisions`) return json({ status: "queued", artifact: art.id, job: "viz_2" });
  if (path === "/api/v2/checkins/practice") return json({ action: "invite", reason: "conflict", rationale: "Two events overlap.", title: "Quick look at today?",
    body: "Gym and lab overlap at 3.", facts: ["Gym overlaps lab"] });
  if (path === "/api/v2/checkins") { if (body) { const b = JSON.parse(body); settings[b.key] = b.value; } return json(checkins()); }
  if (path === "/api/v2/schedule") return json({ zone: "America/Chicago", fallback: false, rules: [], events: [], outbox: [], interactions: [] });
  if (path === "/api/v2/threads") return json(request.method === "POST" ? { id: "t1" } : []);
  if (path === "/api/v2/threads/t1") return json({ turns: [{ id: 1, role: "assistant", text: "Drawing it now." }], cursor: 0 });
  if (path === "/api/v2/threads/t1/stream") { response.writeHead(200, { "content-type": "text/event-stream" }); response.write(": ok\n\n"); return; }
  if (path === "/api/v2/usage") return json({ models: {}, budget: { month_usd: 0, warn_usd: 1, limit_usd: 2 }, calls: [] });
  if (path.startsWith("/api/")) { unknown.push(path); return json({}, 404); }
  const file = join(dist, normalize(path === "/" ? "/index.html" : path));
  if (!existsSync(file)) return response.writeHead(404).end();
  response.writeHead(200, { "content-type": types[extname(file)] || "application/octet-stream" }).end(readFileSync(file));
}).listen(8443);
const browser = await browsers[engine].launch();
const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, ignoreHTTPSErrors: true });
const page = await context.newPage();
const errors = [], results = [];
page.on("pageerror", e => errors.push(String(e)));
const check = (name, ok, note = "") => { results.push(!!ok); console.log(`${engine} ${ok ? "pass" : "FAIL"} ${name} ${note}`); };
const shot = name => shots && page.screenshot({ path: `${shots}/${engine}-home-${name}.png` });
const seen = async (locator, wait = 4000) => locator.first().waitFor({ state: "visible", timeout: wait }).then(() => true, () => false);
page.setDefaultTimeout(6000);
await page.goto("https://nova.home.arpa:8443/");
await page.getByRole("button", { name: "Visuals" }).waitFor();
while (!stream) await page.waitForTimeout(50);
const sheet = page.locator(".visual-sheet");
check("nothing opens by itself at first", await sheet.count() === 0);

building = [{ job: "viz_1", blocks: [] }];
job("viz_1", "running", 1);
check("a requested visual opens and says it is drawing", await seen(sheet.getByText("Drawing…")));
send("visual", { job: "viz_1", id: art.id, title: "NOVA voice path", blocks: [{ ...map, nodes: [map.nodes[0]], edges: [] }] });
check("the first part appears while the rest is drawn", await seen(sheet.getByRole("button", { name: /Phone/ })) && await sheet.getByRole("button", { name: /Gateway/ }).count() === 0);
building[0].blocks = [map];
send("visual", { job: "viz_1", id: art.id, title: "NOVA voice path", blocks: [map] });
check("finished parts appear early", await seen(sheet.getByRole("button", { name: /Gateway/ })));
revisions[1] = { title: art.title, summary: "How a request travels.", blocks: [map] };
Object.assign(art, { revision: 1, history: [{ revision: 1, created: 1, request: "Voice path", changes: [] }] });
building = [];
job("viz_1", "succeeded", 3);
check("the finished version replaces the preview", await seen(sheet.getByText("Description")) && await sheet.getByText("Drawing…").count() === 0);
const free = await page.evaluate(() => { const r = document.querySelector("#talk").getBoundingClientRect();
  return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)?.closest("#talk") !== null; });
check("Talk stays reachable behind the sheet", free);
await sheet.getByRole("button", { name: /Gateway/ }).click();
check("a part explains itself", await seen(sheet.getByText("Explains Gateway", { exact: true })));
await page.waitForTimeout(150);
await shot("sheet");

await sheet.getByRole("textbox", { name: "Change this visual" }).fill("Move Engine down");
await sheet.getByRole("button", { name: "Change", exact: true }).click();
await page.waitForTimeout(300);
const edit = posts.find(p => p.path.endsWith("/revisions"));
check("a typed change names the version it was made from", edit?.body.base === 1 && edit.body.change === "Move Engine down" && edit.token?.length > 11);
building = [{ job: "viz_2", blocks: [] }];
send("visual", { job: "viz_2", id: art.id, title: art.title, blocks: [{ ...map, nodes: [...map.nodes, node("Cache", 2, 1)] }] });
check("a change shows on the open visual while it is made", await seen(sheet.getByRole("button", { name: /Cache/ })) && await seen(sheet.getByText("Updating…")));
building = [];
revisions[2] = { ...revisions[1], blocks: [{ ...map, nodes: [map.nodes[0], map.nodes[1], node("Engine", 1, 2)] }] };
Object.assign(art, { revision: 2, history: [...art.history, { revision: 2, created: 2, request: "Move Engine down", changes: ["Moved Engine"] }] });
job("viz_2", "succeeded", 1);
check("the change is described", await seen(sheet.getByText("Moved Engine")));
await sheet.getByRole("button", { name: "Previous" }).click();
check("earlier versions stay available", await seen(sheet.getByText("Version 1 of 2")));

// Closing must never lose a visual, on Home or during voice.
await sheet.getByRole("button", { name: "Close" }).click();
await page.getByRole("button", { name: "Visuals" }).first().click();
await sheet.getByRole("button", { name: /NOVA voice path/ }).click();
check("a closed visual reopens from the list", await seen(sheet.getByText("Version 2 of 2")));
await sheet.getByRole("button", { name: "Close" }).click();
await page.locator("#talk").click();
const back = page.locator("#voice-visuals button");
await page.waitForFunction(() => !document.getElementById("voice").inert, null, { timeout: 8000 });
await page.waitForTimeout(700);
await shot("voice");
await back.click();
check("a closed visual reopens during voice", await seen(sheet.getByText("Version 2 of 2")));
await shot("voice-open");
await back.click();
check("the same button closes it", await sheet.count() === 0);
send("open-visual", { token: "t1", id: art.id, revision: 1 });
check("NOVA can open a saved visual", await seen(sheet.getByText("Version 1 of 2")));
await sheet.getByRole("button", { name: "Close" }).click();
send("open-visual", { token: "t1", id: art.id, revision: 1 });
await page.waitForTimeout(250);
check("a repeated request does not reopen it", await sheet.count() === 0);
await page.getByRole("button", { name: "Close voice" }).click();
await page.waitForFunction(() => !document.getElementById("home").inert, null, { timeout: 8000 });
send("open-visual", { token: "t2", id: art.id, revision: 1 });
await seen(sheet.getByText("Version 1 of 2"));

await page.getByRole("button", { name: "Text", exact: true }).first().dispatchEvent("click");
const dialog = page.locator("dialog.conversation");
check("the visual stays open beside text", await seen(dialog.locator(".visual-sheet").getByText("Version 1 of 2")));
await dialog.locator(".visual-sheet").getByRole("textbox").fill("usable");
check("it can be used inside the text screen", await dialog.locator(".visual-sheet").getByRole("textbox").inputValue() === "usable");
await shot("text");
await dialog.locator(".visual-sheet").getByRole("button", { name: "Close" }).click();
check("closing it leaves the conversation open", await seen(dialog.getByText("Drawing it now.")) && await sheet.count() === 0);
await dialog.getByRole("button", { name: "Close" }).click();

await page.getByRole("button", { name: "Schedule" }).click();
await page.getByLabel("Morning mode").waitFor();
await shot("checkins");
await page.getByLabel("Morning mode").selectOption("on");
await page.waitForTimeout(300);
check("a check-in mode is saved", posts.some(p => p.path === "/api/v2/checkins" && p.body.key === "morning_checkin" && p.body.value === "on") && await page.getByLabel("Morning mode").inputValue() === "on");
await page.getByRole("button", { name: "Try now" }).first().click();
check("a practice check-in shows its reasoning", await seen(page.getByText("Two events overlap.")));
await shot("practice");
check("no sideways scrolling", await page.evaluate(() => document.documentElement.scrollWidth) <= 390);
check("no page errors", !errors.length, errors.slice(0, 2).join(" | "));
console.log("unmocked", [...new Set(unknown)].join(" "));
await browser.close();
process.exit(results.every(Boolean) ? 0 : 1);
