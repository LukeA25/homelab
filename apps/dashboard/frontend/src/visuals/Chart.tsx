import { useState } from "react";
import { useMotion, type Goal } from "./motion";
import type { ChartBlock } from "./types";

const VW = 360;
// Six fixed slots, validated for color vision on the Home surface.
const color = (i: number) => `var(--viz-${i + 1})`;

function ticks(low: number, high: number) {
  if (low === high) { low -= 1; high += 1; }
  const raw = (high - low) / 4, power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(n => n * power).find(n => n >= raw)!;
  const first = Math.floor(low / step) * step, out: number[] = [];
  for (let v = first; v < high + step * .999; v += step) out.push(Number(v.toPrecision(12)));
  return out;
}
const brief = (v: number) => Math.abs(v) >= 10000
  ? new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(v)
  : new Intl.NumberFormat("en", { maximumFractionDigits: 3 }).format(v);

export function Chart({ block, live }: { block: ChartBlock; live?: boolean }) {
  const [active, setActive] = useState<number>();
  const { categories, series } = block;
  const unit = (v: number | null) => v === null ? "No data" : brief(v) + (block.unit ? " " + block.unit : "");
  const all = series.flatMap(s => s.values).filter((v): v is number => v !== null);
  const bars = block.form === "bar";
  const sideways = bars && (Math.max(...categories.map(c => c.length)) > 8 || categories.length * series.length > 14);
  const scale = ticks(bars || block.form === "area" ? Math.min(0, ...all) : Math.min(...all),
    bars || block.form === "area" ? Math.max(0, ...all) : Math.max(...all));
  // Each value grows from the baseline, or out of the point before it on a line.
  const ends = [scale[0], scale[scale.length - 1]];
  const goals = new Map<string, Goal>([["scale", { to: ends }]]);
  const base = Math.max(ends[0], Math.min(ends[1], 0)), name = (s: number, i: number) => series[s].name + "\n" + categories[i];
  categories.forEach((_, i) => series.forEach((s, n) => {
    const v = s.values[i];
    if (v !== null) goals.set(name(n, i), { to: [v, 1], from: [bars ? base : s.values[i - 1] ?? v, 0], step: true });
  }));
  const motion = useMotion(goals, !!live);
  const [low, high] = motion("scale");
  const here = (s: number, i: number) => series[s].values[i] === null ? null : motion(name(s, i));
  const longest = Math.min(15, Math.max(...categories.map(c => c.length)));
  const left = sideways ? longest * 7 + 10 : Math.max(...scale.map(t => brief(t).length)) * 7 + 12;
  const thick = Math.min(24, Math.max(9, sideways ? 20 / Math.sqrt(series.length) : (VW - left - 12) / categories.length / series.length * .7 - 2));
  const band = sideways ? series.length * (thick + 2) + 12 : (VW - left - 14) / categories.length;
  const top = 24, plot = sideways ? band * categories.length : 172, height = top + plot + 26;
  const right = VW - (sideways ? 46 : 14);
  const along = (i: number) => sideways ? top + band * (i + .5) : left + band * (i + .5);
  const size = (v: number) => sideways ? left + (v - low) / (high - low) * (right - left) : top + plot - (v - low) / (high - low) * plot;
  const every = Math.ceil(categories.length * (longest * 7 + 6) / (VW - left));
  const zero = size(Math.max(low, Math.min(high, 0)));
  const peak = series.length === 1 ? series[0].values.indexOf(bars ? Math.max(...all) : series[0].values.filter(v => v !== null).at(-1)!) : -1;
  const bar = (v: number, i: number, s: number) => {
    const offset = along(i) - (series.length * (thick + 2) - 2) / 2 + s * (thick + 2), end = size(v), r = Math.min(4, Math.abs(end - zero));
    const dir = Math.sign(end - zero) || 1;
    return sideways
      ? `M${zero} ${offset}H${end - r * dir}q${r * dir} 0 ${r * dir} ${r}V${offset + thick - r}q0 ${r} ${-r * dir} ${r}H${zero}Z`
      : `M${offset} ${zero}V${end - r * dir}q0 ${r * dir} ${r} ${r * dir}H${offset + thick - r}q${r} 0 ${r} ${-r * dir}V${zero}Z`;
  };
  const runs = (values: (number | null)[]) => {
    const out: number[][] = [[]];
    values.forEach((v, i) => v === null ? out.push([]) : out[out.length - 1].push(i));
    return out.filter(r => r.length);
  };
  return <figure className="viz-chart">
    <div className="viz-meta"><span>{block.y_label}{block.unit && !block.y_label.includes(block.unit) && ` (${block.unit})`}</span>
      {block.illustrative && <span className="viz-tag">Illustrative data</span>}</div>
    {series.length > 1 && <ul className="viz-legend">{series.map((s, i) => <li key={s.name}><i style={{ background: color(i) }} />{s.name}</li>)}</ul>}
    <svg viewBox={`0 0 ${VW} ${height}`} role="group" aria-label={`${block.heading || block.y_label} by ${block.x_label}`} onPointerLeave={() => setActive(undefined)}>
      {scale.map(t => <g key={t} className="viz-grid">{sideways
        ? <><path d={`M${size(t)} ${top}V${top + plot}`} /><text x={size(t)} y={height - 9} textAnchor="middle">{brief(t)}</text></>
        : <><path d={`M${left} ${size(t)}H${VW - 8}`} /><text x={left - 6} y={size(t) + 4} textAnchor="end">{brief(t)}</text></>}</g>)}
      {categories.map((c, i) => (sideways || i % every === 0) && <text key={c} className="viz-axis" x={sideways ? left - 7 : along(i)}
        y={sideways ? along(i) + 4 : height - 9} textAnchor={sideways ? "end" : "middle"}>{c.length > 15 ? c.slice(0, 14) + "…" : c}</text>)}
      {active !== undefined && !bars && <path className="viz-cross" d={`M${along(active)} ${top}V${top + plot}`} />}
      {series.map((s, n) => bars
        ? <g key={s.name} fill={color(n)}>{s.values.map((v, i) => v !== null && <path key={i} d={bar(here(n, i)![0], i, n)} opacity={active === undefined || active === i ? 1 : .45} />)}</g>
        : <g key={s.name}>{runs(s.values).map((run, k) => {
            // A point that is still arriving slides out from the one before it.
            const seen = run.filter((i, j) => !j || here(n, i)![1] > 0), end = seen.at(-1)!;
            const spot = (i: number) => seen.length > 1 && i === end ? along(i) - band * (1 - here(n, i)![1]) : along(i);
            const line = seen.map((i, j) => `${j ? "L" : "M"}${spot(i)} ${size(here(n, i)![0])}`).join("");
            return <g key={k}>{block.form === "area" && <path d={`${line}L${spot(end)} ${zero}L${along(run[0])} ${zero}Z`} fill={color(n)} opacity=".12" />}
              <path d={line} fill="none" stroke={color(n)} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" /></g>;
          })}
          {s.values.map((v, i) => v !== null && (i === active || categories.length <= 12) &&
            <circle key={i} cx={along(i)} cy={size(here(n, i)![0])} opacity={here(n, i)![1]} r={i === active ? 5 : 4} fill={color(n)} stroke="var(--viz-surface)" strokeWidth="2" />)}</g>)}
      {peak >= 0 && series[0].values[peak] !== null && here(0, peak)![1] === 1 && <text className="viz-value" x={sideways ? size(series[0].values[peak]!) + 5 : Math.min(along(peak), VW - 18)}
        y={sideways ? along(peak) + 4 : size(series[0].values[peak]!) - 9}
        textAnchor={sideways ? "start" : "middle"}>{brief(series[0].values[peak]!)}</text>}
      {categories.map((c, i) => <rect key={c} className="viz-hit" x={sideways ? 0 : along(i) - band / 2} y={sideways ? along(i) - band / 2 : top}
        width={sideways ? VW : band} height={sideways ? band : plot + 20} tabIndex={0} role="img"
        aria-label={`${c}, ${series.map(s => s.name + " " + unit(s.values[i])).join(", ")}`}
        onPointerEnter={() => setActive(i)} onPointerDown={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(undefined)} />)}
    </svg>
    <div className="viz-readout" aria-hidden>{active === undefined ? block.x_label
      : <><strong>{categories[active]}</strong>{series.map((s, i) => <span key={s.name}><i style={{ background: color(i) }} />{series.length > 1 && s.name + " "}{unit(s.values[active])}</span>)}</>}</div>
    {block.note && <figcaption>{block.note}</figcaption>}
    <details><summary>Data table</summary><div className="viz-scroll" tabIndex={0}><table><thead><tr><th scope="col">{block.x_label}</th>
      {series.map(s => <th scope="col" key={s.name}>{s.name}</th>)}</tr></thead><tbody>{categories.map((c, i) => <tr key={c}><th scope="row">{c}</th>
        {series.map(s => <td key={s.name}>{unit(s.values[i])}</td>)}</tr>)}</tbody></table></div></details>
  </figure>;
}
