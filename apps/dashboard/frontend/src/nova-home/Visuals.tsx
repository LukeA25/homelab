import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Visual } from "../visuals/Visual";
import type { Block, Spec } from "../visuals/types";

type Source = { name: string; kind: string; observed?: string; calendar?: string };
type Artifact = { id: string; title: string; revision: number; shown?: number; spec?: Spec; sources?: Source[];
  history: { revision: number; created: number; request: string; changes: string[] }[];
  building?: Drawing };
type Drawing = { job: string; id?: string; title: string; blocks: Block[] };
type Index = { visuals: { id: string; title: string; revision: number; updated: number }[];
  building: { job: string; id: string; request: string }[] };

async function api(path = "", body?: object, token?: string) {
  const response = await fetch("/api/v2/artifacts" + path, { cache: "no-store", redirect: "error",
    signal: AbortSignal.timeout(12000), method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json", ...(token ? { "Idempotency-Key": token } : {}) },
    body: body ? JSON.stringify(body) : undefined });
  if (!response.ok) {
    const failure = await response.json().catch(() => ({}));
    const message = failure.error?.message || failure.detail;
    throw Error(typeof message === "string" ? message : "Visuals are unavailable. Try again.");
  }
  return response.json();
}

/** Lives above the text dialog so a visual stays open when voice and text switch. */
export function useVisuals() {
  const [index, setIndex] = useState<Index>({ visuals: [], building: [] });
  const [open, setOpen] = useState<string | "list">();
  const [art, setArt] = useState<Artifact>();
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  // The last visual stays one tap away after it is closed.
  const [last, setLast] = useState<{ id: string; title: string }>();
  // Set while a visual is drawn in front of the reader. Saved visuals open without replaying.
  const [live, setLive] = useState(false);
  const asked = useRef<string>();
  const seen = useRef(new Set<string>());
  const wanted = useRef<{ id: string; revision?: number }>();
  const latest = useRef(0);

  const load = useCallback(async (id: string, revision?: number) => {
    wanted.current = { id, revision };
    const mine = ++latest.current;
    try {
      const next: Artifact = await api("/" + id + (revision ? "?revision=" + revision : ""));
      if (mine !== latest.current) return;
      // The stream may already be ahead of this answer.
      setArt(old => next.building && old?.building?.job === next.building.job && old.building.blocks.length ? { ...next, building: old.building } : next);
      setLast({ id, title: next.title });
      setError("");
    } catch (e) {
      if (mine === latest.current) setError((e as Error).message);
    }
  }, []);
  const show = useCallback((id: string, revision?: number, drawing = false) => {
    setOpen(id); setNote(""); setLive(drawing);
    setLast(old => old?.id === id ? old : { id, title: "visual" }); setArt(old => old?.id === id ? old : undefined);
    void load(id, revision);
  }, [load]);

  const refresh = useCallback(async (job?: { id: string; status: string; reason?: string; created: number }) => {
    try {
      const next: Index = await api();
      setIndex(next);
      const fresh = next.building.find(b => !seen.current.has(b.job));
      next.building.forEach(b => seen.current.add(b.job));
      // A new request opens by itself. Closing it is respected while it finishes.
      if (fresh) return show(fresh.id, undefined, true);
      if (job && !seen.current.has(job.id)) {
        seen.current.add(job.id);
        if (job.status === "succeeded" && next.visuals[0] && Date.now() / 1000 - job.created < 300) return show(next.visuals[0].id, undefined, true);
      }
      if (job && ["failed", "canceled"].includes(job.status))
        setNote(job.status === "canceled" ? "Canceled. The last version is unchanged." : "That could not be drawn. The last version is unchanged.");
      if (wanted.current) void load(wanted.current.id, job?.status === "succeeded" ? undefined : wanted.current.revision);
    } catch { /* The job line still reports the state. */ }
  }, [load, show]);

  useEffect(() => {
    void refresh();
    const job = (event: Event) => { const j = (event as CustomEvent).detail; if (j.kind === "visual") void refresh(j); };
    const again = () => void refresh();
    const drawing = (event: Event) => {
      const next: Drawing = (event as CustomEvent).detail;
      if (!seen.current.has(next.job)) { seen.current.add(next.job); show(next.id!, undefined, true); }
      if (wanted.current?.id !== next.id || wanted.current?.revision) return;
      setLive(true);
      setArt(old => ({ ...(old?.id === next.id ? old! : { id: next.id!, title: next.title, revision: 0, history: [] }), building: next }));
    };
    const opening = (event: Event) => {
      const { token, id, revision } = (event as CustomEvent).detail;
      if (asked.current === token) return;
      asked.current = token;
      show(id, revision || undefined);
    };
    window.addEventListener("nova-visual", drawing);
    window.addEventListener("nova-open-visual", opening);
    window.addEventListener("nova-job", job);
    window.addEventListener("nova-jobs", again);
    return () => { window.removeEventListener("nova-job", job); window.removeEventListener("nova-jobs", again);
      window.removeEventListener("nova-visual", drawing); window.removeEventListener("nova-open-visual", opening); };
  }, [refresh, show]);

  const close = () => { setOpen(undefined); wanted.current = undefined; latest.current++; setArt(undefined); setNote(""); setError(""); };
  const list = () => { close(); setOpen("list"); void refresh(); };
  const toggle = () => open ? close() : last ? show(last.id) : list();
  return { index, open, art, error, note, live, last, show, close, list, toggle, refresh, setError, setNote };
}

/** The Home screen is inactive during voice, so voice has its own way back to visuals. */
export function VoiceVisuals({ state }: { state: ReturnType<typeof useVisuals> }) {
  const { open, last, toggle } = state;
  return createPortal(<button type="button" aria-expanded={!!open} aria-label={open ? "Close visual" : last ? "Show " + last.title : "Visuals"}
    onClick={toggle}>Visuals</button>, document.getElementById("voice-visuals")!);
}

export function Visuals({ state, thread }: { state: ReturnType<typeof useVisuals>; thread?: string }) {
  const { index, open, art, error, note, live, show, close, list, refresh, setError, setNote } = state;
  const [tall, setTall] = useState(false);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ text: string; target: string; token: string }>();
  useEffect(() => {
    if (!open) return;
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape" && !document.querySelector("dialog[open]")) close(); };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [open]);
  if (!open) return null;
  const listing = open === "list";
  const building = art?.building;
  // While drawing or changing the newest version, show each part as it arrives.
  const blocks = building?.blocks.length && (!art?.shown || art.shown === art.revision) ? building.blocks : art?.spec?.blocks;
  const version = art?.history.find(h => h.revision === art.shown);

  async function send() {
    const text = draft.trim(), target = listing ? "" : `/${art!.id}/revisions`;
    if (!text || busy) return;
    // Repeating an unconfirmed request reuses its token so it cannot run twice.
    if (pending.current?.text !== text || pending.current.target !== target)
      pending.current = { text, target, token: crypto.randomUUID() };
    setBusy(true); setError(""); setNote("");
    try {
      await api(target, listing ? { request: text, thread } : { base: art!.revision, change: text }, pending.current.token);
      pending.current = undefined;
      setDraft("");
      await refresh();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  return <section className="visual-sheet" data-tall={tall || listing || undefined} aria-label="Visual">
    <header>
      <strong>{listing ? "Visuals" : building?.title || art?.title || "Visual"}</strong>
      {!listing && <button onClick={() => setTall(!tall)}>{tall ? "Smaller" : "Larger"}</button>}
      {!listing && <button onClick={list}>All</button>}
      <button onClick={close}>Close</button>
    </header>
    <div role="status" className="visual-state">{note || (building ? (art!.revision ? "Updating…" : "Drawing…") : "")}</div>
    {error && <p role="alert">{error}</p>}
    <div className="visual-body">
      {listing && index.building.map(b => <button className="visual-item" key={b.job} onClick={() => show(b.id)}>{b.request}<small>Drawing…</small></button>)}
      {listing && !!index.visuals.length && <p className="visual-note">Every visual is saved here, including ones from earlier conversations.</p>}
      {listing && index.visuals.map(v => <button className="visual-item" key={v.id} onClick={() => show(v.id)}>{v.title}
        <small>{new Date(v.updated * 1000).toLocaleString()} · Version {v.revision}</small></button>)}
      {listing && !index.visuals.length && !index.building.length && <p>Nothing drawn yet.</p>}
      {!listing && art && <>
        {blocks && <Visual key={art.id} blocks={blocks} artifact={art.id} revision={art.shown || 0} live={live} />}
        {!!version?.changes.length && <p className="visual-changes">{version.changes.join(" · ")}</p>}
        {art.spec && <details><summary>Description</summary><p>{art.spec.summary}</p>
          {art.sources?.map(s => <p key={s.name}>Source: {s.name}{s.observed && ", " + new Date(s.observed).toLocaleString()}
            {s.calendar && s.calendar !== "ok" && ", calendar " + s.calendar}</p>)}</details>}
        {art.history.length > 1 && <nav aria-label="Versions">
          <button disabled={art.shown === 1} onClick={() => show(art.id, art.shown! - 1)}>Previous</button>
          <span>Version {art.shown} of {art.revision}</span>
          <button disabled={art.shown === art.revision} onClick={() => show(art.id, art.shown! + 1)}>Next</button></nav>}
      </>}
    </div>
    {(listing || art?.spec) && <form onSubmit={e => { e.preventDefault(); void send(); }}>
      <input aria-label={listing ? "Describe a visual" : "Change this visual"} placeholder={listing ? "Draw…" : "Change…"} maxLength={2000}
        value={draft} onChange={e => setDraft(e.target.value)} />
      <button disabled={busy || !draft.trim()}>{listing ? "Draw" : "Change"}</button></form>}
  </section>;
}
