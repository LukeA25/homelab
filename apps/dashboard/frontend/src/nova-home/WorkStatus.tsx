import { Actions } from "./Actions";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

type Job = {
  id: string;
  title: string;
  kind: string;
  revision: number;
  status: string;
  cancelable: boolean;
  updated: number;
  created: number;
  progress: number | null;
  reason?: string;
};

const labels: Record<string, string> = {
  awaiting_approval: "Waiting for approval", retry_wait: "Waiting to retry",
  awaiting_input: "Needs your input", outcome_unknown: "Outcome unconfirmed",
  queued: "Queued", running: "In progress", canceled: "Canceled",
  failed: "Failed", succeeded: "Completed",
};
const done = (j: Job) => ["succeeded", "failed", "canceled"].includes(j.status);
const url = "/api/v2/jobs";

function JobLine({ job, refresh }: { job: Job; refresh: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (done(job)) return;
    const timer = setInterval(() => setNow(Date.now()), 10000);
    return () => clearInterval(timer);
  }, [job.status]);
  const seconds = Math.max(0, Math.round((done(job) ? job.updated : now / 1000) - job.created));
  const [expanded, expand] = useState(false);
  const [detail, setDetail] = useState<{request: string; result?: string}>();
  const [instruction, setInstruction] = useState("");
  useEffect(() => {
    if (!expanded || job.kind !== "voice_work") return;
    const controller = new AbortController();
    fetch(url + "/" + encodeURIComponent(job.id) + "/result", {
      signal: controller.signal, cache: "no-store",
    }).then(async response => {
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (!controller.signal.aborted) setDetail(data);
    }).catch(() => {
      if (!controller.signal.aborted) setError("Unable to load this request.");
    });
    return () => controller.abort();
  }, [expanded, job.id, job.kind, job.revision]);
  async function change(operation: "amend" | "cancel") {
    setBusy(true);
    try {
      const res = await fetch(url + "/" + encodeURIComponent(job.id) + "/" + operation, {
        method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ revision: job.revision, instruction: operation === "amend" ? instruction.trim() : undefined }), signal: AbortSignal.timeout(8000),
      });
      if (!res.ok || (await res.json()).status !== "success") throw new Error();
      refresh();
    } catch {
      setError("Change unconfirmed. Check the latest status.");
    } finally { setBusy(false); }
  }
  return <details className="job-line" onToggle={event => expand(event.currentTarget.open)}>
    <summary>{job.title} <span>{job.kind === "voice_work" && job.reason ? job.reason : labels[job.status]}{job.progress != null && " · " + job.progress + "%"}</span></summary>
    <small>{seconds}s elapsed · Updated {new Date(job.updated * 1000).toLocaleTimeString()}</small>
    {job.kind !== "voice_work" && job.reason && <p>{job.reason}</p>}
    {detail && <p>{detail.request}</p>}
    {detail?.result && <p>{detail.result}</p>}
    {job.kind === "voice_work" && job.cancelable && <form onSubmit={event => {
      event.preventDefault();
      if (!busy && instruction.trim()) void change("amend");
    }}>
      <input aria-label="Replacement request" placeholder="Replace with…" maxLength={2000}
        value={instruction} onChange={event => setInstruction(event.target.value)} />
      <button disabled={busy || !instruction.trim()}>Replace</button>
    </form>}
    {job.cancelable && <button disabled={busy} onClick={() => change("cancel")}>Cancel request</button>}
    {error && <p role="alert">{error}</p>}
  </details>;
}

export function WorkStatus() {
  const [announcement, announce] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [message, setMessage] = useState("");
  const [generation, restart] = useState(0);
  const refresh = () => restart(n => n + 1);
  useEffect(() => {
    let stream: EventSource | undefined;
    let timer: number;
    let stopped = false;
    function retry() {
      stream?.close();
      if (stopped) return;
      setMessage("Work status unavailable · Reconnecting…");
      setJobs([]);
      timer = window.setTimeout(refresh, 5000);
    }
    async function connect() {
      const response = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(8000) });
      if (!response.ok) throw new Error();
      const snapshot = await response.json();
      if (stopped) return;
      setJobs(snapshot.jobs);
      setMessage("");
      window.dispatchEvent(new Event("nova-jobs"));
      stream = new EventSource(url + "/stream?cursor=" + snapshot.cursor);
      stream.onerror = retry;
      stream.addEventListener("reset", refresh);
      for (const name of ["visual", "open-visual"]) stream.addEventListener(name, event =>
        window.dispatchEvent(new CustomEvent("nova-" + name, { detail: JSON.parse((event as MessageEvent).data) })));
      stream.addEventListener("job", event => {
        const next: Job = JSON.parse((event as MessageEvent).data);
        window.dispatchEvent(new CustomEvent("nova-job", { detail: next }));
        if (done(next)) announce(next.title + " · " + labels[next.status]);
        setJobs(old => old.some(j => j.id === next.id && j.revision >= next.revision)
          ? old : [next, ...old.filter(j => j.id !== next.id)]);
      });
    }
    void connect().catch(retry);
    const resume = () => { if (!document.hidden) refresh(); };
    window.addEventListener("pageshow", resume);
    document.addEventListener("visibilitychange", resume);
    return () => {
      stopped = true;
      clearTimeout(timer);
      stream?.close();
      window.removeEventListener("pageshow", resume);
      document.removeEventListener("visibilitychange", resume);
    };
  }, [generation]);
  const active = jobs.filter(j => !done(j));
  const recent = jobs.filter(done).slice(0, 3);
  const headline = active.length ? active.length + " active" : "Recent work";
  return <>
    {createPortal(message || (active.length ? headline : announcement), document.getElementById("voice-work")!)}
    {document.getElementById("chat-work") && createPortal(
      message || (active.length ? headline : announcement), document.getElementById("chat-work")!)}
    <div role="status" className="work-note">{message || (jobs.length ? headline : "")}</div>
    <Actions revision={active.filter(j => j.status === "awaiting_approval").map(j => j.id).join(",")} />
    {active.filter(job => job.status !== "awaiting_approval").map(job => <JobLine key={job.id} job={job} refresh={refresh} />)}
    {!!recent.length && <details className="job-history">
      <summary>Last {recent.length} {recent.length === 1 ? "request" : "requests"}</summary>
      {recent.map(job => <JobLine key={job.id} job={job} refresh={refresh} />)}
    </details>}
  </>;
}
