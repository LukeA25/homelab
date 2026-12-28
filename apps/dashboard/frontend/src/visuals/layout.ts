import { LOOK, type Look } from "./look";
import type { DiagramBlock, VisualEdge, VisualNode } from "./types";

export type Point = { x: number; y: number };
export type Box = { x: number; y: number; w: number; h: number };
export type Words = { lines: string[]; x: number; y: number; w: number; h: number };
export type Link = { edge: VisualEdge; points: Point[]; label?: Words };
export type Group = Box & { id: string; title: Words };
export type Layout = { w: number; h: number; nodes: Map<string, Point & { node: VisualNode; lines: string[] }>;
  links: Link[]; groups: Group[]; frame: Box };

export const ICON = 16;
const LANE = 10, CLEAR = 8, TITLE = 12;
const hit = (a: Box, b: Box, gap = 0) => a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;
const span = (a: Point, b: Point): Box => ({ x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), w: Math.abs(a.x - b.x), h: Math.abs(a.y - b.y) });

let pen: CanvasRenderingContext2D | null | undefined;
function measure(text: string, size: number) {
  if (pen === undefined) pen = typeof document === "undefined" ? null : document.createElement("canvas").getContext("2d");
  if (!pen) return text.length * size * .56;
  pen.font = `${size}px system-ui, sans-serif`;
  return pen.measureText(text).width;
}

/** Start with a capital, but leave names such as iPhone, nginx.conf and p95 alone. */
export const sentence = (text: string) => /^[a-z]+(?=$|[\s,])/.test(text) ? text[0].toUpperCase() + text.slice(1) : text;

/** Split into the fewest lines that fit, as evenly as possible. */
function wrap(text: string, size: number, width: number, most: number) {
  const words = text.split(/\s+/).filter(Boolean);
  const fill = (limit: number) => {
    const lines: string[] = [];
    for (const word of words) {
      const line = lines.length ? lines[lines.length - 1] + " " + word : word;
      if (lines.length && measure(line, size) <= limit) lines[lines.length - 1] = line;
      else lines.push(word);
    }
    return lines;
  };
  const count = Math.min(most, fill(width).length);
  let lines = fill(width);
  for (let limit = 24; limit < width; limit += 6) {
    const tight = fill(limit);
    if (tight.length <= count && tight.every(l => measure(l, size) <= width)) { lines = tight; break; }
  }
  if (lines.length > most) lines = [...lines.slice(0, most - 1), lines.slice(most - 1).join(" ")];
  return lines.map(line => {
    if (measure(line, size) <= width) return line;
    while (line.length > 1 && measure(line + "…", size) > width) line = line.slice(0, -1);
    return line.trimEnd() + "…";
  });
}
const widest = (lines: string[], size: number) => Math.max(0, ...lines.map(l => measure(l, size)));

/** How far the outline sits inside the box at this distance from the middle of a side. */
function inset(shape: string, side: number, off: number, w: number, h: number) {
  const curve = (depth: number, half: number) => depth * (1 - Math.sqrt(Math.max(0, 1 - (off / half) ** 2)));
  const upright = side % 2 === 0;
  if (shape === "circle") return upright ? curve(h / 2, w / 2) : curve(w / 2, h / 2);
  if (shape === "store") return upright ? curve(7, w / 2) : 0;
  if (shape === "cloud" && !upright) return curve(h / 2, h / 2);
  return 0;
}

// Sides and directions: 0 up, 1 right, 2 down, 3 left.
const DX = [0, 1, 0, -1], DY = [-1, 0, 1, 0];

class Heap {
  private keys: number[] = []; private items: number[] = [];
  get size() { return this.items.length; }
  push(key: number, item: number) {
    let i = this.items.length;
    while (i) {
      const up = (i - 1) >> 1;
      if (this.keys[up] <= key) break;
      this.keys[i] = this.keys[up]; this.items[i] = this.items[up]; i = up;
    }
    this.keys[i] = key; this.items[i] = item;
  }
  pop() {
    const top = this.items[0], key = this.keys.pop()!, item = this.items.pop()!, n = this.items.length;
    if (n) {
      let i = 0;
      for (let c = 1; c < n; c = 2 * i + 1) {
        if (c + 1 < n && this.keys[c + 1] < this.keys[c]) c++;
        if (this.keys[c] >= key) break;
        this.keys[i] = this.keys[c]; this.items[i] = this.items[c]; i = c;
      }
      this.keys[i] = key; this.items[i] = item;
    }
    return top;
  }
}

/** Positions along one axis. Cells hold parts, and the gutters between them hold the lanes links run in. */
function axis(low: number, high: number, used: Set<number>, size: number, gap: number, before: Map<number, number>,
  after: Map<number, number>, extra: Map<number, number>) {
  const middle = new Map<number, number>(), lanes: number[] = [], gutter = new Map<number, [number, number]>();
  let at = 0;
  for (let i = low; i <= high + 1; i++) {
    const outer = i === low || i === high + 1;
    const a = after.get(i - 1) || 0, b = before.get(i) || 0;
    const room = (outer ? 6 * LANE + CLEAR : gap) + (extra.get(i) || 0);
    const from = at + a, to = from + room;
    gutter.set(i, [from, to]);
    // Outer lanes hug the diagram. Inner lanes spread out from the middle of the gutter.
    if (i === low) for (let n = 0; n < 5; n++) lanes.push(to - 14 - n * LANE);
    else if (i === high + 1) for (let n = 0; n < 5; n++) lanes.push(from + 14 + n * LANE);
    else for (let n = 0, c = (from + to) / 2; n * LANE <= room / 2 - CLEAR - 2 && n < 5; n++) lanes.push(...n ? [c - n * LANE, c + n * LANE] : [c]);
    at = to + b;
    if (i > high) break;
    const wide = used.has(i) ? size : size * .4;
    middle.set(i, at + wide / 2);
    at += wide;
  }
  return { middle, lanes, gutter };
}

export function arrange(block: DiagramBlock, look: Look = LOOK): Layout {
  const say = (text: string) => look.sentence ? sentence(text) : text;
  const { nodes, edges } = block;
  if (!nodes.length) return { w: 0, h: 0, nodes: new Map(), links: [], groups: [], frame: { x: 0, y: 0, w: 1, h: 1 } };
  const byId = new Map(nodes.map(n => [n.id, n]));
  // One size for every part, chosen from the words it has to hold.
  const beside = (n: VisualNode) => (look.icons && n.icon && n.icon !== "none" ? ICON + 8 : 0) + (n.shape === "circle" ? 34 : n.shape === "box" || n.shape === "store" ? 22 : 28);
  const words = new Map(nodes.map(n => [n.id, wrap(say(n.label), look.text, Math.min(100, look.maxWidth - beside(n)), 2)]));
  for (const n of nodes) if (words.get(n.id)!.some(l => l.endsWith("…"))) words.set(n.id, wrap(say(n.label), look.text, look.maxWidth - beside(n), 3));
  const w = Math.round(Math.max(look.minWidth, ...nodes.map(n => widest(words.get(n.id)!, look.text) + beside(n))));
  const h = Math.max(look.height, ...nodes.map(n => words.get(n.id)!.length * (look.text + 2) + (n.shape === "store" ? 26 : 16)));

  const cols = nodes.map(n => n.col), rows = nodes.map(n => n.row);
  const c0 = Math.min(...cols), c1 = Math.max(...cols), r0 = Math.min(...rows), r1 = Math.max(...rows);
  // Room for group outlines. A group around another group sits further out.
  const pads = { left: new Map<number, number>(), right: new Map<number, number>(), top: new Map<number, number>(), bottom: new Map<number, number>() };
  const groups = block.groups.map(g => {
    const inside = g.nodes.map(id => byId.get(id)).filter((n): n is VisualNode => !!n);
    const box = { a: Math.min(...inside.map(n => n.col)), b: Math.max(...inside.map(n => n.col)),
      c: Math.min(...inside.map(n => n.row)), d: Math.max(...inside.map(n => n.row)) };
    const wide = (box.b - box.a + 1) * w + (box.b - box.a) * look.gapX;
    const lines = wrap(say(g.label), TITLE, wide, 2);
    return { g, ...box, lines, size: { w: widest(lines, TITLE), h: lines.length * 15 }, left: 0, right: 0, top: 0, bottom: 0 };
  }).filter(g => Number.isFinite(g.a)).sort((x, y) => (x.b - x.a + 1) * (x.d - x.c + 1) - (y.b - y.a + 1) * (y.d - y.c + 1));
  groups.forEach((g, i) => {
    const within = groups.slice(0, i).filter(o => o.a <= g.b && g.a <= o.b && o.c <= g.d && g.c <= o.d);
    const deep = (side: "left" | "right" | "top" | "bottom", edge: "a" | "b" | "c" | "d") => Math.max(0, ...within.filter(o => o[edge] === g[edge]).map(o => o[side]));
    g.left = deep("left", "a") + 11; g.right = deep("right", "b") + 11;
    g.top = deep("top", "c") + g.size.h + 12; g.bottom = deep("bottom", "d") + 11;
    const most = (map: Map<number, number>, key: number, value: number) => map.set(key, Math.max(map.get(key) || 0, value));
    most(pads.left, g.a, g.left); most(pads.right, g.b, g.right); most(pads.top, g.c, g.top); most(pads.bottom, g.d, g.bottom);
  });

  const labels = new Map(edges.filter(e => e.label).map(e => {
    const lines = wrap(say(e.label), look.linkText, 72, 3);
    return [e.id, { lines, w: widest(lines, look.linkText) + 8, h: lines.length * (look.linkText + 2) + 2 }];
  }));
  const tip = look.arrow + look.arrowGap + 5;
  const extraX = new Map<number, number>(), extraY = new Map<number, number>();
  const grow = (map: Map<number, number>, key: number, by: number) => map.set(key, Math.max(map.get(key) || 0, Math.ceil(by)));
  for (const e of edges) {
    const a = byId.get(e.source), b = byId.get(e.target), l = labels.get(e.id);
    if (!a || !b || !l) continue;
    if (a.row === b.row && Math.abs(a.col - b.col) === 1) grow(extraX, Math.max(a.col, b.col), l.w + 2 * tip - look.gapX);
    if (a.col === b.col && Math.abs(a.row - b.row) === 1) grow(extraY, Math.max(a.row, b.row), l.h + 2 * tip - look.gapY);
  }

  let best: { layout: Layout; missing: number } | undefined;
  // A label with no room widens its gutter, then everything is arranged again.
  for (let round = 0; round < 6; round++) {
    const across = axis(c0, c1, new Set(cols), w, look.gapX, pads.left, pads.right, extraX);
    const down = axis(r0, r1, new Set(rows), h, look.gapY, pads.top, pads.bottom, extraY);
    const place = new Map(nodes.map(n => [n.id, { x: across.middle.get(n.col)!, y: down.middle.get(n.row)!, node: n, lines: words.get(n.id)! }]));
    const boxes = [...place.values()].map(p => ({ x: p.x - w / 2, y: p.y - h / 2, w, h }));
    const frames = groups.map(g => {
      const x = across.middle.get(g.a)! - w / 2 - g.left, y = down.middle.get(g.c)! - h / 2 - g.top;
      return { x, y, w: across.middle.get(g.b)! + w / 2 + g.right - x, h: down.middle.get(g.d)! + h / 2 + g.bottom - y };
    });

    // The lanes, plus five places to attach on the top and bottom of a part and three on its sides.
    const wideStep = Math.min(14, w / 8), tallStep = Math.min(12, h / 5);
    const xs = [...new Set([...across.lanes, ...[...across.middle.values()].flatMap(m => [-2, -1, 0, 1, 2].map(o => m + o * wideStep))])].sort((a, b) => a - b);
    const ys = [...new Set([...down.lanes, ...[...down.middle.values()].flatMap(m => [-1, 0, 1].map(o => m + o * tallStep))])].sort((a, b) => a - b);
    const X = xs.length, Y = ys.length, spot = (x: number, y: number) => y * X + x;
    const solid = new Uint8Array(X * Y), heavy = new Uint8Array(X * Y);
    const cover = (box: Box, gap: number, map: Uint8Array) => {
      for (let y = 0; y < Y; y++) if (ys[y] > box.y - gap && ys[y] < box.y + box.h + gap)
        for (let x = 0; x < X; x++) if (xs[x] > box.x - gap && xs[x] < box.x + box.w + gap) map[spot(x, y)] = 1;
    };
    boxes.forEach(b => cover(b, CLEAR, solid));
    // A title can slide along its group unless it fills most of the width.
    groups.forEach((g, i) => { if (g.size.w > frames[i].w / 2 - 14) cover({ x: frames[i].x, y: frames[i].y, w: g.size.w + 16, h: g.size.h + 6 }, 0, heavy); });

    type Use = VisualEdge[];
    const flat = new Map<number, Use>(), tall = new Map<number, Use>(), ports = new Map<string, Use>();
    const friends = (a: VisualEdge, b: VisualEdge) => !a.both && !b.both && a.dashed === b.dashed && (a.source === b.source || a.target === b.target);
    const crowd = (use: Use | undefined, e: VisualEdge) => !use ? 0 : use.every(o => friends(o, e)) ? 1 : 2;
    const reach = (e: VisualEdge) => { const a = byId.get(e.source)!, b = byId.get(e.target)!; return Math.abs(a.col - b.col) + Math.abs(a.row - b.row) + (a.col !== b.col && a.row !== b.row ? .5 : 0); };
    const order = edges.filter(e => byId.has(e.source) && byId.has(e.target) && e.source !== e.target)
      .map((e, i) => ({ e, i })).sort((a, b) => reach(a.e) - reach(b.e) || a.i - b.i);
    const routes = new Map<string, Point[]>();

    const doors = (id: string) => {
      const p = place.get(id)!, out: { side: number; off: number; x: number; y: number; key: string; edge: Point; cost: number }[] = [];
      for (let side = 0; side < 4; side++) {
        const upright = side % 2 === 0, step = upright ? wideStep : tallStep;
        for (const o of upright ? [0, -1, 1, -2, 2] : [0, -1, 1]) {
          const off = o * step, deep = (upright ? h : w) / 2 - inset(p.node.shape, side, off, w, h);
          const edge = { x: p.x + (upright ? off : DX[side] * deep), y: p.y + (upright ? DY[side] * deep : off) };
          // The first grid line clear of the part, straight out from this door.
          let x = xs.indexOf(upright ? p.x + off : p.x), y = ys.indexOf(upright ? p.y : p.y + off);
          while (x >= 0 && y >= 0 && x < X && y < Y && solid[spot(x, y)]) { x += DX[side]; y += DY[side]; }
          if (x < 0 || y < 0 || x >= X || y >= Y) continue;
          out.push({ side, off, x, y, key: `${id} ${side} ${o}`, edge, cost: Math.abs(o) * 20 + Math.abs(xs[x] - edge.x) + Math.abs(ys[y] - edge.y) });
        }
      }
      return out;
    };

    for (const { e } of order) {
      const cost = new Float64Array(X * Y * 4).fill(Infinity), from = new Int32Array(X * Y * 4).fill(-1), heap = new Heap();
      const starts = new Map<number, ReturnType<typeof doors>[number]>(), ends = new Map<number, ReturnType<typeof doors>[number]>();
      const goal = place.get(e.target)!;
      const left = (x: number, y: number) => .7 * (Math.max(0, Math.abs(xs[x] - goal.x) - w / 2) + Math.max(0, Math.abs(ys[y] - goal.y) - h / 2));
      const taken = (key: string) => [0, 0, 260][crowd(ports.get(key), e)];
      for (const d of doors(e.source)) {
        const s = spot(d.x, d.y) * 4 + d.side, c = d.cost + taken(d.key);
        if (c < cost[s]) { cost[s] = c; starts.set(s, d); heap.push(c + left(d.x, d.y), s); }
      }
      for (const d of doors(e.target)) ends.set(spot(d.x, d.y) * 4 + (d.side + 2) % 4, d);
      let done = -1, total = Infinity;
      const closed = new Uint8Array(X * Y * 4);
      while (heap.size) {
        const s = heap.pop();
        if (closed[s]) continue;
        closed[s] = 1;
        const dir = s % 4, at = s >> 2, x = at % X, y = (at - x) / X;
        if (cost[s] + left(x, y) >= total) break;
        // Arriving may take one last turn onto the door's line.
        for (let turn = 0; turn < 4; turn++) {
          const d = ends.get(at * 4 + turn);
          if (!d || (turn + 2) % 4 === dir) continue;
          const c = cost[s] + d.cost + taken(d.key) + (turn === dir ? 0 : 34);
          if (c < total) { total = c; done = at * 4 + turn; from[done] = turn === dir ? from[done] : s; }
        }
        for (let next = 0; next < 4; next++) {
          if ((next + 2) % 4 === dir) continue;
          const nx = x + DX[next], ny = y + DY[next];
          if (nx < 0 || ny < 0 || nx >= X || ny >= Y) continue;
          const to = spot(nx, ny);
          if (solid[to]) continue;
          const length = Math.abs(xs[nx] - xs[x]) + Math.abs(ys[ny] - ys[y]), across = next % 2 === 1;
          const near = crowd((across ? flat : tall).get(Math.min(at, to)), e);
          const crossing = crowd((across ? tall : flat).get(to), e) === 2 ? 22 : 0;
          const c = cost[s] + length * (near === 1 ? .7 : 1) + (near === 2 ? 120 + length * 4 : 0) + crossing
            + (next === dir ? 0 : 34) + (heavy[to] ? 14 : 0);
          const state = to * 4 + next;
          if (c < cost[state]) { cost[state] = c; from[state] = s; starts.delete(state); heap.push(c + left(nx, ny), state); }
        }
      }
      if (done < 0) {
        const a = place.get(e.source)!, b = place.get(e.target)!;
        routes.set(e.id, [{ x: a.x, y: a.y }, { x: b.x, y: b.y }]);
        continue;
      }
      const end = ends.get(done)!, path = [done];
      while (!starts.has(path[0]) && from[path[0]] >= 0 && path.length < 4000) path.unshift(from[path[0]]);
      const start = starts.get(path[0])!, steps = path.map(s => s >> 2);
      for (let i = 1; i < steps.length; i++) if (steps[i] !== steps[i - 1]) {
        const map = Math.abs(steps[i] - steps[i - 1]) === 1 ? flat : tall, key = Math.min(steps[i], steps[i - 1]);
        map.set(key, [...map.get(key) || [], e]);
      }
      for (const at of steps) for (const map of [flat, tall]) {
        // Remember the point too, so a later link knows it would cross here.
        if (!map.has(at) && steps.some(o => o !== at && Math.abs(o - at) === (map === flat ? 1 : X))) map.set(at, [e]);
      }
      for (const d of [start, end]) ports.set(d.key, [...ports.get(d.key) || [], e]);
      const pull = (d: typeof start, gap: number) => ({ x: d.edge.x + DX[d.side] * gap, y: d.edge.y + DY[d.side] * gap });
      const raw = [pull(start, e.both ? look.arrowGap : 0), ...steps.map(s => ({ x: xs[s % X], y: ys[Math.floor(s / X)] })), pull(end, look.arrowGap)];
      const apart = raw.filter((p, i) => !i || Math.abs(p.x - raw[i - 1].x) + Math.abs(p.y - raw[i - 1].y) > .01);
      routes.set(e.id, apart.filter((p, i) => {
        const a = apart[i - 1], b = apart[i + 1];
        return !a || !b || !(Math.abs(a.x - p.x) < .01 && Math.abs(p.x - b.x) < .01 || Math.abs(a.y - p.y) < .01 && Math.abs(p.y - b.y) < .01);
      }));
    }

    const runs = [...routes].flatMap(([id, points]) => points.slice(1).map((p, i) => ({ id, box: span(points[i], p) })));
    const titles = groups.map((g, i): Words => {
      const f = frames[i], y = f.y + 6, spare = Math.max(0, f.w - 20 - g.size.w);
      const at = (x: number) => ({ x, y, ...g.size });
      const inner = groups.flatMap((o, j) => j < i && o.c === g.c ? [frames[j]] : []);
      for (let s = 0; s <= spare; s += 6) {
        const box = at(f.x + 10 + s);
        if (!runs.some(r => hit(r.box, box, 3)) && !inner.some(o => hit(o, box))) return { lines: g.lines, ...box };
      }
      return { lines: g.lines, ...at(f.x + 10) };
    });
    const held: Box[] = [...boxes, ...titles];
    let missing = 0;
    const links = order.map(({ e }): Link => {
      const points = routes.get(e.id)!, l = labels.get(e.id);
      if (!l) return { edge: e, points };
      const mates = runs.filter(r => r.id !== e.id);
      const parts = points.slice(1).map((b, i) => {
        const a = points[i], level = Math.abs(a.y - b.y) < .5, length = Math.hypot(a.x - b.x, a.y - b.y);
        const lone = !mates.some(r => hit(r.box, span(a, b), 1));
        return { a, b, level, length, first: i === 0 && e.both ? tip : 5, last: i === points.length - 2 ? tip : 5, lone };
      }).sort((p, q) => Number(q.lone) - Number(p.lone) || q.length - p.length);
      let label: Words | undefined, clear = true;
      search: for (const loose of [false, true]) for (const side of [0, 1, -1]) for (const p of parts) {
        const need = p.level ? l.w : l.h, room = p.length - p.first - p.last - need;
        if (room < 0) continue;
        const ux = (p.b.x - p.a.x) / p.length, uy = (p.b.y - p.a.y) / p.length;
        for (const t of [.5, .35, .65, .2, .8, .1, .9, 0, 1]) {
          const d = p.first + need / 2 + room * t;
          const x = p.a.x + ux * d + (p.level ? 0 : side * (l.w / 2 + 3)), y = p.a.y + uy * d - (p.level ? side * (l.h / 2 + 3) : 0);
          const box = { x: x - l.w / 2, y: y - l.h / 2, w: l.w, h: l.h };
          if (held.some(o => hit(o, box, 2)) || !loose && mates.some(r => hit(r.box, box, 1))) continue;
          held.push(box);
          label = { lines: l.lines, ...box };
          clear = !loose;
          break search;
        }
      }
      if (label && clear) return { edge: e, points, label };
      missing += label ? 1 : 10;
      const p = parts.sort((a, b) => b.length - a.length)[0], level = p.level, m = level ? (p.a.x + p.b.x) / 2 : (p.a.y + p.b.y) / 2;
      const gutters = [...(level ? across : down).gutter].sort((a, b) => Math.abs((a[1][0] + a[1][1]) / 2 - m) - Math.abs((b[1][0] + b[1][1]) / 2 - m));
      const extra = level ? extraX : extraY;
      extra.set(gutters[0][0], (extra.get(gutters[0][0]) || 0) + Math.max(14, (level ? l.w : l.h) + 2 * tip - p.length + 4));
      return { edge: e, points, label };
    });

    const all: Box[] = [...boxes, ...frames, ...runs.map(r => ({ x: r.box.x - 6, y: r.box.y - 6, w: r.box.w + 12, h: r.box.h + 12 })), ...links.flatMap(l => l.label ? [l.label] : [])];
    const x = Math.min(...all.map(b => b.x)) - 14, y = Math.min(...all.map(b => b.y)) - 14;
    const layout = { w, h, nodes: place, links, groups: groups.map((g, i) => ({ id: g.g.id, ...frames[i], title: titles[i] })),
      frame: { x, y, w: Math.max(...all.map(b => b.x + b.w)) + 14 - x, h: Math.max(...all.map(b => b.y + b.h)) + 14 - y } };
    if (!best || missing < best.missing) best = { layout, missing };
    if (!missing) break;
  }
  return best!.layout;
}

/** A path with rounded corners, drawn only as far as share, so a link can grow out of the part it starts from. */
export function trace(points: Point[], share: number, radius: number) {
  const kept = points.filter((p, i) => !i || Math.hypot(p.x - points[i - 1].x, p.y - points[i - 1].y) > .3);
  if (kept.length < 2) return "";
  let left = share * kept.slice(1).reduce((sum, p, i) => sum + Math.hypot(p.x - kept[i].x, p.y - kept[i].y), 0);
  const shown = [kept[0]];
  for (let i = 1; i < kept.length; i++) {
    const a = kept[i - 1], b = kept[i], length = Math.hypot(b.x - a.x, b.y - a.y);
    if (length >= left) { shown.push({ x: a.x + (b.x - a.x) * left / length, y: a.y + (b.y - a.y) * left / length }); break; }
    shown.push(b); left -= length;
  }
  const n = (v: number) => Math.round(v * 10) / 10;
  let d = `M${n(shown[0].x)} ${n(shown[0].y)}`;
  for (let i = 1; i < shown.length; i++) {
    const a = shown[i - 1], p = shown[i], b = shown[i + 1];
    if (!b) { d += `L${n(p.x)} ${n(p.y)}`; break; }
    const inward = Math.hypot(p.x - a.x, p.y - a.y), onward = Math.hypot(b.x - p.x, b.y - p.y), r = Math.min(radius, inward / 2, onward / 2);
    d += `L${n(p.x - (p.x - a.x) / inward * r)} ${n(p.y - (p.y - a.y) / inward * r)}Q${n(p.x)} ${n(p.y)} ${n(p.x + (b.x - p.x) / onward * r)} ${n(p.y + (b.y - p.y) / onward * r)}`;
  }
  return d;
}
