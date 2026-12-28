"""Visual blocks, their limits and exact edits. Model output is untrusted until it passes here."""

import copy
import json
import math
import re
from hashlib import sha256
from html import escape
from html.parser import HTMLParser

MAX_BLOCKS = 6
MAX_BYTES = 120_000
SHAPES = ("box", "round", "circle", "store", "cloud")
TONES = ("mint", "amber", "blue", "violet", "coral", "muted")
ICONS = ("none", "phone", "server", "database", "cloud", "brain", "mic", "bell", "calendar", "lock", "user",
         "code", "home", "book", "dumbbell", "music", "wallet", "chart", "clock", "globe", "file", "bolt")
KEY = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")


def obj(**props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


def many(items):
    return {"type": "array", "items": items}


def one(*values):
    return {"type": "string", "enum": list(values)}


TEXT, NUMBER, WHOLE, FLAG = ({"type": t} for t in ("string", "number", "integer", "boolean"))
MAYBE = {"type": ["number", "null"]}
NODE = obj(id=TEXT, label=TEXT, detail=TEXT, col=WHOLE, row=WHOLE, shape=one(*SHAPES), tone=one(*TONES),
           icon=one(*ICONS))
EDGE = obj(id=TEXT, source=TEXT, target=TEXT, label=TEXT, dashed=FLAG, both=FLAG)
# New diagrams nest each link in the later of its two parts, so a part and its links arrive together.
LINK = obj(part=TEXT, direction=one("to", "from", "both"), label=TEXT, dashed=FLAG)
DRAWN = obj(**NODE["properties"], links=many(LINK))
GROUP = obj(id=TEXT, label=TEXT, nodes=many(TEXT))
CONTROL = obj(id=TEXT, label=TEXT, kind=one("slider", "choice"), min=NUMBER, max=NUMBER, step=NUMBER, value=NUMBER,
              options=many(TEXT))
BLOCKS = {
    "text": obj(type=one("text"), id=TEXT, heading=TEXT, body=TEXT),
    "table": obj(type=one("table"), id=TEXT, heading=TEXT, columns=many(TEXT), rows=many(many(TEXT))),
    "timeline": obj(type=one("timeline"), id=TEXT, heading=TEXT,
                    items=many(obj(when=TEXT, label=TEXT, detail=TEXT))),
    "chart": obj(type=one("chart"), id=TEXT, heading=TEXT, form=one("bar", "line", "area"), x_label=TEXT,
                 y_label=TEXT, unit=TEXT, illustrative=FLAG, categories=many(TEXT),
                 series=many(obj(name=TEXT, values=many(MAYBE))), note=TEXT),
    "diagram": obj(type=one("diagram"), id=TEXT, heading=TEXT, nodes=many(NODE), edges=many(EDGE),
                   groups=many(GROUP)),
    "custom": obj(type=one("custom"), id=TEXT, heading=TEXT, height=WHOLE, alt=TEXT, html=TEXT),
    "interactive": obj(type=one("interactive"), id=TEXT, heading=TEXT, height=WHOLE, alt=TEXT,
                       controls=many(CONTROL), program=TEXT),
}


def block_schema(interactive):
    drawn = BLOCKS | {"diagram": obj(type=one("diagram"), id=TEXT, heading=TEXT, nodes=many(DRAWN),
                                     groups=many(GROUP))}
    return {"anyOf": [v for k, v in drawn.items() if interactive or k != "interactive"]}


def create_schema(interactive):
    return obj(title=TEXT, blocks=many(block_schema(interactive)), summary=TEXT)


def edit_schema(interactive):
    named = lambda op, **fields: obj(op=one(op), **fields)
    return obj(edits=many({"anyOf": [
        named("put_node", block=TEXT, node=NODE), named("remove_node", block=TEXT, id=TEXT),
        named("put_edge", block=TEXT, edge=EDGE), named("remove_edge", block=TEXT, id=TEXT),
        named("put_group", block=TEXT, group=GROUP), named("remove_group", block=TEXT, id=TEXT),
        named("set_value", block=TEXT, series=TEXT, category=TEXT, value=MAYBE),
        named("replace_text", block=TEXT, old=TEXT, new=TEXT),
        named("put_block", block=block_schema(interactive)), named("remove_block", id=TEXT),
        named("set_title", title=TEXT), named("set_heading", block=TEXT, heading=TEXT), named("set_summary", summary=TEXT)]}))


# --- generated markup ------------------------------------------------------------

TAGS = set("""div span p h2 h3 h4 ul ol li strong em b i small br hr table thead tbody tr th td caption figure
 figcaption section header footer details summary svg g path rect circle ellipse line polyline polygon text tspan
 defs lineargradient radialgradient stop marker clippath title desc style""".split())
VOID = {"br", "hr"}
ATTRS = set("""class id style role lang dir viewbox width height x y x1 y1 x2 y2 cx cy r rx ry d points dx dy fill
 fill-opacity fill-rule stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray stroke-dashoffset
 stroke-opacity opacity transform text-anchor dominant-baseline alignment-baseline font-size font-weight font-family
 font-style letter-spacing offset stop-color stop-opacity gradientunits gradienttransform fx fy markerwidth
 markerheight refx refy orient markerunits marker-start marker-end marker-mid clip-path clippathunits
 preserveaspectratio colspan rowspan scope open vector-effect paint-order textlength xmlns""".split())
DANGER = re.compile(r"\\|@import|@font-face|expression\s*\(|javascript:|data:|behavior\s*:|-moz-binding|<|"
                    r"image-set|image\s*\(|src\s*\(|url\s*\((?!\s*['\"]?#[\w-]+['\"]?\s*\))", re.I)


class Markup(HTMLParser):
    """Rebuild allowed markup from parsed tokens. Reject anything outside the allowlist."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.open, self.count = [], [], 0

    def start(self, tag, attrs, closed):
        self.count += 1
        if tag not in TAGS:
            raise ValueError(f"<{tag}> is not allowed in custom markup")
        if self.count > 1500 or len(self.open) > 40:
            raise ValueError("custom markup is too large or deep")
        parts = [tag]
        for name, value in attrs:
            value = value or ""
            if name not in ATTRS and not re.fullmatch(r"aria-[a-z]+", name):
                raise ValueError(f"attribute {name} is not allowed in custom markup")
            if name == "xmlns":
                continue
            if DANGER.search(value):
                raise ValueError(f"unsafe value in {name}")
            parts.append(f'{name}="{escape(value)}"')
        if closed and tag not in VOID:
            self.out.append(f"<{' '.join(parts)}></{tag}>")
        else:
            self.out.append(f"<{' '.join(parts)}>")
            if tag not in VOID:
                self.open.append(tag)

    def handle_starttag(self, tag, attrs):
        self.start(tag, attrs, False)

    def handle_startendtag(self, tag, attrs):
        self.start(tag, attrs, True)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.open or self.open[-1] != tag:
            raise ValueError(f"unbalanced </{tag}> in custom markup")
        self.open.pop()
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if self.open and self.open[-1] == "style":
            if DANGER.search(data):
                raise ValueError("unsafe rule in style")
            self.out.append(data)
        else:
            self.out.append(escape(data, quote=False))

    def handle_comment(self, data):
        pass

    def handle_decl(self, decl):
        raise ValueError("document declarations are not allowed")

    handle_pi = unknown_decl = handle_decl


def clean_markup(html):
    if len(html) > 40_000:
        raise ValueError("custom markup is too long")
    parser = Markup()
    parser.feed(html)
    parser.close()
    if parser.open:
        raise ValueError(f"unclosed <{parser.open[-1]}> in custom markup")
    if not "".join(parser.out).strip():
        raise ValueError("custom markup is empty")
    return "".join(parser.out)


# --- validation --------------------------------------------------------------------

def short(value, limit, name, *, empty=False):
    if not isinstance(value, str) or len(value) > limit or not (empty or value.strip()):
        raise ValueError(f"{name} must contain 1 to {limit} characters")


def unique(items, name):
    keys = [i["id"] for i in items]
    for key in keys:
        if not KEY.fullmatch(key):
            raise ValueError(f"{name} id {key[:40]!r} must use lowercase letters, digits, - or _")
    if len(set(keys)) != len(keys):
        raise ValueError(f"duplicate {name} id")
    return set(keys)


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and abs(value) < 1e12


def numbers(text):
    found = set()
    for raw in re.findall(r"-?\d[\d,]*(?:\.\d+)?|-?\.\d+", text):
        try:
            found.add(float(raw.replace(",", "")))
        except ValueError:
            pass
    return found | {-n for n in found}


def check_chart(block, known):
    if not 1 <= len(block["categories"]) <= 60 or not 1 <= len(block["series"]) <= 6:
        raise ValueError("a chart needs 1 to 60 categories and 1 to 6 series")
    if len(set(block["categories"])) != len(block["categories"]):
        raise ValueError("chart categories must be unique")
    if len({s["name"] for s in block["series"]}) != len(block["series"]):
        raise ValueError("chart series names must be unique")
    for name in ("x_label", "y_label"):
        short(block[name], 60, name)
    for series in block["series"]:
        short(series["name"], 40, "series name")
        if len(series["values"]) != len(block["categories"]):
            raise ValueError(f"{series['name']} has {len(series['values'])} values for "
                             f"{len(block['categories'])} categories")
        values = [v for v in series["values"] if v is not None]
        if not values or not all(finite(v) for v in values):
            raise ValueError("chart values must be finite numbers")
        if known is not None and not block["illustrative"]:
            for value in values:
                if not any(math.isclose(value, k, abs_tol=1e-9) for k in known):
                    raise ValueError(f"{value:g} is not in the supplied facts. Use supplied values "
                                     "or mark the chart illustrative")


def reviewed(edges, topology):
    """Keep only links the reviewed map has, in its direction. An invented link is never shown."""
    links = {tuple(link[:2]) for link in topology["links"]}
    kept = []
    for edge in edges:
        pair = edge["source"], edge["target"]
        if pair not in links and pair[::-1] in links:
            edge = edge | {"source": pair[1], "target": pair[0]}
        elif pair not in links:
            continue
        kept.append(edge)
    return kept


def check_diagram(block, topology):
    nodes, edges, groups = block["nodes"], block["edges"], block["groups"]
    if not 1 <= len(nodes) <= 40 or len(edges) > 80 or len(groups) > 8:
        raise ValueError("a diagram allows 40 nodes, 80 edges and 8 groups")
    keys = unique(nodes, "node")
    unique(edges, "edge")
    unique(groups, "group")
    cells = {}
    for node in nodes:
        short(node["label"], 40, "node label")
        short(node["detail"], 160, "node detail", empty=True)
        if not (0 <= node["col"] <= 11 and 0 <= node["row"] <= 23):
            raise ValueError("node col must be 0 to 11 and row 0 to 23")
        cell = node["col"], node["row"]
        if cell in cells:
            raise ValueError(f"{node['id']} and {cells[cell]} share column {cell[0]}, row {cell[1]}")
        cells[cell] = node["id"]
    for edge in edges:
        short(edge["label"], 40, "edge label", empty=True)
        if edge["source"] not in keys or edge["target"] not in keys or edge["source"] == edge["target"]:
            raise ValueError(f"edge {edge['id']} must connect two existing nodes")
    for group in groups:
        short(group["label"], 40, "group label")
        if not group["nodes"] or not set(group["nodes"]) <= keys:
            raise ValueError(f"group {group['id']} lists an unknown node")
    if topology:
        if extra := keys - topology["nodes"].keys():
            raise ValueError(f"{sorted(extra)[0]} is not in the reviewed topology. "
                             f"Node ids must be from {', '.join(topology['nodes'])}")
        block["edges"] = reviewed(edges, topology)
        if len(nodes) > 1 and not block["edges"]:
            raise ValueError("none of the links are in the reviewed topology")


def check_controls(block):
    if not 1 <= len(block["controls"]) <= 5:
        raise ValueError("an interactive block needs 1 to 5 controls")
    unique(block["controls"], "control")
    for c in block["controls"]:
        short(c["label"], 40, "control label")
        if c["kind"] == "choice":
            if not 2 <= len(c["options"]) <= 8 or any(not o.strip() or len(o) > 30 for o in c["options"]):
                raise ValueError("a choice needs 2 to 8 short options")
            c.update(min=0, max=len(c["options"]) - 1, step=1)
        if not all(finite(c[k]) for k in ("min", "max", "step", "value")) or not (
                c["min"] <= c["value"] <= c["max"] and c["step"] > 0 and c["min"] < c["max"]):
            raise ValueError(f"control {c['id']} has an invalid range")
    if not 20 <= len(block["program"]) <= 12_000 or not re.search(r"function\s+draw\s*\(", block["program"]):
        raise ValueError("program must define function draw(inputs, width, height)")


def check_block(block, *, known=None, topology=None, interactive=False):
    kind = block.get("type")
    if kind not in BLOCKS or (kind == "interactive" and not interactive):
        raise ValueError("unsupported block type")
    if set(block) != set(BLOCKS[kind]["properties"]):
        raise ValueError(f"{kind} block has missing or extra fields")
    if not KEY.fullmatch(block["id"]):
        raise ValueError("block id must use lowercase letters, digits, - or _")
    short(block["heading"], 100, "heading", empty=True)
    if kind == "text":
        short(block["body"], 2000, "body")
    elif kind == "table":
        width = len(block["columns"])
        if not 1 <= width <= 8 or not 1 <= len(block["rows"]) <= 60 or any(len(r) != width for r in block["rows"]):
            raise ValueError("a table needs 1 to 8 columns, 1 to 60 rows and matching cells")
        for value in block["columns"] + [c for r in block["rows"] for c in r]:
            short(value, 200, "cell", empty=True)
    elif kind == "timeline":
        if not 1 <= len(block["items"]) <= 30:
            raise ValueError("a timeline needs 1 to 30 items")
        for item in block["items"]:
            short(item["when"], 40, "when")
            short(item["label"], 100, "label")
            short(item["detail"], 300, "detail", empty=True)
    elif kind == "chart":
        check_chart(block, known)
    elif kind == "diagram":
        check_diagram(block, topology)
    else:
        short(block["alt"], 800, "alt")
        if not 160 <= block["height"] <= 900:
            raise ValueError("height must be 160 to 900")
        if kind == "custom":
            block["html"] = clean_markup(block["html"])
        else:
            check_controls(block)
    return block


def expand(block):
    """Turn links nested in parts into the stored edges."""
    if block.get("type") != "diagram":
        return block
    nodes, edges = [], list(block.get("edges", []))
    used = {e["id"] for e in edges}
    for node in block.get("nodes", []):
        nodes.append({k: v for k, v in node.items() if k != "links"})
        for link in node.get("links", []):
            if set(LINK["properties"]) - link.keys() or "id" not in node:
                continue  # Still arriving. A finished answer always has every field.
            ends = (link["part"], node["id"]) if link["direction"] == "from" else (node["id"], link["part"])
            key = base = f"{ends[0]}-{ends[1]}"[:36]
            count = 2
            while key in used:
                key, count = f"{base}-{count}", count + 1
            used.add(key)
            edges.append({"id": key, "source": ends[0], "target": ends[1], "label": link["label"],
                          "dashed": link["dashed"], "both": link["direction"] == "both"})
    return block | {"nodes": nodes, "edges": edges}


def check(spec, **limits):
    short(spec["title"], 80, "title")
    short(spec["summary"], 800, "summary")
    if not 1 <= len(spec["blocks"]) <= MAX_BLOCKS:
        raise ValueError(f"use 1 to {MAX_BLOCKS} blocks")
    spec["blocks"] = [check_block(expand(block), **limits) for block in spec["blocks"]]
    unique(spec["blocks"], "block")
    if len(json.dumps(spec)) > MAX_BYTES:
        raise ValueError("the visual is too large")
    return spec


def digest(spec):
    return sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()


# --- answers that are still arriving ------------------------------------------------

GAP = re.compile(r"[\s,:]*")
SCALAR = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null")
NOTHING = object()


def arriving(text):
    """Read unfinished JSON. Strings and numbers count only once they are complete."""
    def value(at):
        at = GAP.match(text, at).end()
        if at >= len(text):
            return NOTHING, at, False
        if text[at] == '"':
            try:
                return *json.decoder.scanstring(text, at + 1), True
            except ValueError:
                return NOTHING, at, False
        if text[at] not in "{[":
            found = SCALAR.match(text, at)
            if not found or found.end() == len(text):
                return NOTHING, at, False
            return json.loads(found[0]), found.end(), True
        keyed, at = text[at] == "{", at + 1
        out = {} if keyed else []
        while True:
            at = GAP.match(text, at).end()
            if at < len(text) and text[at] in "}]":
                return out, at + 1, True
            key = None
            if keyed:
                key, at, done = value(at)
                if not done:
                    return out, at, False
            item, at, done = value(at)
            if item is not NOTHING:
                if keyed:
                    out[key] = item
                else:
                    out.append(item)
            if not done:
                return out, at, False

    found = value(0)[0]
    return found if isinstance(found, dict) else {}


def sketch(block, *, known=None, topology=None, interactive=False):
    """The part of an arriving block that can be shown now, or None."""
    kind = block.get("type")
    if kind not in BLOCKS or not KEY.fullmatch(str(block.get("id", ""))) or len(str(block.get("heading", ""))) > 100:
        return None
    block = expand({"heading": ""} | block)
    try:
        return check_block(copy.deepcopy(block), known=known, topology=topology, interactive=interactive)
    except (ValueError, KeyError, TypeError):
        pass
    base = {"type": kind, "id": block["id"], "heading": block["heading"]}
    if kind == "diagram":
        return base | tidy(block, topology)
    if kind in ("custom", "interactive"):
        return base | {"type": "pending"}
    draft = {k: "" for k in BLOCKS[kind]["properties"]} | block
    if kind == "chart":
        size = len(block.get("categories", []))
        draft |= {"illustrative": block.get("illustrative", False), "series": [
            s | {"values": (s["values"] + [None] * size)[:size]} for s in block.get("series", []) if s.get("values")]}
    elif kind == "table":
        draft["rows"] = [r for r in block.get("rows", []) if len(r) == len(block["columns"])]
    elif kind == "timeline":
        draft["items"] = [i for i in block.get("items", []) if len(i) == 3]
    try:
        return check_block(draft, known=known, interactive=interactive)
    except (ValueError, KeyError, TypeError):
        return None


def tidy(block, topology=None):
    """Complete parts of a diagram, with links and groups whose parts are already there."""
    nodes, seen = [], set()
    for node in block.get("nodes", []):
        if (NODE["properties"].keys() <= node.keys() and node["id"] not in seen and len(node["label"]) <= 40
                and 0 <= node["col"] <= 11 and 0 <= node["row"] <= 23
                and (not topology or node["id"] in topology["nodes"])):
            nodes.append(node)
            seen.add(node["id"])
    edges = [e for e in block.get("edges", []) if EDGE["properties"].keys() <= e.keys()
             and {e["source"], e["target"]} <= seen and e["source"] != e["target"]]
    if topology:
        edges = reviewed(edges, topology)
    groups = [g | {"nodes": inside} for g in block.get("groups", []) if g.get("label")
              and (inside := [n for n in g.get("nodes", []) if n in seen])]
    return {"nodes": nodes[:40], "edges": edges[:80], "groups": groups[:8]}


def preview(text, current=None, **limits):
    """What to show while an answer arrives, as a title and blocks."""
    answer = arriving(text)
    if not current:
        blocks = [b for b in (sketch(b, **limits) for b in answer.get("blocks", [])[:MAX_BLOCKS]) if b]
        return {"title": str(answer.get("title", ""))[:80], "blocks": blocks}
    shown = copy.deepcopy(current)
    for edit in answer.get("edits", [])[:60]:
        try:
            if edit.get("op") == "put_block":
                if block := sketch(edit["block"], **limits):
                    place(shown["blocks"], block)
            else:
                shown = apply(shown, [edit])
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # Not complete yet, or it will be rejected with the finished answer.
    before = {b["id"]: b for b in current["blocks"]}
    blocks = []
    for block in shown["blocks"]:
        old = before.get(block["id"])
        if block["type"] == "diagram":
            block = block | tidy(block)
        elif block != old and block["type"] != "pending":
            # Changed content is checked like new content. Until it passes, the last version stays.
            block = sketch(block, **limits)
            block = old if old and (not block or block["type"] == "pending") else block
        if block:
            blocks.append(block)
    return {"title": shown["title"], "blocks": blocks}


# --- edits -------------------------------------------------------------------------

def place(items, item):
    for i, old in enumerate(items):
        if old["id"] == item["id"]:
            items[i] = item
            return
    items.append(item)


def drop(items, key):
    """Removing something already gone is fine. Removing a part also removes its links and empty groups."""
    items[:] = [i for i in items if i["id"] != key]


def apply(spec, edits):
    """Apply named edits to a copy. Everything not named stays identical."""
    if not 1 <= len(edits) <= 60:
        raise ValueError("return 1 to 60 edits")
    new = copy.deepcopy(spec)

    def block(key, kind=None):
        found = next((b for b in new["blocks"] if b["id"] == key), None)
        if not found or (kind and found["type"] != kind):
            raise ValueError(f"no {kind or 'block'} called {key}")
        return found

    for edit in edits:
        op = edit["op"]
        if op == "set_title":
            new["title"] = edit["title"]
        elif op == "set_heading":
            block(edit["block"])["heading"] = edit["heading"]
        elif op == "set_summary":
            new["summary"] = edit["summary"]
        elif op == "put_block":
            place(new["blocks"], expand(edit["block"]))
        elif op == "remove_block":
            drop(new["blocks"], edit["id"])
        elif op in ("put_node", "put_edge", "put_group"):
            kind = op[4:]
            place(block(edit["block"], "diagram")[kind + "s"], edit[kind])
        elif op == "remove_node":
            target = block(edit["block"], "diagram")
            drop(target["nodes"], edit["id"])
            target["edges"] = [e for e in target["edges"] if edit["id"] not in (e["source"], e["target"])]
            for group in target["groups"]:
                group["nodes"] = [n for n in group["nodes"] if n != edit["id"]]
            target["groups"] = [g for g in target["groups"] if g["nodes"]]
        elif op in ("remove_edge", "remove_group"):
            drop(block(edit["block"], "diagram")[op[7:] + "s"], edit["id"])
        elif op == "set_value":
            target = block(edit["block"], "chart")
            series = next((s for s in target["series"] if s["name"] == edit["series"]), None)
            if not series or edit["category"] not in target["categories"]:
                raise ValueError("no matching chart value")
            series["values"][target["categories"].index(edit["category"])] = edit["value"]
        elif op == "replace_text":
            target = block(edit["block"])
            field = {"custom": "html", "interactive": "program", "text": "body"}.get(target["type"])
            if not field:
                raise ValueError(f"replace_text works only in custom, interactive and text blocks. {edit['block']} is a "
                                 f"{target['type']}, so change it with the put and set edits")
            if not edit["old"] or target[field].count(edit["old"]) != 1:
                raise ValueError("replace_text needs old to match exactly once")
            target[field] = target[field].replace(edit["old"], edit["new"])
        else:
            raise ValueError("unknown edit")
    return new


def changes(old, new):
    """Describe the real difference between two revisions."""
    notes = []
    if old["title"] != new["title"]:
        notes.append(f"Title is now {new['title']}")
    before = {b["id"]: b for b in old["blocks"]}
    after = {b["id"]: b for b in new["blocks"]}
    name = lambda b: b["heading"] or b["type"]
    notes += [f"Removed {name(b)}" for k, b in before.items() if k not in after]
    for key, block in after.items():
        prior = before.get(key)
        if not prior:
            notes.append(f"Added {name(block)}")
        elif prior != block and prior["type"] == block["type"] == "diagram":
            a, b = ({n["id"]: n for n in x["nodes"]} for x in (prior, block))
            notes += [f"Removed {n['label']}" for k, n in a.items() if k not in b]
            for node, item in b.items():
                was = a.get(node)
                if not was:
                    notes.append(f"Added {item['label']}")
                    continue
                if (was["col"], was["row"]) != (item["col"], item["row"]):
                    notes.append(f"Moved {item['label']}")
                if was["label"] != item["label"]:
                    notes.append(f"Renamed {was['label']} to {item['label']}")
                if any(was[f] != item[f] for f in ("detail", "shape", "tone", "icon")):
                    notes.append(f"Restyled {item['label']}")
            a, b = ({e["id"]: e for e in x["edges"]} for x in (prior, block))
            label = lambda e: f"{e['source']} to {e['target']}"
            notes += [f"Removed link {label(e)}" for k, e in a.items() if k not in b]
            notes += [f"Added link {label(e)}" for k, e in b.items() if k not in a]
            notes += [f"Changed link {label(e)}" for k, e in b.items() if k in a and a[k] != e]
            if prior["groups"] != block["groups"]:
                notes.append("Changed grouping")
            if prior["heading"] != block["heading"]:
                notes.append("Changed heading")
        elif prior != block and prior["type"] == block["type"] == "chart" and prior["categories"] == block["categories"]:
            for series in block["series"]:
                was = next((s for s in prior["series"] if s["name"] == series["name"]), None)
                for cat, x, y in zip(block["categories"], (was or {"values": []})["values"], series["values"]):
                    if x != y:
                        notes.append(f"{series['name']}, {cat} is now {y:g}" if y is not None else f"Cleared {cat}")
            if {k: v for k, v in prior.items() if k != "series"} != {k: v for k, v in block.items() if k != "series"}:
                notes.append(f"Updated {name(block)}")
        elif prior != block:
            notes.append(f"Updated {name(block)}")
    if [k for k in before if k in after] != [k for k in after if k in before]:
        notes.append("Reordered sections")
    if not notes and old["summary"] != new["summary"]:
        notes.append("Updated the description")
    return notes[:20]
