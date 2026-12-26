"""Isolated 20-turn gateway timing probe, run as a standalone process.

Uses no API, audio or real adapters. Reports the local floor with the last
transcript fragment arriving at the same time as client delegation.
"""

import asyncio
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/assistant"))
with tempfile.TemporaryDirectory() as path:
    os.environ["NOVA_DATA_DIR"] = path
    from app import devices, jobs, live, live_delegation, migrations, tools, voice_work

    migrations.apply()
    phone, _ = devices.enroll("demo", ["nova.voice", "nova.memory", "home.lights"])

    async def main():
        accepted = []
        elapsed = []
        injected = []
        effects = []

        async def light(args, ctx):
            effects.append(time.monotonic())
            return dict(available=True, lights_on=2, lights_total=2)

        async def send(raw):
            pass

        tools.HANDLERS.clear()
        tools.HANDLERS.update(set_room_lights=light)
        worker = asyncio.create_task(voice_work.supervisor())
        try:
            for i in range(20):
                session = live.LiveSession("test" + str(i), "live", phone)
                session.thread = "test" + str(i)
                session.ws = SimpleNamespace(send=send)
                session.delegations = live_delegation.Delegations(session)
                ticker = asyncio.create_task(session._tick())
                await asyncio.sleep((i % 5) * 0.04)
                wall = time.time()
                start = time.monotonic()
                await session.handle(
                    dict(
                        type="session.input_transcript.delta",
                        delta="Turn on the bedroom lights",
                        start_ms=10,
                        end_ms=400,
                    )
                )
                await session.handle(
                    dict(
                        type="session.delegation.created",
                        offset_ms=400,
                        delegation=dict(id="test", target="client"),
                    )
                )
                async with asyncio.timeout(4):
                    while not session.delegations.injected:
                        await asyncio.sleep(0.005)
                with jobs.transaction(False) as db:
                    row = db.execute(
                        "select created,updated from jobs where id=?",
                        (next(iter(session.delegations.injected.values())),),
                    ).fetchone()
                accepted.append(1000 * (row["created"] - wall))
                elapsed.append(1000 * (effects[-1] - start))
                injected.append(1000 * (time.time() - row["updated"]))
                ticker.cancel()
                await asyncio.gather(ticker, return_exceptions=True)
            assert len(effects) == 20
            print("stage samples median_ms p95_ms")
            for name, values in [
                ("accept", accepted),
                ("dispatch", elapsed),
                ("inject", injected),
            ]:
                print(
                    name,
                    len(values),
                    round(statistics.median(values)),
                    round(sorted(values)[18]),
                )
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    asyncio.run(main())
