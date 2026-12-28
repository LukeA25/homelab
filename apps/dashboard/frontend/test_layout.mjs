// Checks many diagram layouts for overlaps. Usage: node test_layout.mjs [saved.json ...]
import { build } from "esbuild";
import { readFileSync } from "node:fs";

const out = await build({ entryPoints: ["src/visuals/layout.ts"], bundle: true, write: false, format: "esm" });
const { arrange, sentence } = await import("data:text/javascript;base64," + Buffer.from(out.outputFiles[0].text).toString("base64"));
const hit = (a, b, by = 0) => a.x + by < b.x + b.w && b.x + by < a.x + a.w && a.y + by < b.y + b.h && b.y + by < a.y + a.h;
const runs = points => points.slice(1).map((p, i) => ({ x: Math.min(p.x, points[i].x), y: Math.min(p.y, points[i].y), w: Math.abs(p.x - points[i].x), h: Math.abs(p.y - points[i].y) }));

function flaws(block) {
  const plan = arrange(block), found = [];
  const boxes = [...plan.nodes].map(([id, p]) => ({ id, x: p.x - plan.w / 2, y: p.y - plan.h / 2, w: plan.w, h: plan.h }));
  const lines = plan.links.map(l => ({ ...l, runs: runs(l.points) }));
  if (plan.links.length !== block.edges.length) found.push("link missing");
  for (const { edge, runs, label, points } of lines) {
    if (runs.some(r => r.w > .1 && r.h > .1)) found.push("slanted link");
    // Lines have no thickness here, so give them one before testing.
    for (const b of boxes) if (runs.some(r => hit({ x: r.x - .5, y: r.y - .5, w: r.w + 1, h: r.h + 1 }, b, edge.source === b.id || edge.target === b.id ? 8 : 0))) found.push("link through a part");
    for (const [p, id] of [[points[0], edge.source], [points.at(-1), edge.target]]) {
      const b = boxes.find(b => b.id === id), dx = Math.max(b.x - p.x, p.x - b.x - b.w), dy = Math.max(b.y - p.y, p.y - b.y - b.h);
      if (Math.max(dx, dy) > 4 || Math.max(dx, dy) < -plan.w / 2) found.push("link not touching its part");
    }
    if (edge.label && !label) found.push("label missing");
    if (label) {
      if (boxes.some(b => hit(b, label))) found.push("label on a part");
      if (plan.groups.some(g => hit(g.title, label))) found.push("label on a group title");
      if (lines.some(o => o.label && o !== lines.find(l => l.edge === edge) && hit(o.label, label))) found.push("labels overlap");
      if (lines.some(o => o.edge !== edge && o.runs.some(r => hit({ x: r.x - .5, y: r.y - .5, w: r.w + 1, h: r.h + 1 }, label, 1)))) found.push("line through another label");
    }
    for (const o of lines) if (o.edge.id < edge.id) {
      const tree = !o.edge.both && !edge.both && o.edge.dashed === edge.dashed && (o.edge.source === edge.source || o.edge.target === edge.target);
      if (!tree && o.runs.some(a => runs.some(b => a.w && b.w && Math.abs(a.y - b.y) < 2 && Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x) > 6
        || a.h && b.h && Math.abs(a.x - b.x) < 2 && Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y) > 6))) found.push("links drawn on top of each other");
    }
    if (plan.groups.some(g => runs.some(r => hit({ x: r.x - .5, y: r.y - .5, w: r.w + 1, h: r.h + 1 }, g.title, 1)))) found.push("link through a group title");
  }
  return { found: [...new Set(found)], plan };
}

let seed = 7;
const rnd = n => (seed = seed * 16807 % 2147483647) % n;
const word = ["Gateway", "Load balancer", "Payments service", "Users DB", "Phone", "Business logic", "API / routes", "Queue", "Notification worker", "Cache"];
const link = ["", "", "requests", "reads and writes", "owns / accesses", "when needed", "delegated request"];
const shapes = ["box", "round", "store", "circle", "cloud"];
/** Mostly links between neighbors, as the drawing rules ask, plus some long ones. */
function sample(parts, wide, busy) {
  const nodes = [], cells = new Set();
  while (nodes.length < parts) {
    const col = rnd(wide), row = rnd(Math.ceil(parts / wide) + 2);
    if (cells.has(col + "," + row)) continue;
    cells.add(col + "," + row);
    nodes.push({ id: "n" + nodes.length, label: word[rnd(word.length)], detail: "", col, row, shape: shapes[rnd(5)], tone: "mint", icon: rnd(4) ? "server" : "none" });
  }
  const edges = [], pairs = new Set();
  for (let i = 1; i < parts; i++) for (let n = 0; n < (rnd(100) < busy ? 2 : 1); n++) {
    const near = nodes.slice(0, i).sort((a, b) => Math.abs(a.col - nodes[i].col) + Math.abs(a.row - nodes[i].row) - Math.abs(b.col - nodes[i].col) - Math.abs(b.row - nodes[i].row));
    const other = near[rnd(Math.min(near.length, rnd(4) ? 2 : 9))].id, key = other + nodes[i].id;
    if (pairs.has(key)) continue;
    pairs.add(key);
    edges.push({ id: "e" + edges.length, source: other, target: nodes[i].id, label: link[rnd(link.length)], dashed: !rnd(6), both: !rnd(3) });
  }
  return { type: "diagram", id: "d", heading: "", nodes, edges, groups: [] };
}

let failed = false;
const check = (name, ok, note = "") => { failed ||= !ok; console.log(`${ok ? "pass" : "FAIL"} ${name} ${note}`); };
check("labels start with a capital", sentence("static assets") === "Static assets" && sentence("iPhone") === "iPhone" && sentence("nginx.conf") === "nginx.conf" && sentence("p95 latency") === "p95 latency" && sentence("API calls") === "API calls");
const sets = { "typical diagrams": [Array.from({ length: 250 }, () => sample(4 + rnd(6), 3, 25)), .04], "crowded diagrams": [Array.from({ length: 80 }, () => sample(12 + rnd(8), 4, 60)), .3] };
for (const file of process.argv.slice(2)) sets["saved " + file.split("/").at(-1)] = [JSON.parse(readFileSync(file)).flatMap(v => v.spec.blocks.filter(b => b.type === "diagram")), 0];
for (const [name, [blocks, allowed]] of Object.entries(sets)) {
  const count = {}, times = [];
  let bad = 0;
  blocks.forEach((b, i) => { const t = performance.now(), { found } = flaws(b); times.push(performance.now() - t); if (found.length) bad++;
    for (const f of found) (count[f] ||= []).push(i); });
  times.sort((a, b) => a - b);
  // Random links can leave no clear spot for a label. Nothing else may ever go wrong.
  check(name, bad <= blocks.length * allowed && Object.keys(count).every(k => k === "line through another label"), `${blocks.length - bad}/${blocks.length} clean, ${times[times.length >> 1].toFixed(0)} ms typical, ${times.at(-1).toFixed(0)} ms worst ` +
    Object.entries(count).map(([k, v]) => `${k}: ${v.length} (${v.slice(0, 4)})`).join("; "));
}
process.exit(failed ? 1 : 0);
