export type VisualNode = { id: string; label: string; detail: string; col: number; row: number;
  shape: string; tone: string; icon: string };
export type VisualEdge = { id: string; source: string; target: string; label: string; dashed: boolean; both: boolean };
export type Control = { id: string; label: string; kind: "slider" | "choice"; min: number; max: number;
  step: number; value: number; options: string[] };
type Base = { id: string; heading: string };
export type DiagramBlock = Base & { type: "diagram"; nodes: VisualNode[]; edges: VisualEdge[];
  groups: { id: string; label: string; nodes: string[] }[] };
export type ChartBlock = Base & { type: "chart"; form: "bar" | "line" | "area"; x_label: string; y_label: string;
  unit: string; categories: string[]; series: { name: string; values: (number | null)[] }[];
  illustrative: boolean; note: string };
export type CustomBlock = Base & { type: "custom"; height: number; alt: string; html: string };
export type InteractiveBlock = Base & { type: "interactive"; height: number; alt: string; controls: Control[]; program: string };
export type Block = DiagramBlock | ChartBlock | CustomBlock | InteractiveBlock
  | Base & { type: "pending" }
  | Base & { type: "text"; body: string }
  | Base & { type: "table"; columns: string[]; rows: string[][] }
  | Base & { type: "timeline"; items: { when: string; label: string; detail: string }[] };
export type Spec = { title: string; summary: string; blocks: Block[] };
