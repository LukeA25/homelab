import { useCallback, useEffect, useState } from "react";

type Pending = { id: string; summary: string; revision: number; expires_at: number };
type Change = { id: string; title: string; created: number };

async function request(path: string, body?: object) {
  const response = await fetch("/api/v2/" + path, {
    method: body ? "POST" : "GET",
    cache: "no-store",
    headers: body ? { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() } : {},
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(body ? 65000 : 8000),
  });
  if (!response.ok) throw new Error();
  return response.json();
}

export function Actions({ revision }: { revision: string }) {
  const [pending, setPending] = useState<Pending[]>([]);
  const [history, setHistory] = useState<Change[]>([]);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [refresh, setRefresh] = useState(0);
  const reload = useCallback(() => setRefresh(n => n + 1), []);
  useEffect(() => {
    let current = true;
    request("interactions").then(data => {
      if (current) setPending(data.interactions);
    }).catch(() => { if (current) setPending([]); });
    if (open) request("actions").then(data => {
      if (current) setHistory(data.actions);
    }).catch(() => { if (current) setMessage("Couldn’t refresh recent actions."); });
    const timer = window.setInterval(() => {
      if (!document.hidden && (open || pending.length)) reload();
    }, 15000);
    window.addEventListener("focus", reload);
    return () => {
      current = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", reload);
    };
  }, [open, refresh, revision, pending.length, reload]);

  async function decide(item: Pending | Change, decision?: "yes" | "no") {
    setBusy(true);
    setMessage("");
    try {
      if ("revision" in item) {
        const result = await request("interactions/" + item.id + "/resolve", {revision: item.revision, decision});
        setMessage(result.status === "success" ? (decision === "yes" ? "Completed." : "Declined.")
          : result.status === "pending" ? "Approved. Still working." : "Check the latest request status.");
      } else {
        const result = await request("actions/" + item.id + "/undo", {});
        setMessage(result.ok ? "Undone. Reopen the affected view to refresh." :
          result.result?.error || result.result?.result?.error || "Undo unconfirmed. Check the latest state.");
      }
    } catch {
      setMessage("Result unconfirmed. Check the latest state before retrying.");
    } finally {
      setBusy(false);
      reload();
    }
  }
  return <>
    {pending.map(item => <section className="job-line action-card" key={item.id}>
      <p>{item.summary}</p>
      <small>Expires {new Date(item.expires_at * 1000).toLocaleTimeString()}</small>
      <div>
        <button disabled={busy} onClick={() => decide(item, "yes")}>Approve</button>
        <button disabled={busy} onClick={() => decide(item, "no")}>Decline</button>
      </div>
    </section>)}
    {message && <p role="status">{message}</p>}
    <details className="job-history" onToggle={event => setOpen(event.currentTarget.open)}>
      <summary>Recent actions</summary>
      {open && (history.length ? history.map(item => <section className="job-line action-card" key={item.id}>
        <p>{item.title}</p>
        <small>{new Date(item.created * 1000).toLocaleString()}</small>
        <button disabled={busy} onClick={() => decide(item)}>Undo</button>
      </section>) : <p>No recent changes to undo.</p>)}
    </details>
  </>;
}
