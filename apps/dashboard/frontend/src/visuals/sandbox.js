/** Documents for generated content. They run in an opaque origin with no network or storage. */

const COLORS = { ink: "#e7f4ec", muted: "#a3b9ad", line: "#456b5a", surface: "#13281f", mint: "#9ce9ac",
  amber: "#ffc071", blue: "#7fb8f5", violet: "#b9acf7", coral: "#f59a8b" };
const theme = `:root{color-scheme:dark;${Object.entries(COLORS).map(([k, v]) => `--${k}:${v}`).join(";")}}
*{box-sizing:border-box}html,body{margin:0;background:#13281f;color:var(--ink);font:15px/1.45 system-ui,sans-serif;overflow-wrap:anywhere}
body{padding:8px}svg{display:block;max-width:100%}`;
const page = (policy, head, body) => `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; ${policy}">
<meta name="viewport" content="width=device-width">${head}</head><body>${body}</body></html>`;

/** Scripts stay off entirely, so markup cannot run even if validation missed something. */
export function staticDocument(html, reveal) {
  // A new illustration comes in piece by piece. Only opacity changes, so drawn transforms stay intact.
  const steps = Array.from({ length: 24 }, (_, i) => `svg>:nth-child(${i + 1}){animation-delay:${i * 110}ms}`).join("");
  const motion = reveal ? `@media (prefers-reduced-motion:no-preference){svg>*{animation:arrive .5s ease-out backwards}
${steps}svg>:nth-child(n+25){animation-delay:2.7s}}@keyframes arrive{from{opacity:0}}` : "";
  return page("style-src 'unsafe-inline'", `<style>${theme}${motion}</style>`, html);
}

/* Runs first in every worker. It keeps private copies of what it needs, then removes the rest. */
const PRELUDE = `(() => {
  const send = self.postMessage.bind(self), text = JSON.stringify, listen = self.addEventListener.bind(self);
  for (const name of ["fetch","XMLHttpRequest","WebSocket","WebSocketStream","WebTransport","EventSource","importScripts",
    "Worker","SharedWorker","BroadcastChannel","indexedDB","caches","navigator","postMessage","close","crypto","Notification",
    "setInterval","setTimeout","requestAnimationFrame","OffscreenCanvas","WebAssembly","onmessage"]) {
    for (let at = self; at; at = Object.getPrototypeOf(at)) { try { delete at[name]; } catch {} }
    try { Object.defineProperty(self, name, { value: undefined, configurable: false, writable: false }); } catch {}
  }
  listen("message", event => {
    event.stopImmediatePropagation();
    const { turn, inputs, width, height } = event.data;
    let out;
    try { out = text({ turn, ops: self.draw(inputs, width, height) }); } catch { out = text({ turn, ops: null }); }
    send(out.length > 200000 ? text({ turn, ops: null }) : out);
  });
})();
`;

/* Trusted host inside the frame. It owns the page, the clock and every pixel. */
function host(config) {
  const NS = "http://www.w3.org/2000/svg";
  const { controls, program, height, channel, artifact, revision, origin, probe, colors, prelude } = config;
  const WIDTH = 360;
  const tell = (kind, value) => window.parent.postMessage({ channel, artifact, revision, kind, value }, origin);
  const spawn = source => {
    const url = URL.createObjectURL(new Blob([source], { type: "text/javascript" }));
    const worker = new Worker(url);
    // An opaque origin loses the source if this is released before the worker starts.
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    return worker;
  };
  const once = (source, message, wait) => new Promise(resolve => {
    let worker;
    const done = value => { clearTimeout(timer); worker?.terminate(); resolve(value); };
    const timer = setTimeout(() => done("timeout"), wait);
    try {
      worker = spawn(source);
      worker.onmessage = event => done(event.data);
      worker.onerror = event => { event.preventDefault(); done("error"); };
      worker.postMessage(message);
    } catch { done("error"); }
  });
  const throws = check => { try { check(); return false; } catch { return true; } };

  // WebKit answers with an empty string where Chromium throws.
  const cookies = () => { try { return document.cookie; } catch { return ""; } };

  /* Prove isolation on this device before any generated program runs. */
  async function isolated() {
    if (self.origin !== "null" || !throws(() => window.parent.document.body) || !throws(() => localStorage.length)
        || cookies()) return "origin";
    const network = await once(`onmessage = async event => {
      const url = event.data; let open = false;
      try { await fetch(url, { mode: "no-cors" }); open = true; } catch {}
      try { importScripts(url); open = true; } catch (e) { if (e && e.name === "SyntaxError") open = true; }
      try { const x = new XMLHttpRequest(); x.open("GET", url, false); x.send(); open = true; } catch {}
      postMessage(open ? "open" : "closed"); }`, probe, 3000);
    if (network !== "closed") return "network " + network;
    if (await once("onmessage = () => { while (true) {} }", 0, 250) !== "timeout") return "loop";
    const after = await once(prelude + "function draw() { return typeof fetch + typeof importScripts + typeof postMessage; }",
      { turn: 1, inputs: {}, width: 1, height: 1 }, 3000);
    return after === JSON.stringify({ turn: 1, ops: "undefinedundefinedundefined" }) ? "" : "worker";
  }

  const real = (v, limit = 4000) => typeof v === "number" && Number.isFinite(v) && Math.abs(v) <= limit;
  const paint = (v, fallback) => v === undefined || v === null || v === "none" ? fallback
    : Object.hasOwn(colors, v) ? colors[v] : fallback;
  function shape(op) {
    if (!op || typeof op !== "object") return;
    const make = (tag, values) => {
      const node = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(values)) if (v !== undefined) node.setAttribute(k, String(v));
      return node;
    };
    const stroke = { stroke: paint(op.stroke, "none"), "stroke-width": real(op.width, 40) ? Math.abs(op.width) : 2,
      "stroke-linecap": "round", "stroke-linejoin": "round" };
    if (op.op === "rect" && [op.x, op.y, op.w, op.h].every(v => real(v)) && op.w >= 0 && op.h >= 0)
      return make("rect", { x: op.x, y: op.y, width: op.w, height: op.h, rx: real(op.r, 500) ? Math.abs(op.r) : 0, fill: paint(op.fill, "none"), ...stroke });
    if (op.op === "circle" && [op.x, op.y, op.r].every(v => real(v)) && op.r >= 0)
      return make("circle", { cx: op.x, cy: op.y, r: op.r, fill: paint(op.fill, "none"), ...stroke });
    if (op.op === "line" && [op.x1, op.y1, op.x2, op.y2].every(v => real(v)))
      return make("line", { x1: op.x1, y1: op.y1, x2: op.x2, y2: op.y2, ...stroke, stroke: paint(op.stroke, colors.muted),
        "stroke-dasharray": op.dash ? "5 4" : undefined });
    if (op.op === "path" && Array.isArray(op.points) && op.points.length > 1 && op.points.length <= 2000 &&
        op.points.every(p => Array.isArray(p) && real(p[0]) && real(p[1])))
      return make("path", { d: op.points.map((p, i) => (i ? "L" : "M") + p[0].toFixed(2) + " " + p[1].toFixed(2)).join("") + (op.closed ? "Z" : ""),
        // An open path is a line. Filling it would cover what is behind it.
        fill: op.closed ? paint(op.fill, "none") : "none", ...stroke });
    if (op.op === "text" && real(op.x) && real(op.y) && ["string", "number"].includes(typeof op.text)) {
      const node = make("text", { x: op.x, y: op.y, fill: paint(op.fill, colors.ink), "font-size": real(op.size, 60) ? Math.max(12, op.size) : 14,
        "font-weight": op.bold ? 650 : 400, "text-anchor": ["middle", "end"].includes(op.anchor) ? op.anchor : "start" });
      node.textContent = String(op.text).slice(0, 120);
      return node;
    }
  }

  const picture = document.getElementById("picture"), panel = document.getElementById("controls");
  const inputs = Object.fromEntries(controls.map(c => [c.id, c.value]));
  let worker, turn = 0, waiting = false, dirty = false, timer, failures = 0, drawn = false, over = false;
  function stop(reason) {
    over = true;
    clearTimeout(timer);
    worker?.terminate();
    for (const field of panel.querySelectorAll("input")) field.disabled = true;
    tell("stopped", reason);
  }
  function fail() {
    clearTimeout(timer);
    worker?.terminate();
    worker = undefined;
    waiting = false;
    // A valid earlier picture stays visible after one bad frame.
    if (++failures >= 3 || !drawn) stop(drawn ? "slow" : "broken");
    else if (dirty) request();
  }
  function request() {
    if (over) return;
    if (waiting) { dirty = true; return; }
    dirty = false;
    waiting = true;
    const fresh = !worker;
    const mine = ++turn;
    if (fresh) {
      worker = spawn(prelude + program);
      worker.onerror = event => { event.preventDefault(); fail(); };
      worker.onmessage = event => {
        if (!waiting || typeof event.data !== "string" || event.data.length > 200000) return fail();
        let answer;
        try { answer = JSON.parse(event.data); } catch { return fail(); }
        if (answer?.turn !== turn || !Array.isArray(answer.ops) || !answer.ops.length || answer.ops.length > 600) return fail();
        const nodes = answer.ops.map(shape);
        if (nodes.some(n => !n)) return fail();
        clearTimeout(timer);
        picture.replaceChildren(...nodes);
        waiting = false;
        if (!drawn) { drawn = true; tell("ready"); }
        if (dirty) requestAnimationFrame(request);
      };
    }
    timer = setTimeout(fail, fresh ? 1500 : 500);
    worker.postMessage({ turn: mine, inputs: { ...inputs }, width: WIDTH, height });
  }

  for (const control of controls) {
    const field = document.createElement("fieldset"), label = document.createElement("legend");
    field.append(label);
    if (control.kind === "slider") {
      const input = Object.assign(document.createElement("input"), { type: "range", min: control.min, max: control.max,
        step: control.step, value: control.value });
      input.setAttribute("aria-label", control.label);
      const show = () => { label.textContent = control.label + " · " + input.value; };
      input.addEventListener("input", () => { inputs[control.id] = Number(input.value); show(); request(); });
      show();
      field.append(input);
    } else {
      label.textContent = control.label;
      control.options.forEach((option, i) => {
        const wrap = document.createElement("label");
        const input = Object.assign(document.createElement("input"), { type: "radio", name: control.id, checked: i === control.value });
        input.addEventListener("change", () => { inputs[control.id] = i; request(); });
        wrap.append(input, option);
        field.append(wrap);
      });
    }
    panel.append(field);
  }
  picture.setAttribute("viewBox", `0 0 ${WIDTH} ${height}`);
  new ResizeObserver(() => tell("size", Math.ceil(document.documentElement.getBoundingClientRect().height))).observe(document.documentElement);
  isolated().then(problem => problem ? stop("isolation " + problem) : request(), () => stop("isolation"));
}

/** Only this fixed host may run. The nonce admits nothing the model wrote. */
export function interactiveDocument(block, { channel, artifact, revision, origin }) {
  const config = JSON.stringify({ controls: block.controls, program: block.program, height: block.height, channel, artifact,
    revision, origin, probe: origin + "/brand/nova-icon-180.png", colors: COLORS, prelude: PRELUDE }).replace(/</g, "\\u003c");
  const css = `fieldset{border:0;margin:0 0 6px;padding:0;min-width:0}legend{padding:0;color:var(--muted);font-variant-numeric:tabular-nums}
input[type=range]{width:100%;height:44px;margin:0;accent-color:var(--mint)}label{display:inline-flex;align-items:center;gap:6px;min-height:44px;margin-right:16px}
input[type=radio]{width:20px;height:20px;accent-color:var(--mint)}:focus-visible{outline:2px solid var(--amber);outline-offset:2px}#picture{width:100%;margin:4px 0}`;
  return page(`script-src 'nonce-${channel}'; worker-src blob:; style-src 'nonce-${channel}'`,
    `<style nonce="${channel}">${theme}${css}</style>`,
    `<svg id="picture" aria-hidden="true"></svg><div id="controls"></div><script nonce="${channel}">(${host.toString()})(${config})</script>`);
}

/** Accept only messages from this frame for this exact revision. */
export function readMessage(event, frame, expected) {
  const data = event.data;
  if (!frame || event.source !== frame.contentWindow || event.origin !== "null" || !data || typeof data !== "object") return;
  if (data.channel !== expected.channel || data.artifact !== expected.artifact || data.revision !== expected.revision) return;
  if (data.kind === "size") return Number.isFinite(data.value) ? { kind: "size", value: Math.min(1500, Math.max(120, data.value)) } : undefined;
  if (data.kind === "ready") return { kind: "ready" };
  if (data.kind === "stopped") return { kind: "stopped", value: String(data.value).slice(0, 40) };
}
