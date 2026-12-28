import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { Bell, BookOpen, Brain, Calendar, ChartLine, Clock, Cloud, Code, Database, Dumbbell, File, Globe, House,
  Lock, Mic, Music, Server, Smartphone, User, Wallet, Zap, type LucideIcon } from "lucide-react";
import { arrange, ICON, sentence, trace, type Group, type Point, type Words } from "./layout";
import { LOOK, type Look } from "./look";
import { useMotion, type Goal } from "./motion";
import { useCamera } from "./useCamera";
import type { DiagramBlock, VisualEdge, VisualNode } from "./types";

const icons: Partial<Record<string, LucideIcon>> = { phone: Smartphone, server: Server, database: Database, cloud: Cloud,
  brain: Brain, mic: Mic, bell: Bell, calendar: Calendar, lock: Lock, user: User, code: Code, home: House,
  book: BookOpen, dumbbell: Dumbbell, music: Music, wallet: Wallet, chart: ChartLine, clock: Clock, globe: Globe,
  file: File, bolt: Zap };
// Every link animates as the same number of points, so it can bend into a new route.
const POINTS = 12;

function outline(shape: string, w: number, h: number, corner: number) {
  const box = { x: -w / 2, y: -h / 2, width: w, height: h };
  if (shape === "circle") return <ellipse rx={w / 2} ry={h / 2} />;
  if (shape === "store") return <><path d={`M${box.x} ${box.y + 7}v${h - 14}c0 9 ${w} 9 ${w} 0v-${h - 14}`} />
    <ellipse cy={box.y + 7} rx={w / 2} ry={7} /></>;
  if (shape === "cloud") return <rect {...box} rx={h / 2} strokeDasharray="5 3" />;
  return <rect {...box} rx={shape === "round" ? Math.max(18, corner) : corner} />;
}

type Item = { goal: Goal; node?: VisualNode; lines?: string[]; edge?: VisualEdge; label?: Words; group?: Group };

export function Diagram({ block, live, look = LOOK }: { block: DiagramBlock; live?: boolean; look?: Look }) {
  const [picked, choose] = useState<string>();
  const chosen = block.nodes.some(n => n.id === picked) ? picked : undefined;
  const say = (text: string) => look.sentence ? sentence(text) : text;
  const plan = useMemo(() => arrange(block, look), [block, look]);
  const { w, h } = plan;
  const items = useMemo(() => {
    const items = new Map<string, Item>();
    const appear = (to: number[], rest: Partial<Goal> = { step: true }): Goal => ({ to: [...to, 1], from: [...to, 0], ...rest });
    // Order is the order of appearance. Each link follows the later of its two parts.
    const drawn = new Set<string>(), left = new Set(plan.links);
    for (const node of block.nodes) {
      const p = plan.nodes.get(node.id)!;
      items.set("node " + node.id, { node, lines: p.lines, goal: appear([p.x, p.y]) });
      drawn.add(node.id);
      for (const link of left) if (drawn.has(link.edge.source) && drawn.has(link.edge.target)) {
        left.delete(link);
        const { edge, points, label } = link;
        const path = Array.from({ length: POINTS }, (_, i) => points[points.length > POINTS && i === POINTS - 1 ? points.length - 1 : Math.min(i, points.length - 1)]);
        items.set("link " + edge.id, { edge, goal: appear(path.flatMap(p => [p.x, p.y])) });
        if (label) items.set("label " + edge.id, { edge, label, goal: appear([label.x + label.w / 2, label.y], { with: "link " + edge.id }) });
      }
    }
    for (const group of plan.groups) items.set("group " + group.id, { group, goal: appear([group.x, group.y, group.w, group.h, group.title.x, group.title.y]) });
    return items;
  }, [block, plan]);

  // The newest part, so the view can follow while a visual is being drawn or changed.
  const before = useRef<Set<string>>(), follow = useRef<string>();
  const states = block.nodes.map(n => JSON.stringify(n));
  const latest = before.current && block.nodes.filter((_, i) => !before.current!.has(states[i])).at(-1)?.id;
  if (live && latest) follow.current = latest;
  const stage = useRef<HTMLDivElement>(null);
  const view = useCamera(stage, plan.frame, follow.current ? plan.nodes.get(follow.current) : undefined);
  useEffect(() => {
    if (live && latest && !view.moved) stage.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    before.current = new Set(states);
  }, [block]);

  // Parts that were removed stay until they have faded out.
  const kept = useRef(new Map<string, Item>());
  const goals = new Map<string, Goal>();
  if (view.ready) goals.set("camera", { to: [view.camera.x, view.camera.y, view.camera.k, view.height], now: view.camera.now });
  for (const [key, item] of items) {
    kept.current.set(key, item);
    goals.set(key, item.goal);
    // A new or changed part glows briefly. Its content is in the key, so a change starts a new glow.
    if (item.node) goals.set("glow " + JSON.stringify(item.node), { to: [0], from: [1], slow: true, with: key });
  }
  for (const [key, item] of kept.current) if (!items.has(key)) {
    const goal = { ...item.goal, to: [...item.goal.to.slice(0, -1), 0] };
    kept.current.set(key, { ...item, goal });
    goals.set(key, goal);
  }
  const motion = useMotion(goals, !!live);
  for (const key of [...kept.current.keys()]) if (!items.has(key) && motion(key).at(-1) === 0) kept.current.delete(key);
  const shown = [...kept.current.entries()].map(([key, item]) => ({ key, item, at: motion(key), here: items.has(key) }))
    .filter(i => i.at[i.at.length - 1] > .01);
  const [x, y, k, tall] = view.ready ? motion("camera") : [plan.frame.x, plan.frame.y, 1, view.height];
  const width = stage.current?.clientWidth || plan.frame.w;

  const node = block.nodes.find(n => n.id === chosen);
  const name = (id: string) => say(block.nodes.find(n => n.id === id)?.label || id);
  const touches = (e: VisualEdge) => !chosen || e.source === chosen || e.target === chosen;
  const near = new Set(block.edges.filter(touches).flatMap(e => [e.source, e.target]));
  const tell = (e: VisualEdge) => `${name(e.source)} ${e.both ? "and" : "to"} ${name(e.target)}${e.label ? " · " + say(e.label) : ""}`;
  const arrow = `url(#arrow-${block.id})`;
  const keys: Record<string, () => void> = { ArrowLeft: () => view.pan(-60, 0), ArrowRight: () => view.pan(60, 0), ArrowUp: () => view.pan(0, -60),
    ArrowDown: () => view.pan(0, 60), "+": () => view.step(1.35), "=": () => view.step(1.35), "-": () => view.step(1 / 1.35), "0": view.all };
  const style = { height: tall, "--viz-border": look.border, "--viz-fill": look.fill + "%", "--viz-line-width": look.line,
    "--viz-text": look.text + "px", "--viz-link-text": look.linkText + "px" } as CSSProperties;
  const lines = (words: string[], at: number, gap: number) => words.map((l, n) => <tspan key={n} x={at} dy={n ? gap : 0}>{l}</tspan>);
  return <>
    <div ref={stage} className="viz-stage" data-free={!view.inside || undefined} style={style} tabIndex={0} role="group"
      aria-label={(block.heading || "Diagram") + ", select a part for details, arrow keys move and plus or minus zoom"}
      onKeyDown={e => { if (e.target === e.currentTarget && keys[e.key] && !e.metaKey && !e.ctrlKey) { e.preventDefault(); keys[e.key](); } }}>
      <svg viewBox={`${x} ${y} ${width / k} ${tall / k}`}>
        <defs><marker id={"arrow-" + block.id} viewBox="0 0 8 8" refX="7.6" refY="4" markerUnits="userSpaceOnUse" markerWidth={look.arrow} markerHeight={look.arrow}
          orient="auto-start-reverse"><path d="M0 .6 7.6 4 0 7.4Z" className="viz-arrow" /></marker></defs>
        {shown.map(({ key, item: { group }, at: [gx, gy, gw, gh, , , o] }) => group && <g key={key} className="viz-group" opacity={o}>
          <rect x={gx} y={gy} rx={look.corner + 4} width={gw} height={gh} /></g>)}
        {shown.map(({ key, item: { edge, label }, at: now }) => edge && !label && <path key={key} className="viz-link" data-dim={!touches(edge) || undefined}
          d={trace(Array.from({ length: POINTS }, (_, i): Point => ({ x: now[i * 2], y: now[i * 2 + 1] })), now[POINTS * 2], look.bend)}
          strokeDasharray={edge.dashed ? "5 4" : undefined} markerEnd={arrow} markerStart={edge.both ? arrow : undefined} />)}
        {shown.map(({ key, item: { group }, at: [, , , , tx, ty, o] }) => group && <text key={key} className="viz-group-title" x={tx} y={ty + 11} opacity={o}>
          {lines(group.title.lines, tx, 15)}</text>)}
        {shown.map(({ key, item: { edge, label }, at: [lx, ly, o] }) => edge && label && <g key={key} className="viz-link-label"
          data-dim={!touches(edge) || undefined} style={o < 1 ? { opacity: o * o } : undefined}>
          <rect x={lx - label.w / 2} y={ly} width={label.w} height={label.h} rx={4} />
          <text x={lx} y={ly + look.linkText}>{lines(label.lines, lx, look.linkText + 2)}</text></g>)}
        {shown.map(({ key, item: { node: item, lines: words = [] }, at: [nx, ny, o], here }) => {
          if (!item) return null;
          const Icon = look.icons ? icons[item.icon] : undefined, down = item.shape === "store" ? 4 : 0;
          const side = item.shape === "circle" ? 17 : item.shape === "box" || item.shape === "store" ? 11 : 14;
          const shift = Icon ? (ICON + 8) / 2 : 0, glow = here ? motion("glow " + JSON.stringify(item))[0] : 0;
          // The small overshoot makes a new part pop.
          const size = .55 + .45 * o + Math.sin(Math.PI * o) * .09;
          const pick = () => choose(chosen === item.id ? undefined : item.id);
          return <g key={key} className="viz-node" data-tone={item.tone} data-dim={!!chosen && !near.has(item.id) || undefined}
            transform={`translate(${nx} ${ny}) scale(${size})`} style={o < 1 ? { opacity: o } : undefined} tabIndex={here ? 0 : -1} role="button"
            aria-pressed={chosen === item.id} aria-label={say(item.label) + (item.detail ? ". " + item.detail : "")} onClick={pick}
            onFocus={e => { if (e.currentTarget.matches(":focus-visible") && !view.inside) view.show({ x: nx, y: ny }); }}
            onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } }}>
            {glow > .01 && <g className="viz-glow" opacity={glow} aria-hidden><rect x={-w / 2 - 5} y={-h / 2 - 5} width={w + 10} height={h + 10} rx={look.corner + 6} /></g>}
            {outline(item.shape, w, h, look.corner)}
            {Icon && <Icon x={-w / 2 + side} y={-ICON / 2 + down} width={ICON} height={ICON} aria-hidden />}
            <text x={shift} y={look.text * .35 + down - (words.length - 1) * (look.text + 2) / 2}>{lines(words, shift, look.text + 2)}</text>
          </g>;
        })}
      </svg>
    </div>
    <div className="viz-tools">
      <button type="button" aria-label="Zoom out" onClick={() => view.step(1 / 1.35)}>−</button>
      <button type="button" aria-label="Zoom in" onClick={() => view.step(1.35)}>+</button>
      <button type="button" aria-label="Show the whole diagram" onClick={view.all}>Fit</button>
    </div>
    <div className="viz-detail" role="status">{node && <><strong>{say(node.label)}</strong>{node.detail && <p>{node.detail}</p>}
      <ul>{block.edges.filter(touches).map(e => <li key={e.id}>{tell(e)}</li>)}</ul></>}</div>
    <details><summary>Text version</summary><ul>{block.nodes.map(n => <li key={n.id}>{say(n.label)}{n.detail && " · " + n.detail}</li>)}</ul>
      <ul>{block.edges.map(e => <li key={e.id}>{tell(e)}</li>)}</ul></details>
  </>;
}
