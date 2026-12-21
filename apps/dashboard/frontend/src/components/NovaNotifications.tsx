import { useEffect, useState } from "react";

declare global {
  interface Window {
    HomelabNotify?: {
      subscribed(): Promise<boolean>;
      enable(): Promise<{ ok: boolean; reason?: string }>;
      disable(): Promise<{ ok: boolean }>;
    };
  }
}

export function NovaNotifications() {
  const [subscribed, setSubscribed] = useState<boolean | null>(null);
  const [focus, setFocus] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const response = await fetch("/api/v2/notifications/settings", { signal: controller.signal, cache: "no-store" });
      if (!response.ok) throw new Error();
      const info = await response.json();
      const age = info.observed ? Math.max(0, Math.floor((Date.now() / 1000 - info.observed) / 60)) + "m ago" : "no report";
      setFocus("Focus " + info.focus + " · " + age + " · " + info.queued + " queued");
      const client = window.HomelabNotify;
      if (response.ok && client) {
        const enabled = await client.subscribed();
        if (!controller.signal.aborted) setSubscribed(enabled);
      }
    }

    const refresh = () => {
      if (!document.hidden) void load().catch(() => setFocus("Notification status unavailable"));
    };
    refresh();
    const timer = setInterval(refresh, 30000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
      controller.abort();
    };
  }, []);

  async function toggle() {
    const client = window.HomelabNotify;
    if (!client) return;
    setBusy(true);
    setError("");
    try {
      const result = subscribed ? await client.disable() : await client.enable();
      if (!result.ok) {
        throw new Error("reason" in result && typeof result.reason === "string"
          ? result.reason : "Could not update notifications.");
      }
      setSubscribed(!subscribed);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update notifications.");
    } finally {
      setBusy(false);
    }
  }

  if (subscribed === null) return <small>{focus}</small>;
  return (
    <div className="flex flex-col items-start gap-1">
      <small>{focus}</small>
      <button type="button" className="text-sm text-ink-muted underline hover:text-ink"
        onClick={toggle} disabled={busy}>
        {subscribed ? "Disable NOVA notifications" : "Select this iPhone for NOVA alerts"}
      </button>
      {error && <p role="status" className="text-xs text-ink-muted">{error}</p>}
    </div>
  );
}
