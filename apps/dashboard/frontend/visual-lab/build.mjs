// Builds the visual lab, a temporary page for tuning how diagrams look.
//   node visual-lab/build.mjs <saved visuals.json> <output folder>
import { build } from "esbuild";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";

const [, , saved, out] = process.argv;
const samples = new Map();
for (const { title, spec } of JSON.parse(readFileSync(saved))) for (const block of spec.blocks)
  if (block.type === "diagram") samples.set(`${title} · ${block.heading}`, { name: block.heading || title, block });
const bundle = await build({ entryPoints: [import.meta.dirname + "/main.tsx", import.meta.dirname + "/lab.css"], bundle: true, write: false, outdir: "/o", minify: true,
  jsx: "automatic", target: ["es2020", "safari14"], define: { "process.env.NODE_ENV": '"production"' } });
const pick = (name) => bundle.outputFiles.find(f => f.path.endsWith(name)).text;
const safe = text => text.replace(/<\/(script)/gi, "<\\/$1");
mkdirSync(out, { recursive: true });
writeFileSync(out + "/index.html", `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>NOVA visual lab</title><style>${pick("main.css")}${pick("lab.css")}</style><div id="app"></div>
<script>window.SAMPLES=${JSON.stringify([...samples.values()].reverse()).replace(/</g, "\\u003c")}</script><script>${safe(pick("main.js"))}</script></html>`);
console.log(samples.size, "diagrams");
