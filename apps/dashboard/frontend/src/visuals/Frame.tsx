import { useEffect, useMemo, useRef, useState } from "react";
import type { CustomBlock, InteractiveBlock } from "./types";
// @ts-ignore Plain JavaScript shared with the browser isolation test.
import { interactiveDocument, readMessage, staticDocument } from "./sandbox.js";

export function Custom({ block, live }: { block: CustomBlock; live?: boolean }) {
  const [reveal] = useState(live);
  const source = useMemo(() => staticDocument(block.html, reveal), [block.html, reveal]);
  return <><iframe className="viz-frame" title={block.heading || "Illustration"} aria-description={block.alt} sandbox="" referrerPolicy="no-referrer"
    loading="lazy" srcDoc={source} style={{ height: block.height + 20 }} />
    <details><summary>Text version</summary><p>{block.alt}</p></details></>;
}

export function Interactive({ block, artifact, revision }: { block: InteractiveBlock; artifact: string; revision: number }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState(block.height + 90);
  const [state, setState] = useState<"loading" | "ready" | "stopped">("loading");
  const [attempt, retry] = useState(0);
  const expected = useMemo(() => ({ channel: crypto.randomUUID().replace(/-/g, ""), artifact, revision, origin: location.origin }),
    [artifact, revision, attempt]);
  const source = useMemo(() => block.program && interactiveDocument(block, expected), [block, expected]);
  useEffect(() => {
    setState(block.program ? "loading" : "stopped");
    if (!block.program) return;
    let messages = 0;
    const lost = window.setTimeout(() => setState(s => s === "loading" ? "stopped" : s), 12000);
    const listen = (event: MessageEvent) => {
      const message = readMessage(event, frame.current, expected);
      if (!message || ++messages > 400) return;
      if (message.kind === "size") setHeight(message.value);
      else setState(message.kind);
    };
    window.addEventListener("message", listen);
    return () => { clearTimeout(lost); window.removeEventListener("message", listen); };
  }, [expected, block.program]);
  // Removing the frame ends its worker, so a stopped visual uses nothing.
  return <>
    {state !== "stopped" ? <iframe key={expected.channel} ref={frame} className="viz-frame" title={block.heading || "Interactive visual"}
      aria-description={block.alt} sandbox="allow-scripts" referrerPolicy="no-referrer" srcDoc={source} style={{ height }} />
      : <div className="viz-fallback"><p>{block.alt}</p>{block.program && <button onClick={() => retry(n => n + 1)}>Try the interactive version</button>}</div>}
    {state !== "stopped" && <details><summary>Text version</summary><p>{block.alt}</p></details>}
  </>;
}
