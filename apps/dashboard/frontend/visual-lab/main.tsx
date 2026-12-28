import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { createRoot } from "react-dom/client";
import { arrange } from "../src/visuals/layout";
import { LOOK, type Look } from "../src/visuals/look";
import type { Block, DiagramBlock } from "../src/visuals/types";
import { Visual } from "../src/visuals/Visual";

type Sample = { name: string; block: DiagramBlock };
const samples = (window as unknown as { SAMPLES: Sample[] }).SAMPLES;
const COLORS = { surface: "#13281f", ink: "#e7f4ec", link: "#86a797", mint: "#9ce9ac", amber: "#ffc071", blue: "#7fb8f5", violet: "#b9acf7", coral: "#f59a8b" };
type Saved = { look: Look; colors: typeof COLORS; notes: string };
const start: Saved = { look: LOOK, colors: COLORS, notes: "" };
const RANGES: [string, [keyof Look, string, number, number, number][]][] = [
  ["Boxes", [["text", "Text size", 11, 20, 1], ["minWidth", "Smallest width", 80, 180, 4], ["maxWidth", "Largest width", 120, 260, 4], ["height", "Height", 36, 90, 2],
    ["corner", "Corner roundness", 0, 26, 1], ["border", "Outline", 0, 4, .2], ["fill", "Fill strength", 0, 50, 1]]],
  ["Spacing", [["gapX", "Space across", 30, 120, 2], ["gapY", "Space down", 30, 120, 2]]],
  ["Arrows", [["line", "Line thickness", .6, 4, .2], ["bend", "Corner curve", 0, 30, 1], ["arrow", "Arrowhead size", 5, 18, 1], ["arrowGap", "Gap before a box", 0, 12, 1], ["linkText", "Label size", 9, 16, 1]]],
];
const load = (): Saved => { try { const s = JSON.parse(localStorage.lab || "{}"); return { look: { ...LOOK, ...s.look }, colors: { ...COLORS, ...s.colors }, notes: s.notes || "" }; } catch { return start; } };

function Lab() {
  const [saved, set] = useState(load), [pick, choose] = useState(0), [phone, setPhone] = useState(true);
  const [count, setCount] = useState(99), [run, setRun] = useState(0), [said, say] = useState("");
  useEffect(() => { localStorage.lab = JSON.stringify(saved); }, [saved]);
  const full = samples[pick].block, total = full.nodes.length;
  // Replay adds one part at a time, the way a drawing arrives.
  useEffect(() => { if (count >= total) return; const t = setTimeout(() => setCount(count + 1), 260); return () => clearTimeout(t); }, [count, total]);
  const block = useMemo((): Block => {
    const nodes = full.nodes.slice(0, count), here = new Set(nodes.map(n => n.id));
    return { ...full, nodes, edges: full.edges.filter(e => here.has(e.source) && here.has(e.target)), groups: full.groups.filter(g => g.nodes.every(id => here.has(id))) };
  }, [full, count]);
  const missing = useMemo(() => arrange(full, saved.look).links.filter(l => l.edge.label && !l.label).length, [full, saved.look]);
  const look = (key: keyof Look, value: number | boolean) => set({ ...saved, look: { ...saved.look, [key]: value } });
  const send = async () => {
    say("Saving…");
    try {
      const r = await fetch("/save", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(saved) });
      say(r.ok ? "Saved. Tell Claude you saved it." : "It did not save. Try again.");
    } catch { say("It did not save. Check your connection."); }
  };
  const colors = Object.fromEntries(Object.entries(saved.colors).map(([k, v]) => [`--viz-${k}`, v])) as CSSProperties;
  return <main>
    <section className="stage">
      <div className="bar">
        <select aria-label="Diagram" value={pick} onChange={e => { choose(Number(e.target.value)); setCount(99); setRun(run + 1); }}>{samples.map((s, i) => <option key={i} value={i}>{s.name}</option>)}</select>
        <button onClick={() => { setRun(run + 1); setCount(1); }}>Replay</button>
        <button className="wide" onClick={() => setPhone(!phone)}>{phone ? "Wide view" : "Phone view"}</button>
      </div>
      <div className="show" style={{ ...colors, maxWidth: phone ? 370 : undefined }}><Visual key={`${pick} ${run}`} blocks={[block]} artifact="lab" revision={1} live={count < 99} look={saved.look} /></div>
      {!!missing && <p>{missing} label{missing > 1 ? "s have" : " has"} no room at these sizes.</p>}
    </section>
    <section className="controls">
      {RANGES.map(([title, items]) => <fieldset key={title}><legend>{title}</legend>{items.map(([key, name, min, max, step]) => <label key={key}><span>{name}</span>
        <input type="range" min={min} max={max} step={step} value={saved.look[key] as number} onChange={e => look(key, Number(e.target.value))} /><output>{saved.look[key]}</output></label>)}</fieldset>)}
      <fieldset><legend>Colors</legend><div className="colors">{Object.entries(saved.colors).map(([key, value]) => <label key={key}>
        <input type="color" value={value} onChange={e => set({ ...saved, colors: { ...saved.colors, [key]: e.target.value } })} /><span>{key === "ink" ? "text" : key === "surface" ? "background" : key === "link" ? "arrows" : key}</span></label>)}</div></fieldset>
      <fieldset><legend>Options</legend>
        <label className="tick"><input type="checkbox" checked={saved.look.icons} onChange={e => look("icons", e.target.checked)} /><span>Icons</span></label>
        <label className="tick"><input type="checkbox" checked={saved.look.sentence} onChange={e => look("sentence", e.target.checked)} /><span>Capitalize first word</span></label></fieldset>
      <fieldset><legend>Notes</legend><textarea rows={4} maxLength={4000} placeholder="Anything the sliders can't change" value={saved.notes} onChange={e => set({ ...saved, notes: e.target.value })} /></fieldset>
      <div className="bar"><button className="main" onClick={send}>Save for Claude</button><button onClick={() => { set({ ...start, notes: saved.notes }); say("Back to the current NOVA look."); }}>Reset</button></div>
      <p role="status">{said}</p>
    </section>
  </main>;
}
createRoot(document.getElementById("app")!).render(<Lab />);
