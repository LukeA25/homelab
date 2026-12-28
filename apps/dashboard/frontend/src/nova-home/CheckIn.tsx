import { useEffect, useState } from "react";

type Card = { title: string; body: string; decision?: string; mode: string; expired: boolean };

export function CheckIn() {
  const key = new URLSearchParams(location.search).get("checkin");
  const [card, setCard] = useState<Card>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [closed, setClosed] = useState(false);
  const path = "/api/v2/notifications/cards/" + key;

  async function load(decision?: string) {
    setBusy(true);
    try {
      const res = await fetch(path, {
        cache: "no-store", method: decision ? "POST" : "GET",
        headers: { "Content-Type": "application/json" },
        body: decision ? JSON.stringify({ decision }) : undefined,
      });
      if (!res.ok) throw new Error();
      setCard(await res.json());
      setError("");
    } catch {
      setError("Could not verify this check-in.");
    } finally { setBusy(false); }
  }

  useEffect(() => {
    if (key && /^[a-f0-9]{32}$/.test(key)) void load();
  }, [key]);

  function dismiss(voice = false) {
    setClosed(true);
    history.replaceState(null, "", "/");
    const talk = document.getElementById("talk");
    if (voice && talk && key) {
      talk.dataset.checkin = key;
      talk.click();
    }
  }

  if (closed || (!card && !error)) return null;
  return <dialog ref={node => { if (node && !node.open) node.showModal(); }}
    onCancel={() => dismiss()} className="nova-checkin">
    {error ? <p role="alert">{error}</p> : card && <>
      <strong>{card.title}</strong>
      <p>{card.body}</p>
      {card.decision ? <p>Intention recorded · {card.decision}</p> : card.expired ? <p>Check-in expired</p> : <>
        {card.mode === "question" && <>
          <button disabled={busy} onClick={() => load("yes")}>Yes</button>
          <button disabled={busy} onClick={() => load("no")}>No</button>
        </>}
        <button disabled={busy} onClick={() => dismiss(true)}>Talk to NOVA</button>
        <button disabled={busy} onClick={() => {dismiss(); window.dispatchEvent(new CustomEvent("nova-text", {detail:{checkin:key}}));}}>Reply by text</button>
      </>}
    </>}
    <button onClick={() => dismiss()}>Close</button>
  </dialog>;
}
