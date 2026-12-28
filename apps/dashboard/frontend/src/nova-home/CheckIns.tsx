import { useEffect, useState } from "react";

type Overview = { zone: string; settings: Record<string, string | number>;
  upcoming: { kind: string; id: string; at: string; state: string }[];
  recent: { kind: string; mode: string; action: string; reason: string; rationale: string; title: string; body: string;
    at: string; facts: string[] }[] };
type Trial = { action: string; reason: string; rationale: string; title: string; body: string; facts: string[] };

async function api(path = "", body?: object) {
  // A practice check-in waits for the planning model.
  const response = await fetch("/api/v2/checkins" + path, { cache: "no-store", redirect: "error",
    signal: AbortSignal.timeout(path ? 60000 : 12000), method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  if (!response.ok) throw Error("Check-ins are unavailable. Try again.");
  return response.json();
}

const kinds = ["morning", "evening", "weekly", "adaptive"];
const names: Record<string, string> = { morning: "Morning", evening: "Evening", weekly: "Weekly", adaptive: "When plans change" };
const outcomes: Record<string, string> = { quiet: "Would stay quiet", invite: "Would check in", later: "Would look again later" };
const days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);

export function CheckIns() {
  const [data, setData] = useState<Overview>();
  const [trial, setTrial] = useState<Trial & { kind: string }>();
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const run = async (name: string, work: () => Promise<void>) => {
    setBusy(name); setError("");
    try { await work(); } catch (e) { setError((e as Error).message); } finally { setBusy(""); }
  };
  useEffect(() => { void run("load", async () => setData(await api())); }, []);
  const set = (key: string, value: string) => run(key, async () => setData(await api("", { key, value })));
  if (!data) return <p role={error ? "alert" : "status"}>{error || "Loading…"}</p>;
  const time = (iso: string) => new Date(iso).toLocaleString(undefined, { timeZone: data.zone, weekday: "short", hour: "numeric", minute: "2-digit" });
  return <div className="checkins">
    <p>Preview records what NOVA would do without notifying you. On sends check-ins.</p>
    {error && <p role="alert">{error}</p>}
    {kinds.map(kind => {
      const key = kind + "_checkin";
      return <fieldset key={kind} disabled={!!busy}><legend>{names[kind]}</legend>
        <select aria-label={names[kind] + " mode"} value={data.settings[key]} onChange={e => set(key, e.target.value)}>
          <option value="off">Off</option><option value="preview">Preview</option><option value="on">On</option></select>
        {kind === "weekly" && <select aria-label="Weekly day" value={data.settings.weekly_checkin_day} onChange={e => set("weekly_checkin_day", e.target.value)}>
          {days.map(d => <option key={d} value={d}>{cap(d)}</option>)}</select>}
        {key + "_time" in data.settings && <input type="time" aria-label={names[kind] + " time"} key={String(data.settings[key + "_time"])}
          defaultValue={data.settings[key + "_time"]} onBlur={e => { if (e.target.value && e.target.value !== data.settings[key + "_time"]) void set(key + "_time", e.target.value); }} />}
        {kind !== "adaptive" && <button onClick={() => run("try " + kind, async () => { setTrial(undefined); setTrial({ kind, ...await api("/practice", { kind }) }); })}>
          {busy === "try " + kind ? "Checking…" : "Try now"}</button>}
      </fieldset>;
    })}
    {trial && <article role="status"><strong>{names[trial.kind]} practice · {outcomes[trial.action]}</strong>
      {trial.action === "invite" && <p>{trial.title}: {trial.body}</p>}<p>{trial.rationale}</p>
      {!!trial.facts.length && <ul>{trial.facts.map(f => <li key={f}>{f}</li>)}</ul>}<small>Nothing was sent or saved.</small></article>}
    <h4>Recent decisions</h4>
    {data.recent.map((r, i) => <details key={i}><summary>{time(r.at)} · {names[r.kind]} · {r.mode === "on" ? cap(r.action) : outcomes[r.action]}</summary>
      {r.action === "invite" && <p>{r.title}: {r.body}</p>}<p>{r.rationale}</p>{!!r.facts.length && <ul>{r.facts.map(f => <li key={f}>{f}</li>)}</ul>}</details>)}
    {!data.recent.length && <p>None yet.{data.upcoming[0] && ` Next is ${names[data.upcoming[0].kind].toLowerCase()}, ${time(data.upcoming[0].at)}.`}</p>}
  </div>;
}
