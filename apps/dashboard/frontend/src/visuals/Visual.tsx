import { Component, useState, type ReactNode } from "react";
import { Chart } from "./Chart";
import { Diagram } from "./Diagram";
import { Custom, Interactive } from "./Frame";
import type { Look } from "./look";
import type { Block } from "./types";
import "./visuals.css";

/** One bad block must not hide its siblings or the conversation. */
class Guard extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  // New content gets a new chance.
  componentDidUpdate(before: { children: ReactNode }) {
    if (this.state.failed && before.children !== this.props.children) this.setState({ failed: false });
  }
  render() { return this.state.failed ? <p role="alert">This part could not be displayed.</p> : this.props.children; }
}

type Props = { artifact: string; revision: number; live?: boolean; look?: Look };

/** Rises into place only if it arrived while the visual was being drawn. */
function Rise({ as: Tag, live, children }: { as: "tr" | "li" | "section"; live?: boolean; children: ReactNode }) {
  const [rise] = useState(live);
  const kind = Tag === "section" ? "viz-block " : "";
  return <Tag className={kind + (rise ? "viz-rise" : "") || undefined}>{children}</Tag>;
}

function Body({ block, artifact, revision, live, look }: Props & { block: Block }) {
  switch (block.type) {
    case "pending": return <div className="viz-pending" role="img" aria-label="This part is being drawn" />;
    case "text": return <p className="viz-text">{block.body}</p>;
    case "chart": return <Chart block={block} live={live} />;
    case "diagram": return <Diagram block={block} live={live} look={look} />;
    case "custom": return <Custom block={block} live={live} />;
    case "interactive": return <Interactive block={block} artifact={artifact} revision={revision} />;
    case "table": return <div className="viz-scroll" tabIndex={0}><table><thead><tr>{block.columns.map((c, i) => <th scope="col" key={i}>{c}</th>)}</tr></thead>
      <tbody>{block.rows.map((r, i) => <Rise as="tr" live={live} key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</Rise>)}</tbody></table></div>;
    case "timeline": return <ol className="viz-timeline">{block.items.map((item, i) => <Rise as="li" live={live} key={i}><time>{item.when}</time><strong>{item.label}</strong>
      {item.detail && <p>{item.detail}</p>}</Rise>)}</ol>;
  }
}

/**
 * Shared by NOVA Home and any app that receives a validated visual spec. Pass live while it is being drawn.
 * Blocks keep their identity between versions, so a change moves what is already on screen.
 */
export function Visual({ blocks, ...rest }: Props & { blocks: Block[] }) {
  return <div className="viz">{blocks.map(block => <Guard key={block.id + " " + block.type}><Rise as="section" live={rest.live}>
    {block.heading && <h4>{block.heading}</h4>}<Body block={block} {...rest} /></Rise></Guard>)}</div>;
}
