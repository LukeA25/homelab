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
OLD, NOW = "Load balancer basics", "Monolithic web app"  # Saved in an earlier conversation, and on screen now.
# Cases that start with a visual on screen: request and the tool that should run, None for words only, or
# "optional" when a small edit of the current visual is also fine.
FOLLOW = {
    "extend": ("Okay, so what would it look like if we added a load balancer and two copies of the server?", "revise_visual"),
    "go deeper": ("And where would a cache fit into this?", "revise_visual"),
    "change": ("Make the database blue.", "revise_visual"),
    "correct": ("Wait, the front end should be its own server, not part of the monolith.", "revise_visual"),
    "reopen": ("I closed it by accident. Can you pull that visual back up?", "show_visual"),
    "earlier chat": ("Can you pull up the load balancer visual from our last conversation?", "show_visual"),
    "new subject": ("Different topic. Explain how a guitar string makes harmonics.", "create_visual"),
    "small talk": ("Cool, that makes sense.", None),
    "clarify": ("So the browser is just Chrome or Safari?", "optional"),
}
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


def saved(phone, thread, title, labels):
    from app import artifacts
    nodes = [dict(id=k, label=v, detail="", col=0, row=i, shape="box", tone="mint", icon="none")
             for i, (k, v) in enumerate(labels.items())]
    keys = list(labels)
    edges = [dict(id=f"{a}-{b}", source=a, target=b, label="", dashed=False, both=False) for a, b in zip(keys, keys[1:])]
    made = artifacts.submit(phone, thread, title)
    from app import jobs, knowledge
    with knowledge.connection(write=True) as db:
        db.execute("UPDATE artifact_requests SET fence='saved' WHERE job=?", (made["job"],))
        work = dict(db.execute("SELECT * FROM artifact_requests WHERE job=?", (made["job"],)).fetchone())
    artifacts.publish(work, dict(title=title, summary=title, blocks=[
        dict(type="diagram", id="map", heading="", nodes=nodes, edges=edges, groups=[])]), [], [])
    with jobs.transaction() as db:
        jobs.change(db, made["job"], "running")
        jobs.change(db, made["job"], "succeeded")
    return made["artifact"]


async def follow(name, number):
    from app import artifacts, devices, sessions, threads, voice_executor, voice_work
    text, _ = FOLLOW[name]
    phone = devices.enroll(f"follow-{name}-{number}".replace(" ", "-"), ["nova.visuals", "nova.memory", "nova.voice", "app.home"])[0]
    thread = threads.select(phone, None, fresh=True)
    call = sessions.create("live", phone.id, thread=thread)
    old = saved(phone, None, OLD, {"browser": "Browser", "lb": "Load balancer", "a": "Server A", "db": "Database"})
    now = saved(phone, thread, NOW, {"browser": "Browser", "app": "Monolith server", "db": "Database"})
    artifacts.viewed(phone, now)
    for role, said in (("user", "Draw a basic monolith setup."), ("assistant", "The browser talks to one server holding the "
                       "front end and back end, and that server uses a database."), ("user", text)):
        sessions.add_turn(call, role, said)
    voice_work.submit(phone, thread, call, f"del_{name}_{number}", 1, text)
    status, reply = await voice_executor.execute(voice_work.claim(), phone)
    from app import jobs, knowledge
    with jobs.transaction(False) as db:
        used = [r[0] for r in db.execute("SELECT tool FROM voice_steps s JOIN jobs j ON j.id=s.job WHERE j.device=?", (phone.id,))]
    with knowledge.connection() as db:
        asked = [(r[0], json.loads(r[1])["request"][:200]) for r in db.execute(
            "SELECT artifact,request FROM artifact_requests WHERE device=? AND fence IS NOT 'done'", (phone.id,))]
    opened = (artifacts.opened(phone) or {}).get("id")
    target = {"revise_visual": lambda: len(asked) == 1 and asked[0][0] == now, "create_visual": lambda: len(asked) == 1 and
              asked[0][0] not in (old, now), "show_visual": lambda: not asked and opened == (old if name == "earlier chat" else now),
              "optional": lambda: not opened and all(a[0] == now for a in asked) and len(asked) < 2,
              None: lambda: not asked and not opened}[FOLLOW[name][1]]
    return status == "succeeded" and target(), status, used, asked, reply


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


async def main(names, follows, samples):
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
    async def two(name, number):
        async with slots:
            try:
                return name, await follow(name, number)
            except Exception as exc:
                return name, (False, "error", [], [], f"{type(exc).__name__}: {exc}"[:300])

    for name, (ok, status, used, asked, reply) in await asyncio.gather(*(two(n, i) for n in follows for i in range(samples))):
        good, total = good + ok, total + 1
        print("ok  " if ok else "LOOK", name, "|", status, "| used", used, [a[1] for a in asked])
        print("      ", reply)
    print(f"{good}/{total} as expected")
    with knowledge.connection() as db:
        for row in db.execute("SELECT model,count(*),round(sum(cost),4),round(avg(elapsed),2),round(max(elapsed),2) FROM model_usage GROUP BY 1"):
            print(tuple(row))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=2, choices=range(1, 6))
    parser.add_argument("--only", choices=[*CASES, *FOLLOW])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as home:
        os.environ["NOVA_DATA_DIR"] = home
        os.environ["NOVA_PUSH_TOKEN"] = ""
        pick = lambda group: [n for n in group if args.only in (None, n)]
        asyncio.run(main(pick(CASES), pick(FOLLOW), args.samples))
