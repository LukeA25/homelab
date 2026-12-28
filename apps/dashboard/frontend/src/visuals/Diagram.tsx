import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Bell, BookOpen, Brain, Calendar, ChartLine, Clock, Cloud, Code, Database, Dumbbell, File, Globe, House,
  Lock, Mic, Music, Server, Smartphone, User, Wallet, Zap, type LucideIcon } from "lucide-react";
import type { DiagramBlock, VisualEdge, VisualNode } from "./types";

const W = 112, H = 54, X = 142, Y = 108, PAD = 18;
const icons: Partial<Record<string, LucideIcon>> = { phone: Smartphone, server: Server, database: Database, cloud: Cloud,
  brain: Brain, mic: Mic, bell: Bell, calendar: Calendar, lock: Lock, user: User, code: Code, home: House,
  book: BookOpen, dumbbell: Dumbbell, music: Music, wallet: Wallet, chart: ChartLine, clock: Clock, globe: Globe,
  file: File, bolt: Zap };
type Point = { x: number; y: number };
type Box = { x: number; y: number; w: number; h: number };

const overlap = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
const at = (a: Point, c: Point, b: Point, t: number): Point => ({
  x: (1 - t) ** 2 * a.x + 2 * (1 - t) * t * c.x + t * t * b.x,
  y: (1 - t) ** 2 * a.y + 2 * (1 - t) * t * c.y + t * t * b.y });

function wrap(text: string, width: number) {
  const lines: string[] = [""];
  for (const word of text.split(/\s+/)) {
    const line = lines[lines.length - 1];
    if (line && line.length + word.length + 1 > width) lines.push(word);
    else lines[lines.length - 1] = line ? line + " " + word : word;
  }
  return lines.slice(0, 2).map((l, i) => i === 1 && lines.length > 2 || l.length > width + 3 ? l.slice(0, width) + "…" : l);
}

/** Curve a link away from any node it would cross, then trim it to the node borders. */
function route(a: Point, b: Point, others: Point[], bend: number) {
  const dx = b.x - a.x, dy = b.y - a.y, length = Math.hypot(dx, dy) || 1;
  const normal = { x: -dy / length, y: dx / length };
  const blocked = (c: Point) => {
    let hits = 0;
    for (let t = .04; t < 1; t += .04) {
      const p = at(a, c, b, t);
      if (others.some(o => Math.abs(p.x - o.x) < W / 2 + 5 && Math.abs(p.y - o.y) < H / 2 + 5)) hits++;
    }
    return hits;
  };
  const curve = (offset: number) => ({ x: (a.x + b.x) / 2 + normal.x * offset, y: (a.y + b.y) / 2 + normal.y * offset });
  let best = curve(bend), score = blocked(best) * 1000 + Math.abs(bend);
  for (const size of [60, 100, 142, 190, 250, 320]) for (const side of [1, -1]) {
    const c = curve(size * side), s = blocked(c) * 1000 + size;
    if (s < score) { best = c; score = s; }
  }
  const outside = (p: Point, n: Point, gap: number) =>
    Math.abs(p.x - n.x) > W / 2 + gap || Math.abs(p.y - n.y) > H / 2 + gap;
  let first = 0, last = 1;
  while (first < .5 && !outside(at(a, best, b, first), a, 1)) first += .01;
  while (last > .5 && !outside(at(a, best, b, last), b, 6)) last -= .01;
  // Re-express the visible part of the curve as its own quadratic.
  const start = at(a, best, b, first), end = at(a, best, b, last), mid = at(a, best, b, (first + last) / 2);
  return { start, end, mid, control: { x: 2 * mid.x - (start.x + end.x) / 2, y: 2 * mid.y - (start.y + end.y) / 2 } };
}

function outline(node: VisualNode, x: number, y: number) {
  const box = { x: x - W / 2, y: y - H / 2, width: W, height: H };
  if (node.shape === "circle") return <ellipse cx={x} cy={y} rx={W / 2} ry={H / 2} />;
  if (node.shape === "store") return <><path d={`M${box.x} ${box.y + 7}v${H - 14}c0 9 ${W} 9 ${W} 0v-${H - 14}`} />
    <ellipse cx={x} cy={box.y + 7} rx={W / 2} ry={7} /></>;
  if (node.shape === "cloud") return <rect {...box} rx={H / 2} strokeDasharray="5 3" />;
  return <rect {...box} rx={node.shape === "round" ? 18 : 6} />;
}

export function Diagram({ block }: { block: DiagramBlock }) {
  const [chosen, choose] = useState<string>();
  const view = useMemo(() => {
    const minCol = Math.min(...block.nodes.map(n => n.col)), minRow = Math.min(...block.nodes.map(n => n.row));
    const place = new Map(block.nodes.map(n => [n.id, {
      x: PAD + W / 2 + (n.col - minCol) * X, y: PAD + 8 + H / 2 + (n.row - minRow) * Y }]));
    const boxes = [...place.values()].map(p => ({ x: p.x - W / 2, y: p.y - H / 2, w: W, h: H }));
    const taken: Box[] = [];
    const pairs = new Map<string, number>();
    const links = block.edges.map(edge => {
      const a = place.get(edge.source)!, b = place.get(edge.target)!;
      const pair = [edge.source, edge.target].sort().join(), seen = pairs.get(pair) || 0;
      pairs.set(pair, seen + 1);
      const others = [...place.entries()].filter(([k]) => k !== edge.source && k !== edge.target).map(([, p]) => p);
      return { edge, ...route(a, b, others, seen ? 34 * seen : 0) };
    });
    // Show a link label only where it is readable. Every label is in the text version.
    const labels = links.map(link => {
      if (!link.edge.label) return undefined;
      const lines = wrap(link.edge.label, 15), w = Math.max(...lines.map(l => l.length)) * 6.3 + 8, h = lines.length * 14 + 2;
      for (const t of [.5, .38, .62, .28, .72]) for (const dx of [0, w / 2 + 5, -w / 2 - 5]) {
        const p = at(link.start, link.control, link.end, t);
        const box = { x: p.x + dx - w / 2, y: p.y - h / 2, w, h };
        if (box.x < 2 || [...boxes, ...taken].some(o => overlap(box, o))) continue;
        taken.push(box);
        return { lines, x: p.x + dx, y: p.y, h };
      }
      return undefined;
    });
    const points = [...place.values()], ends = links.flatMap(l => [l.control, l.mid]);
    return { place, links, labels, width: Math.max(...points.map(p => p.x)) + W / 2 + PAD,
      left: Math.min(0, ...ends.map(p => p.x - 10)), right: Math.max(0, ...ends.map(p => p.x + 10)),
      height: Math.max(...points.map(p => p.y)) + H / 2 + PAD };
  }, [block]);
  // Start with the diagram's middle in view when it is wider than the screen.
  const frame = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const box = frame.current;
    if (box) box.scrollLeft = (box.scrollWidth - box.clientWidth) / 2;
  }, [block.id]);
  const width = Math.max(view.width, view.right) - view.left;
  const node = block.nodes.find(n => n.id === chosen);
  const name = (id: string) => block.nodes.find(n => n.id === id)?.label || id;
  const touches = (e: VisualEdge) => !chosen || e.source === chosen || e.target === chosen;
  const near = new Set(block.edges.filter(touches).flatMap(e => [e.source, e.target]));
  const say = (e: VisualEdge) => `${name(e.source)} ${e.both ? "and" : "to"} ${name(e.target)}${e.label ? " · " + e.label : ""}`;
  return <>
    <div ref={frame} className="viz-scroll" tabIndex={0} role="group" aria-label={(block.heading || "Diagram") + ", select a part for details"}>
      <svg viewBox={`${view.left} 0 ${width} ${view.height}`} style={{ minWidth: Math.min(width * .74, 900), maxWidth: width * 1.25 }}>
        <defs><marker id={"arrow-" + block.id} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0 .8 7.4 4 0 7.2Z" className="viz-arrow" /></marker></defs>
        {block.groups.map(group => {
          const points = group.nodes.map(id => view.place.get(id)!);
          const x = Math.min(...points.map(p => p.x)) - W / 2 - 9, y = Math.min(...points.map(p => p.y)) - H / 2 - 20;
          return <g key={group.id} className="viz-group"><rect x={x} y={y} rx={10}
            width={Math.max(...points.map(p => p.x)) + W / 2 + 9 - x} height={Math.max(...points.map(p => p.y)) + H / 2 + 9 - y} />
            <text x={x + 9} y={y + 14}>{group.label}</text></g>;
        })}
        {view.links.map(({ edge, start, control, end }) => <path key={edge.id} className="viz-link" data-dim={!touches(edge) || undefined}
          d={`M${start.x} ${start.y}Q${control.x} ${control.y} ${end.x} ${end.y}`} strokeDasharray={edge.dashed ? "5 4" : undefined}
          markerEnd={`url(#arrow-${block.id})`} markerStart={edge.both ? `url(#arrow-${block.id})` : undefined} />)}
        {view.links.map(({ edge }, i) => view.labels[i] && <text key={edge.id} className="viz-link-label" data-dim={!touches(edge) || undefined}
          x={view.labels[i]!.x} y={view.labels[i]!.y - view.labels[i]!.h / 2 + 12}>
          {view.labels[i]!.lines.map((l, n) => <tspan key={n} x={view.labels[i]!.x} dy={n ? 14 : 0}>{l}</tspan>)}</text>)}
        {block.nodes.map(item => {
          const p = view.place.get(item.id)!, Icon = icons[item.icon], lines = wrap(item.label, Icon ? 11 : 14);
          const shift = Icon ? 11 : 0, down = item.shape === "store" ? 5 : 0;
          return <g key={item.id} className="viz-node" data-tone={item.tone} data-dim={!!chosen && !near.has(item.id) || undefined}
            tabIndex={0} role="button" aria-pressed={chosen === item.id} aria-label={item.label + (item.detail ? ". " + item.detail : "")}
            onClick={() => choose(chosen === item.id ? undefined : item.id)}
            onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(chosen === item.id ? undefined : item.id); } }}>
            {outline(item, p.x, p.y)}
            {Icon && <Icon x={p.x - W / 2 + 8} y={p.y - 8 + down} width={16} height={16} aria-hidden />}
            <text x={p.x + shift} y={p.y + 5 + down - (lines.length - 1) * 8}>{lines.map((l, n) =>
              <tspan key={n} x={p.x + shift} dy={n ? 16 : 0}>{l}</tspan>)}</text>
          </g>;
        })}
      </svg>
    </div>
    <div className="viz-detail" role="status">{node && <><strong>{node.label}</strong>{node.detail && <p>{node.detail}</p>}
      <ul>{block.edges.filter(touches).map(e => <li key={e.id}>{say(e)}</li>)}</ul></>}</div>
    <details><summary>Text version</summary><ul>{block.nodes.map(n => <li key={n.id}>{n.label}{n.detail && " · " + n.detail}</li>)}</ul>
      <ul>{block.edges.map(e => <li key={e.id}>{say(e)}</li>)}</ul></details>
  </>;
}
