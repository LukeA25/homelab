import { Component, type ReactNode } from "react";
import { Chart } from "./Chart";
import { Diagram } from "./Diagram";
import { Custom, Interactive } from "./Frame";
import type { Block } from "./types";
import "./visuals.css";

/** One bad block must not hide its siblings or the conversation. */
class Guard extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? <p role="alert">This part could not be displayed.</p> : this.props.children; }
}

function Body({ block, artifact, revision }: { block: Block; artifact: string; revision: number }) {
  switch (block.type) {
    case "text": return <p className="viz-text">{block.body}</p>;
    case "chart": return <Chart block={block} />;
    case "diagram": return <Diagram block={block} />;
    case "custom": return <Custom block={block} />;
    case "interactive": return <Interactive block={block} artifact={artifact} revision={revision} />;
    case "table": return <div className="viz-scroll" tabIndex={0}><table><thead><tr>{block.columns.map((c, i) => <th scope="col" key={i}>{c}</th>)}</tr></thead>
      <tbody>{block.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table></div>;
    case "timeline": return <ol className="viz-timeline">{block.items.map((item, i) => <li key={i}><time>{item.when}</time><strong>{item.label}</strong>
      {item.detail && <p>{item.detail}</p>}</li>)}</ol>;
  }
}

/** Shared by NOVA Home and any app that receives a validated visual spec. */
export function Visual({ blocks, artifact, revision }: { blocks: Block[]; artifact: string; revision: number }) {
  return <div className="viz">{blocks.map(block => <Guard key={block.id + revision}><section className="viz-block">
    {block.heading && <h4>{block.heading}</h4>}<Body block={block} artifact={artifact} revision={revision} /></section></Guard>)}</div>;
}
