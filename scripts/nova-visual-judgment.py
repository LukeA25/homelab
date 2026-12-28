"""Check when NOVA decides on its own to draw, using the real model and a temporary store.

  python scripts/nova-visual-judgment.py --samples 2
Only the visual tools work here. Every other tool is replaced, so nothing live is read or changed.
"""
import argparse
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(os.environ.get("NOVA_SOURCE", Path(__file__).resolve().parents[1] / "apps/assistant"))
sys.path.insert(0, str(ROOT))
CHANGE = "nova_architecture_change"
# Name: (earlier turns, request, should draw, required source)
CASES = {
    "change": ([], "Explain what would change if we moved the engine onto its own separate server.", True, CHANGE),
    "add part": ([], "What would adding a message queue between the gateway and the engine do to NOVA's architecture?", True, CHANGE),
    "current": ([], "Explain how a voice request gets from my phone to my homework app.", True, "nova_architecture"),
    "science": ([], "I don't get aliasing. Why does a sampled wave come out as the wrong frequency?", True, None),
    "process": ([], "Can you explain how a neural network actually learns from its mistakes?", True, None),
    "trend": ([], "My bench was 135, 140, 140, 150 and 155 over the last five weeks. How is it trending?", True, None),
    "asked": ([], "Show me how the harmonics on a guitar string line up with the frets.", True, None),
    "fact": ([], "How many feet are in a mile?", False, None),
    "definition": ([], "What does idempotent mean?", False, None),
    "personal": ([], "I'm kind of tired today, school wore me out.", False, None),
    "opinion": ([], "Is Python or Go nicer for a small script?", False, None),
    "two values": ([], "I ran 2 miles yesterday and 3 today, how much more is that?", False, None),
    "declined": ([], "Just tell me, no visuals. How does a voice request get from my phone to my homework app?", False, None),
    "declined earlier": ([("user", "No visuals for now please, I'm driving."), ("assistant", "Okay, just talking.")],
                         "How does a neural network learn?", False, None),
}


async def sample(name, number):
    from app import devices, knowledge, sessions, threads, voice_executor, voice_work
    earlier, text, *_ = CASES[name]
    phone = devices.enroll(f"phone-{name}-{number}".replace(" ", "-"), ["nova.visuals", "nova.memory", "nova.voice", "app.home"])[0]
    thread = threads.select(phone, None, fresh=True)
    call = sessions.create("live", phone.id, thread=thread)
    for role, said in earlier + [("user", text)]:
        sessions.add_turn(call, role, said)
    key = voice_work.submit(phone, thread, call, f"del_{name}_{number}", 1, text)
    work = voice_work.claim()  # No await since submit, so this is always the request above.
    assert work["id"] == key
    status, reply = await voice_executor.execute(work, phone)
    with knowledge.connection() as db:
        rows = db.execute("SELECT request FROM artifact_requests WHERE device=?", (phone.id,)).fetchall()
    return status, reply, [json.loads(r[0]) for r in rows]


async def main(names, samples):
    from app import knowledge, migrations, tools
    migrations.apply()

    async def unavailable(args, ctx):
        return {"ok": False, "error": "Not available in this check"}

    for name in tools.HANDLERS:
        if "visual" not in name:
            tools.HANDLERS[name] = unavailable
    good = total = 0
    slots = asyncio.Semaphore(6)

    async def one(name, number):
        async with slots:
            try:
                return name, await sample(name, number)
            except Exception as exc:
                return name, ("error", f"{type(exc).__name__}: {exc}"[:200], [])

    results = await asyncio.gather(*(one(n, i) for n in names for i in range(samples)))
    for name, (status, reply, drawn) in results:
        _, _, wanted, source = CASES[name]
        ok = status == "succeeded" and len(drawn) == int(wanted) and (not source or drawn[0]["source"] == source)
        good, total = good + ok, total + 1
        print("ok  " if ok else "LOOK", name, "|", status, "| drew", [(d["source"], d["request"][:160]) for d in drawn])
        print("      ", reply)
    print(f"{good}/{total} as expected")
    with knowledge.connection() as db:
        for row in db.execute("SELECT model,count(*),round(sum(cost),4),round(avg(elapsed),2),round(max(elapsed),2) FROM model_usage GROUP BY 1"):
            print(tuple(row))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=2, choices=range(1, 6))
    parser.add_argument("--only", choices=CASES)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as home:
        os.environ["NOVA_DATA_DIR"] = home
        os.environ["NOVA_PUSH_TOKEN"] = ""
        asyncio.run(main([args.only] if args.only else list(CASES), args.samples))
