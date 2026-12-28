import { CheckIns } from "./CheckIns";
import { Planner } from "./Planner";
import { useVisuals, Visuals, VoiceVisuals } from "./Visuals";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

type Turn = { id: number; role: string; text: string };
type Thread = { id: string; updated: number; checkin?: string };
type Fact = { id: string; revision: number; text: string; kind: string; ts: string;
  topics: string[]; evidence: {type?:string; evidence?:string}[]; history: {ts:string;text:string}[] };
type Schedule = {
  zone:string; fallback:boolean;
  rules:{id:string; state:string; record:{instruction:string}}[];
  events:{id:string; title:string; status:string; due:number; handler:string|null; result:string|null}[];
  outbox:{event:string; status:string}[];
  interactions:{id:string; topic:string; state:string}[];
};
type Usage = { models: Record<string,string>; budget: { month_usd:number; warn_usd:number; limit_usd:number };
  calls: { purpose:string; model:string; calls:number; usd:number; unknown:number; input:number; output:number }[] };

async function api(path: string, body?: object, deletion?: string) {
  const res = await fetch("/api/v2/" + path, {
    cache: "no-store", redirect: "error", signal: AbortSignal.timeout(12000),
    method: deletion ? "DELETE" : body ? "POST" : "GET",
    headers: { "Content-Type": "application/json", ...(deletion ? {"X-Confirm-Deletion": deletion} : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const failure = await res.json().catch(() => ({}));
    const message = failure.error?.message || failure.detail;
    throw Error(typeof message === "string" ? message : "Could not verify this request.");
  }
  return res.json();
}

const when = (seconds: number) => new Date(seconds * 1000).toLocaleString();
export function Conversation() {
  const [mode, setMode] = useState<"Text"|"Memory"|"Usage"|"Schedule"|null>(null);
  const [thread, setThread] = useState<Thread>();
  const [recent, setRecent] = useState<Thread[]>([]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [partial, setPartial] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [facts, setFacts] = useState<Fact[]>([]);
  const [query, setQuery] = useState("");
  const [schedule,setSchedule] = useState<Schedule>();
  const [usage, setUsage] = useState<Usage>();
  const [strong, setStrong] = useState(false);
  const [generation, reload] = useState(0);
  const [retry, setRetry] = useState<{text:string;token:string;strong:boolean}>();
  const visuals = useVisuals();
  const end = useRef<HTMLDivElement>(null);
  const epoch = useRef(0);
  const sentToken = useRef<string>();
  const fail = (e: Error) => setError(e.message || "Connection lost. Check your connection.");
  const refresh = () => reload(n => n+1);

  async function open(fresh=false, checkin?:string, id?:string) {
    if (thread && mode === "Text" && thread.id !== id) void api("threads/"+thread.id+"/close",{}).catch(()=>{});
    const request = ++epoch.current;
    sentToken.current = undefined;
    setMode("Text"); setThread(undefined); setTurns([]); setError(""); setPartial("");
    setDraft(""); setRetry(undefined); setBusy(false); setStatus("Loading…");
    try {
      const key = id || (await api("threads", {fresh, checkin})).id;
      if (request !== epoch.current) return;
      setThread({id:key, updated:Date.now()/1000});
      api("threads").then(setRecent).catch(fail);
      api("usage").then(setUsage).catch(fail);
    } catch (e) { setStatus(""); fail(e as Error); }
  }

  useEffect(() => {
    function show(event: Event) {
      const detail = (event as CustomEvent).detail;
      void open(false, detail?.checkin, detail?.id);
    }
    window.addEventListener("nova-text", show);
    return () => window.removeEventListener("nova-text", show);
  }, []);

  useEffect(() => {
    if (mode !== "Text" || !thread) return;
    let stopped = false, stream: EventSource | undefined, timer: number;
    const path = "threads/" + thread.id;
    function reconnect() {
      if (stopped) return;
      stream?.close();
      setStatus("Reconnecting…");
      timer = window.setTimeout(refresh, 2500);
    }
    api(path).then(snapshot => {
      if (stopped) return;
      setTurns(snapshot.turns); setPartial("");
      setThread(t => t && {...t, checkin:snapshot.checkin});
      const state = snapshot.request?.state;
      setBusy(state === "running");
      setStatus(state === "running" ? "Responding…" : state && state !== "done"
        ? "Reply " + state + ". Check completed actions before sending again." : "");
      if (["assistant_closed", "checkin_completed"].includes(snapshot.request?.end_reason) &&
          snapshot.request.token === sentToken.current) {
        setBusy(true);
        setStatus(snapshot.request.end_reason === "checkin_completed" ? "Check-in complete" : "Conversation ended");
        timer = window.setTimeout(() => {
          close();
        }, 1400);
        return;
      }
      stream = new EventSource("/api/v2/" + path + "/stream?cursor=" + snapshot.cursor);
      stream.onerror = reconnect;
      stream.onmessage = event => {
        if (stopped) return;
        const data = JSON.parse(event.data);
        if (data.type === "delta") setPartial(s => s + data.text);
        else if (data.type === "status") setStatus(data.tool || data.phase);
        else refresh();
      };
    }).catch(e => { if (!stopped) { fail(e); setStatus(""); } });
    return () => { stopped = true; stream?.close(); clearTimeout(timer); };
  }, [thread?.id, generation, mode]);

  // Match the gateway's ten-minute text timeout. Preserve unsent drafts.
  useEffect(() => {
    if (!thread || mode !== "Text" || busy || draft || retry || error) return;
    const timer = window.setTimeout(close, 600_000);
    return () => window.clearTimeout(timer);
  }, [thread?.id, mode, busy, draft, retry, error, turns]);

  useEffect(() => { end.current?.scrollIntoView({block:"nearest"}); }, [turns,partial]);

  async function send(message: {text:string;token:string;strong:boolean} = {text:draft, token:crypto.randomUUID(), strong}) {
    if (!thread || busy || !message.text.trim()) return;
    sentToken.current = message.token;
    setBusy(true); setError(""); setStatus("Sending…");
    try {
      await api("threads/" + thread.id + "/turns", message);
      setDraft(""); setRetry(undefined); setStrong(false); refresh();
    } catch (e) {
      fail(e as Error); setBusy(false); setRetry(message); setStatus("Delivery unconfirmed");
    }
  }

  async function search() {
    setError("");
    setFacts(await api("memory?q=" + encodeURIComponent(query)));
  }

  async function edit(fact: Fact, remove=false) {
    const path = "memory/" + encodeURIComponent(fact.id);
    if (remove) {
      if (!confirm("Permanently remove this fact from memory? Recaps that mention it will be cleared. Past conversations and backups are kept.")) return;
      await api(path + "?revision=" + fact.revision, undefined, fact.id);
    } else {
      const text = prompt("Correct this memory. The previous version stays in history.", fact.text);
      if (!text?.trim() || text === fact.text) return;
      await api(path + "/correct", {text, revision:fact.revision});
    }
    await search();
  }

  function close() {
    sentToken.current = undefined;
    if (thread && mode === "Text") void api("threads/"+thread.id+"/close",{}).catch(()=>{});
    epoch.current++;
    setMode(null); setError(""); setStatus(""); setPartial(""); setFacts([]); setTurns([]);
  }

  return <>
    <div className="conversation-bar">
      <Planner />
      <button onClick={() => open()}>Text</button>
      <button onClick={() => open(true)}>New chat</button>
      <button onClick={() => {setMode("Memory"); search().catch(fail);}}>Memory</button>
      <button onClick={() => {setMode("Schedule"); setSchedule(undefined); api("schedule").then(setSchedule).catch(fail);}}>Schedule</button>
      <button onClick={visuals.list}>Visuals</button>
      <button onClick={() => {setMode("Usage"); api("usage").then(setUsage).catch(fail);}}>Usage</button>
    </div>
    <VoiceVisuals state={visuals} />
    {!mode && createPortal(<Visuals state={visuals} />, document.body)}
    {mode && createPortal(<dialog className="conversation" ref={node => {
      if (node && !node.open) node.showModal();
    }} onCancel={close}>
      <header><strong>{mode === "Text" ? "NOVA" : mode}</strong>
        {mode === "Text" && <button disabled={!thread || busy} onClick={() => {
          const talk = document.getElementById("talk")!;
          talk.dataset.thread = thread!.id;
          if (thread?.checkin) talk.dataset.checkin = thread.checkin;
          close(); talk.click();
        }}>Talk</button>}
        {mode === "Text" && <button aria-expanded={!!visuals.open} onClick={visuals.toggle}>Visuals</button>}
        <button onClick={close}>Close</button>
      </header>
      {error && <p role="alert">{error}</p>}
      {mode === "Text" && <>
        <select aria-label="Resume conversation" disabled={busy} value={thread?.id || ""}
          onChange={e => open(false, undefined, e.target.value)}>
          {recent.map(t => <option key={t.id} value={t.id}>{when(t.updated)}</option>)}
        </select>
        <section aria-label="Conversation">
          {turns.length >= 40 && <button onClick={async () => {
            try {
              const older = await api("threads/"+thread?.id+"?before="+turns[0].id);
              setTurns(t => [...older.turns,...t]);
            } catch(e) {fail(e as Error);}
          }}>Earlier messages</button>}
          {turns.map(t => <p key={t.id} className={t.role}><small>{t.role === "user" ? "You" : "NOVA"}</small>{t.text}</p>)}
          {partial && <p><small>NOVA</small>{partial}</p>}
          <div ref={end} />
        </section>
        <div role="status">{status}</div>
        <div id="chat-work" />
        {usage?.models.strong && <label><input type="checkbox" checked={strong} onChange={e=>setStrong(e.target.checked)}/> Stronger model for this turn</label>}
        {retry && <button disabled={busy} onClick={()=>send(retry)}>Retry same request</button>}
        <form onSubmit={e=>{e.preventDefault(); void send();}}>
          <input aria-label="Message NOVA" placeholder="Message NOVA" maxLength={8000} value={draft}
            disabled={busy || !!retry} onChange={e=>setDraft(e.target.value)}/>
          {busy ? <button type="button" onClick={()=>api("threads/"+thread?.id+"/stop",{}).then(refresh).catch(fail)}>Stop</button>
            : <button disabled={!thread || !!retry || !draft.trim()}>Send</button>}
        </form>
      </>}
      {mode === "Memory" && <>
        <form onSubmit={e=>{e.preventDefault(); search().catch(fail);}}>
          <input aria-label="Search memory" value={query} placeholder="Search memories" onChange={e=>setQuery(e.target.value)}/>
          <button>Search</button>
        </form>
        <section>{!facts.length && !error && <p>No memories found.</p>}
          {facts.map(f=><article key={f.id}>
            <small>{new Date(f.ts).toLocaleDateString()} · {f.kind} · {f.topics.join(", ")}</small>
            <p>{f.text}</p><details><summary>Evidence and history</summary>
              {f.evidence.map((v,i)=><p key={i}>{v.type} {v.evidence}</p>)}
              {f.history.slice(0,-1).map((v,i)=><p key={i}>{new Date(v.ts).toLocaleDateString()} · {v.text}</p>)}
            </details>
            <button onClick={()=>edit(f).catch(fail)}>Correct</button>
            <button onClick={()=>edit(f,true).catch(fail)}>Forget</button>
          </article>)}
        </section>
      </>}
      {mode === "Schedule" && schedule && <section>
        <p>{schedule.zone}{schedule.fallback ? " · Home fallback" : ""}</p>
        <h3>Automations</h3>
        {schedule.rules.map(r=><article key={r.id}>{r.record.instruction} · {r.state}</article>)}
        {!schedule.rules.length && <p>No standing rules</p>}
        <h3>Events</h3>
        {schedule.events.map(e=><article key={e.id}>{e.title} · {e.status}
          <p>{new Date(e.due*1000).toLocaleString(undefined,{timeZone:schedule.zone})} · {e.handler || "Reminder"} {e.result}</p>
        </article>)}
        {!schedule.events.length && <p>No recent events</p>}
        <h3>Notifications</h3>
        {schedule.outbox.map(n=><article key={n.event}>{schedule.events.find(e=>e.id===n.event)?.title || n.event} · {n.status}</article>)}
        {!schedule.outbox.length && <p>No recent notifications</p>}
        <h3>Check-ins</h3>
        <CheckIns />
        <h4>Conversations</h4>
        {schedule.interactions.map(i=><article key={i.id}>{i.topic} · {i.state}</article>)}
        {!schedule.interactions.length && <p>No recent check-ins</p>}
      </section>}
      {mode === "Usage" && usage && <section>
        <p>Voice estimate this month · ${usage.budget.month_usd.toFixed(2)}</p>
        <p>Warning at ${usage.budget.warn_usd} · Voice pauses at ${usage.budget.limit_usd}</p>
        {Object.entries(usage.models).map(([purpose,model])=><p key={purpose}>{purpose} · {model || "Off"}</p>)}
        {usage.calls.map((c,i)=><article key={i}>{c.purpose} · {c.model} · {c.calls} calls
          <p>{c.input} input · {c.output} output tokens · ${c.usd.toFixed(4)} estimated · {c.unknown} unmetered</p></article>)}
      </section>}
      <Visuals state={visuals} thread={mode === "Text" ? thread?.id : undefined} />
    </dialog>, document.body)}
  </>;
}
