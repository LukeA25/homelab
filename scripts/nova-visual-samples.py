"""Draw sample visuals with the real model in a temporary store and save them for review.

  python scripts/nova-visual-samples.py --output samples.json
Reports time to the first visible part, live states, total time and cost. Nothing live is read or changed.
"""
import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(os.environ.get("NOVA_SOURCE", Path(__file__).resolve().parents[1] / "apps/assistant"))
sys.path.insert(0, str(ROOT))
CASES = {
    "architecture": (dict(request="Diagram how a voice request travels through NOVA, from my phone to the model, "
                          "tools and saved data and back.", source="nova_architecture"),
                     "Move Engine one row down."),
    "chart": (dict(request="Chart my bench press progress by week.",
                   facts="Week 1 135 lb, week 2 140 lb, week 3 140 lb, week 4 150 lb, week 5 155 lb"),
              "Week 4 was actually 145."),
    "teach": (dict(request="Teach me how a neural network learns. Show the network and how error falls with training."),
              "Rename the first layer to Pixels."),
    "mechanism": (dict(request="Draw how a guitar string's harmonics divide the string at the 12th, 7th and 5th frets. "
                               "I want it to look like the actual string and frets."),
                  "Make the 7th fret harmonic amber."),
    "change": (dict(request="Show what changes in NOVA if a message queue is added between the gateway and the engine.",
                    source="nova_architecture_change"), None),
    "monolith": (dict(request="Draw a simple monolith web app: the user's browser, one server with front end and back end "
                              "together, and a database."),
                 "Teach what a load balancer does: browser to load balancer to two identical monolith copies to one shared "
                 "database."),
    "flow": (dict(request="Diagram coffee brewing with parts named Beans, Grinder, Brewer and Cup, in that order."), None),
    "loop": (dict(request="Diagram how a neural network learns, with parts named Input, Hidden, Prediction, Loss and "
                          "Weight update. Show the forward pass and the learning step."), None),
    "interactive": (dict(request="Show how sample rate affects a sampled sine wave, with a slider I can drag, so I can "
                                 "see aliasing."), None),
}


async def main(names, revise):
    from app import artifacts, devices, knowledge, migrations
    migrations.apply()
    phone = devices.enroll("phone", ["nova.visuals", "app.home"])[0]
    out = {}

    async def draw(name, submit):
        begun = time.monotonic()
        key = submit()["artifact"]
        first, states = None, []
        while True:
            try:
                shown = artifacts.view(phone, key)
            except LookupError:
                return key, None, round(time.monotonic() - begun, 1), first, states
            blocks = shown.get("building", {}).get("blocks")
            if blocks and any(b["type"] != "diagram" or b["nodes"] for b in blocks) and (not states or states[-1][1] != blocks):
                first = first or round(time.monotonic() - begun, 1)
                states.append((round(time.monotonic() - begun, 2), blocks))
            if "building" not in shown:
                return key, shown, round(time.monotonic() - begun, 1), first, states
            await asyncio.sleep(0.1)

    worker = asyncio.create_task(artifacts.supervisor())

    async def case(name):
        request, change = CASES[name]
        key, shown, seconds, first, states = await draw(name, lambda: artifacts.submit(phone, None, **request))
        out[name] = {"first": shown and shown["spec"], "seconds": seconds, "first_part": first, "states": states}
        if shown and change and revise:
            _, after, again, soon, steps = await draw(name, lambda: artifacts.submit(phone, None, change, artifact=key, base=1))
            if after and after["revision"] == 2:
                out[name] |= {"second": after["spec"], "changes": after["history"][-1]["changes"], "edit_seconds": again, "edit_first": soon,
                              "edit_states": steps}
            else:
                out[name] |= {"changes": ["EDIT FAILED"], "edit_seconds": again}

    await asyncio.gather(*(case(n) for n in names))
    worker.cancel()
    for name, item in out.items():
        spec = item["first"]
        print(name, "drawn" if spec else "FAILED", item["seconds"], "s, first part", item["first_part"], "s,", len(item["states"]), "live states |",
              spec and [b["type"] for b in spec["blocks"]], "| edit", item.get("edit_seconds"), "first", item.get("edit_first"),
              len(item.get("edit_states", [])), "live states", item.get("changes"))
    for name, order in {"flow": ["beans", "grinder", "brewer", "cup"], "loop": ["input", "hidden", "prediction", "loss"],
                        "monolith": ["browser", "server", "database"]}.items():
        spec = out.get(name, {}).get("first")
        if spec:
            block = next(b for b in spec["blocks"] if b["type"] == "diagram")
            find = lambda word: next((n["id"] for n in block["nodes"] if word in (n["id"] + n["label"]).lower().replace("app", "server")), word)
            pairs = {(e["source"], e["target"]) for e in block["edges"]}
            ways = [(find(a), find(b)) for a, b in zip(order, order[1:])]
            print(name, "arrows", "ok" if all(w in pairs for w in ways) else f"LOOK {sorted(pairs)}")
    with knowledge.connection() as db:
        for row in db.execute("SELECT model,count(*),sum(input),sum(output),sum(cost),max(elapsed) FROM model_usage GROUP BY model"):
            print(tuple(row))
    return out


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO, format="%(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only")
    parser.add_argument("--no-edits", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as home:
        os.environ["NOVA_DATA_DIR"] = home
        result = asyncio.run(main([n for n in CASES if not args.only or n in args.only.split(",")], not args.no_edits))
    if args.output:
        args.output.write_text(json.dumps(result, indent=1))
