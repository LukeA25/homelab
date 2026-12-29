// Every look is six independent parts, so any part can be swapped into another look.
// Color roles: bg page, panel surface, raised control, line rule, ink text, muted secondary text,
// accent actions and NOVA, on text over accent, signal second highlight, bad over budget or overdue.
const pal = (bg, panel, raised, line, ink, muted, accent, on, signal, bad) => ({ bg, panel, raised, line, ink, muted, accent, on, signal, bad });
const COLORS = {
  circuit: { name: "Circuit green",
    dark: pal("#0c1a15", "#152b22", "#1f3d31", "#3b6251", "#e7f4ec", "#a3b9ad", "#9ce9ac", "#0b2014", "#ffc071", "#ff8f8c"),
    light: pal("#dfe9e2", "#f1f7f3", "#d0dfd5", "#9db8a7", "#12271f", "#465d51", "#17633a", "#ffffff", "#87490a", "#a92926"),
    accents: [["Mint"], ["Amber", "#ffc071", "#87490a"], ["Cyan", "#86dcef", "#0b6076"]] },
  board: { name: "Solder mask and copper",
    dark: pal("#07291f", "#0b3528", "#124737", "#34715a", "#f5f2e8", "#adc9ba", "#eeb27c", "#2a1504", "#93e2b8", "#ffa08d"),
    light: pal("#e6e6dc", "#f7f7f1", "#d8d8ca", "#b5b5a2", "#14251d", "#4f5b52", "#84450f", "#ffffff", "#125f42", "#a52a1d"),
    accents: [["Copper"], ["Gold", "#f0d06a", "#6f5200"], ["Tin", "#cfdcd8", "#3e4f49"]] },
  atlas: { name: "Night sky and chart ink",
    dark: pal("#0c1226", "#131b36", "#1e294b", "#3b4a76", "#f3ecd9", "#aeb5cd", "#f0cf86", "#231a05", "#9fc6f5", "#f5a092"),
    light: pal("#dfe4ec", "#eff2f7", "#ccd4e1", "#a2aec4", "#18203c", "#4d566e", "#24408a", "#ffffff", "#80500a", "#a32c20"),
    accents: [["Starlight"], ["Sky blue", "#9fc6f5", "#1d5790"], ["Red giant", "#f5a184", "#9a3617"]] },
  instrument: { name: "Warm gray and orange",
    dark: pal("#1b1c1c", "#272828", "#353636", "#525352", "#f0f0ec", "#b3b5af", "#ff8449", "#210e04", "#83cdb7", "#ff9797"),
    light: pal("#d8d9d3", "#e9eae5", "#f8f8f5", "#aeafa7", "#1a1b1a", "#51534e", "#a93004", "#ffffff", "#175c4c", "#9f1a2c"),
    accents: [["Orange"], ["Signal green", "#7fd6a0", "#13613a"], ["Yellow", "#f2cf4a", "#6b5000"]] },
  glass: { name: "Lagoon and dawn",
    dark: pal("#091716", "#1a2c2a", "#2c403e", "#46605d", "#f2faf8", "#b4c8c4", "#78e6c4", "#04221a", "#ffcb90", "#ffa19b"),
    light: pal("#d5e8e4", "#f0f8f6", "#ffffff", "#a4c1bb", "#0e2421", "#435d58", "#0a6553", "#ffffff", "#80490d", "#a62a2a"),
    accents: [["Lagoon"], ["Dawn", "#ffcb90", "#80490d"], ["Ice", "#a9d6ff", "#175a94"]] },
  quiet: { name: "Black, white, one green",
    dark: pal("#000000", "#121413", "#212423", "#383d3a", "#f3f5f3", "#a0a7a3", "#7fe0a0", "#04200f", "#e9d29a", "#ff9a94"),
    light: pal("#ffffff", "#f3f5f3", "#e5e8e6", "#c9cecb", "#101211", "#5a605d", "#146c41", "#ffffff", "#735310", "#ab2723"),
    accents: [["Green"], ["White", "#f3f5f3", "#101211"], ["Blue", "#9cc4ff", "#1f55a8"]] },
};
const FONTS = {
  circuit: { name: "Chakra Petch and Barlow", brand: "Orbitron", head: '"Chakra Petch"', body: "Barlow", data: '"IBM Plex Mono"', weight: 600, brandWeight: 700, brandSpace: ".04em" },
  board: { name: "B612, a cockpit display face", brand: '"B612 Mono"', head: "B612", body: "B612", data: "B612", weight: 700, brandWeight: 700, brandSpace: "0", scale: .93 },
  atlas: { name: "Caslon and Alegreya Sans", brand: '"Libre Caslon Display"', head: '"Libre Caslon Display"', body: '"Alegreya Sans"', data: '"Alegreya Sans"', weight: 400, brandWeight: 400, brandSpace: ".08em", scale: 1.06, headScale: 1.16 },
  instrument: { name: "Archivo", brand: "Archivo", head: "Archivo", body: "Archivo", data: "Archivo", weight: 650, brandWeight: 800, brandSpace: "-.02em" },
  glass: { name: "Your iPhone's own font", brand: "ui-rounded, system-ui", head: "ui-rounded, system-ui", body: "system-ui", data: "ui-rounded, system-ui", weight: 650, brandWeight: 700, brandSpace: "0" },
  quiet: { name: "Hanken Grotesk", brand: '"Hanken Grotesk"', head: '"Hanken Grotesk"', body: '"Hanken Grotesk"', data: '"Hanken Grotesk"', weight: 600, brandWeight: 700, brandSpace: "-.03em", headScale: 1.08 },
};
const SHAPES = { circuit: "Cut corners", board: "Component outlines", atlas: "Ruled lines", instrument: "Raised keys", glass: "Frosted glass", quiet: "No boxes" };
const BACKS = { circuit: "Circuit traces", board: "Routed buses", atlas: "Star chart", instrument: "Speaker grille", glass: "Soft light", quiet: "Plain" };
const CORES = { circuit: "Radial circuit", board: "Chip", atlas: "Exploding star", instrument: "Dial", glass: "Orb", quiet: "Voice bars" };
const PARTS = { color: ["Colors", COLORS], type: ["Lettering", FONTS], shape: ["Panels", SHAPES], back: ["Background", BACKS], core: ["NOVA symbol and icon", CORES] };
const THEMES = [
  ["circuit", "Circuit", "What you have now, on every screen", "dark"],
  ["board", "Copper", "The circuit idea, drawn like a real board", "dark"],
  ["atlas", "Star chart", "Named after what a nova is", "dark"],
  ["instrument", "Instrument", "A well-made desk device", "light"],
  ["glass", "Glass", "Closest to a native iPhone app", "dark"],
  ["quiet", "Quiet", "Almost nothing but your information", "dark"],
].map(([id, name, note, mode]) => ({ id, name, note, mode, color: id, type: id, shape: id, back: id, core: id, accent: 0, detail: 60, round: 100, size: 100, tint: false }));

const turn = 2 * Math.PI, P = (r, a) => `${(r * Math.cos(a)).toFixed(2)} ${(r * Math.sin(a)).toFixed(2)}`;
const each = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join("");
const arc = (r, a, b) => `M${P(r, a)}A${r} ${r} 0 ${b - a > Math.PI ? 1 : 0} 1 ${P(r, b)}`;
// NOVA itself. .spin turns, .beat reacts to sound, .fine disappears at small sizes.
const CORE = {
  circuit: () => `<g class="fine spin slow">${each(4, i => `<path class="l" d="${arc(92, i * turn / 4, i * turn / 4 + 1)}"/>`)}</g><g class="fine spin back">${each(3, i => `<path class="s" d="${arc(84, i * turn / 3, i * turn / 3 + .6)}"/>`)}</g>
    <g class="a">${each(8, i => `<g transform="rotate(${i * 45})"><path d="M22 0H${i % 2 ? 44 : 66}" class="beat" style="--i:${i}"/><path class="fine" d="M34-5H46L56-15H64M34 5H46L56 15H64"/><circle cx="${i % 2 ? 48 : 70}" r="4"/></g>`)}</g><circle class="f2 pulse" r="17"/>`,
  board: () => `<g class="a">${each(4, s => `<g transform="rotate(${s * 90})">${each(3, i => { const y = (i - 1) * 17, o = (i - 1) * 27; return `<path class="beat" style="--i:${s * 3 + i}" d="M34 ${y}H46L${46 + Math.abs(o - y)} ${o}H${i === 1 ? 82 : 68}"/><circle cx="${i === 1 ? 87 : 73}" cy="${o}" r="5"/>`; })}</g>`)}</g><rect class="f" x="-33" y="-33" width="66" height="66" rx="5"/><path class="cut" d="M-12 13V-13L12 13V-13"/>`,
  atlas: () => `<g class="fine"><circle class="l" r="58"/><circle class="l" r="90"/><g class="spin slow">${each(72, i => `<path class="l" d="M${P(i % 6 ? 87 : 82, i * turn / 72)}L${P(92, i * turn / 72)}"/>`)}</g></g>
    <g class="f">${each(4, i => `<path class="beat" style="--i:${i}" transform="rotate(${i * 90})" d="M0-9Q6-3 ${i % 2 ? 78 : 78} 0Q6 3 0 9Z"/>`)}${each(4, i => `<path class="beat" style="--i:${i + 2}" transform="rotate(${45 + i * 90})" d="M0-7Q5-2 40 0Q5 2 0 7Z"/>`)}<circle class="pulse" r="13"/></g>`,
  instrument: () => `<g class="fine">${each(31, i => { const a = (-225 + i * 9) * turn / 360; return `<path class="${i % 5 ? "l" : "t"}" d="M${P(80, a)}L${P(i % 5 ? 87 : 92, a)}"/>`; })}</g><circle class="knob" r="66"/><circle class="knob2" r="54"/><g class="turnable"><path class="ptr" d="M0-50V-24"/></g>`,
  glass: () => { const id = "orb" + ++orbs, fade = (n, x, y, r) => `<radialGradient id="${id + n}" cx="${x}" cy="${y}" r="${r}"><stop class="s${n}" offset="0"/><stop class="s${n} off" offset="1"/></radialGradient>`;
    return `<defs>${fade(1, ".34", ".26", ".5")}${fade(2, ".74", ".8", ".62")}</defs><g class="orb"><circle class="o1" r="78"/><g class="spin"><circle r="78" fill="url(#${id}2)"/></g><circle r="78" fill="url(#${id}1)"/></g><circle class="rim" r="78"/>`; },
  quiet: () => `<g class="a bars">${each(5, i => { const h = [22, 46, 68, 46, 22][i]; return `<path class="beat" style="--i:${i}" d="M${(i - 2) * 24} ${-h / 2}V${h / 2}"/>`; })}</g>`,
};
let orbs = 0;
const core = (kind, size = "") => `<svg class="core core-${kind} ${size}" viewBox="-100 -100 200 200" aria-hidden="true">${CORE[kind]()}</svg>`;

// Repeatable scatter, so a look never changes between visits.
const scatter = seed => () => ((seed = seed * 16807 % 2147483647) - 1) / 2147483646;
const BACK = {
  circuit(w, h) {
    const r = scatter(7), n = Math.round(w * h / 21000), g = 13; let d = "", dots = "";
    for (let i = 0; i < n; i++) {
      const left = r() < .5, y = h * (w > 1000 ? (left && w < 1500 ? .64 + r() * .36 : .13 + r() * .87) : r()), dir = left ? 1 : -1, x = left ? -5 : w + 5, a = 40 + r() * w * .16, b = 20 + r() * 60, c = 20 + r() * w * .14, s = r() < .5 ? 1 : -1;
      for (let k = 0; k < 2; k++) { const yy = y + k * g; d += `M${x} ${yy}H${x + dir * a}l${dir * b} ${s * b}h${dir * (c - k * 12)}`; dots += `<circle cx="${x + dir * (a + b + c - k * 12)}" cy="${yy + s * b}" r="3"/>`; }
    }
    return `<path class="l" d="${d}"/><g class="dots">${dots}</g>`;
  },
  board(w, h) {
    // Buses leave the bottom center, where NOVA sits, and reach the edges.
    let d = "", dots = "", lit = "";
    const step = Math.max(9, w / 70);
    for (const side of [-1, 1]) for (let i = 0; i < 7; i++) {
      const x = w / 2 + side * (step + i * step), up = h * .93 - i * step * 1.1, out = w * .5 - 6 - (6 - i) * step * .8 - (step + i * step), top = h * (w > h ? .76 + .025 * i : .08 + .09 * i);
      const path = `M${x} ${h + 5}V${up}l${side * out * .55} ${-out * .55}h${side * out * .45}V${top}`;
      d += path; if (i % 3 === 1) lit += `<path class="lit" style="--i:${i + side}" pathLength="100" d="${path}"/>`;
      dots += `<circle cx="${x + side * out}" cy="${top}" r="4.5"/>`;
    }
    return `<path class="l wide" d="${d}"/>${lit}<g class="rings">${dots}</g>`;
  },
  atlas(w, h) {
    const r = scatter(41), cx = w * .82, cy = h * .16, m = Math.hypot(w, h);
    const rings = each(7, i => `<circle class="l" cx="${cx}" cy="${cy}" r="${m * (.1 + i * .14)}"/>`) + each(12, i => `<path class="l" d="M${cx + m * .1 * Math.cos(i * turn / 12)} ${cy + m * .1 * Math.sin(i * turn / 12)}L${cx + m * Math.cos(i * turn / 12)} ${cy + m * Math.sin(i * turn / 12)}"/>`);
    const stars = each(Math.round(w * h / 7000), () => `<circle cx="${r() * w}" cy="${r() * h}" r="${(.5 + r() ** 4 * 2.6).toFixed(1)}"/>`);
    const s = Math.min(w, h) / 390, k = (w === 1280 ? [[270, 760], [350, 705], [440, 726], [530, 672], [640, 694], [720, 654]] : []).map(([x, y]) => [x * s + (w - 390 * s) * .1, y * s * (h / s / 844)]);
    return `${rings}<g class="stars">${stars}${k.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="2.8"/>`).join("")}</g>${k.length ? `<path class="join" d="M${k.map(p => p.join(" ")).join("L")}"/>` : ""}`;
  },
  instrument(w, h) {
    // Two rows of holes along the top edge, clear of any text.
    const g = w / Math.round(w / 11); let dots = "";
    for (let x = 0; x < w / g; x++) for (const y of [5, 13]) dots += `<circle cx="${(x + (y > 9 ? 1 : .5)) * g}" cy="${y}" r="2.3"/>`;
    return `<g class="holes">${dots}</g>`;
  },
  glass: (w, h) => `<foreignObject width="${w}" height="${h}"><div xmlns="http://www.w3.org/1999/xhtml" class="light"></div></foreignObject>`,
  quiet: () => "",
};
const back = (kind, w, h) => `<svg class="back back-${kind}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${BACK[kind](w, h)}</svg>`;

function styleOf(t) {
  const mode = t.mode, c = { ...COLORS[t.color][mode] }, accent = COLORS[t.color].accents[t.accent];
  if (accent && accent[1]) c.accent = accent[mode === "dark" ? 1 : 2];
  if (t.accent && mode === "light" && c.accent === c.ink) c.on = c.bg;
  const f = FONTS[t.type], fall = ", system-ui, sans-serif";
  const vars = { ...Object.fromEntries(Object.entries(c).map(([k, v]) => [k === "accent" ? "base" : k, v])), brand: f.brand + fall, head: f.head + fall, body: f.body + fall, data: f.data + (f.data.includes("Mono") ? ", ui-monospace, monospace" : fall),
    "head-weight": f.weight, "brand-weight": f.brandWeight, "brand-space": f.brandSpace, "head-scale": f.headScale || 1, scale: (f.scale || 1) * t.size / 100, detail: t.detail / 60, r: t.round / 100 };
  return Object.entries(vars).map(([k, v]) => `--${k}:${v}`).join(";").replaceAll('"', "'");
}
