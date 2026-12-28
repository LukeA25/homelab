"""Score check-in decisions on synthetic days with the real planning model.

Run inside the assistant environment. Each sample uses its own temporary data directory.
Production stores, app adapters and Notify are never reachable from here.
  python scripts/nova-simulate.py --samples 3 --output review.json
Fill in the empty rating and comment fields by hand to keep a human judgement.
"""
import argparse
import asyncio
import json
import multiprocessing
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(os.environ.get("NOVA_SOURCE", Path(__file__).resolve().parents[1] / "apps/assistant"))
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]


def sample(name):
    with tempfile.TemporaryDirectory() as home:
        os.environ["NOVA_DATA_DIR"] = home
        os.environ["NOVA_PUSH_TOKEN"] = ""
        from app import config, knowledge
        config.settings.cache_clear()
        import simulation
        start = time.monotonic()
        try:
            result = asyncio.run(simulation.evaluate(name))
        except Exception as exc:
            result = {"scenario": name, "ok": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        result["seconds"] = round(time.monotonic() - start, 2)
        with knowledge.connection() as db:
            calls, tokens_in, tokens_out, cost = db.execute(
                "SELECT count(*),sum(input),sum(output),sum(cost) FROM model_usage").fetchone()
        return result | {"calls": calls, "input_tokens": tokens_in, "output_tokens": tokens_out, "usd": cost,
                         "rating": None, "comment": ""}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=2, choices=range(1, 11))
    parser.add_argument("--only", help="Part of a scenario name")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    import simulation
    names = [n for n in simulation.SCENARIOS if not args.only or args.only in n]
    with multiprocessing.get_context("spawn").Pool(4, maxtasksperchild=4) as pool:
        results = pool.map(sample, [n for n in names for _ in range(args.samples)], chunksize=1)
    for name in names:
        rows = [r for r in results if r["scenario"] == name]
        shown = [r.get("decision", {}).get("action") or r["error"] for r in rows]
        print(("ok  " if all(r["ok"] for r in rows) else "LOOK"), name, shown)
        for r in {json.dumps(r.get("decision", {}).get("body", "")): r for r in rows if r.get("decision")}.values():
            d = r["decision"]
            print("      ", d["reason"], "|", d["title"], "|", d["body"], "|", d["rationale"], "|", d["at"] or "")
    times = sorted(r["seconds"] for r in results)
    print(f"{sum(r['ok'] for r in results)}/{len(results)} acceptable, median {statistics.median(times)} s, "
          f"max {times[-1]} s, {sum(r['calls'] or 0 for r in results)} calls, "
          f"${sum(r['usd'] or 0 for r in results):.4f}")
    if args.output:
        args.output.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
