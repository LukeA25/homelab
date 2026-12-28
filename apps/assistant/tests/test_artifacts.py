import asyncio
import copy
import json
import time

import pytest

from app import artifacts, devices, jobs, knowledge, threads, visual_spec


@pytest.fixture
def phone():
    from app import migrations
    migrations.apply()
    artifacts._viewed.clear()
    artifacts._opened.clear()
    return devices.enroll("phone", ["nova.visuals", "app.home", "planning.read"])[0]


def node(key, col, row, **extra):
    return dict(id=key, label=key.title(), detail="", col=col, row=row, shape="box", tone="mint", icon="none") | extra


def edge(source, target, **extra):
    return dict(id=f"{source}-{target}", source=source, target=target, label="", dashed=False, both=False) | extra


def diagram(*nodes, edges=(), groups=()):
    return dict(type="diagram", id="map", heading="Map", nodes=list(nodes), edges=list(edges), groups=list(groups))


def chart(*values, illustrative=False):
    return dict(type="chart", id="lift", heading="Bench", form="line", x_label="Week", y_label="Weight", unit="lb",
                categories=[str(i + 1) for i in range(len(values))], illustrative=illustrative, note="",
                series=[dict(name="Bench", values=list(values))])


def spec(*blocks):
    return dict(title="Example", summary="A plain description", blocks=list(blocks))


def answering(*answers):
    queue = list(answers)
    calls = []

    async def provider(prompt, content, schema, *, strong=False, on_text=None, effort=None):
        calls.append(dict(prompt=prompt, content=content, strong=strong, effort=effort))
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if callable(answer):
            answer = await answer(on_text)
        return copy.deepcopy(answer)

    provider.calls = calls
    return provider


async def draw(phone, *answers, request="Draw it", **options):
    made = artifacts.submit(phone, None, request, **options)
    provider = answering(*answers)
    state = await artifacts.run(artifacts.claim(), provider)
    return made, state, provider


def status(key):
    with jobs.transaction(False) as db:
        return dict(db.execute("SELECT status,reason,cancelable FROM jobs WHERE id=?", (key,)).fetchone())


BASE = spec(diagram(node("phone", 0, 0), node("engine", 1, 1), node("data", 1, 2), edges=[edge("phone", "engine")]),
            chart(135, 140))


@pytest.mark.asyncio
async def test_one_edit_leaves_everything_else_identical(phone):
    made, state, _ = await draw(phone, BASE, facts="135 140")
    assert state == "succeeded"
    moved = node("engine", 0, 1)
    _, state, provider = await draw(phone, {"edits": [dict(op="put_node", block="map", node=moved)]},
                                    request="Move Engine left", artifact=made["artifact"], base=1)
    assert state == "succeeded" and "current_visual" in provider.calls[0]["content"]
    now, before = artifacts.view(phone, made["artifact"]), artifacts.view(phone, made["artifact"], 1)
    assert now["revision"] == 2 and now["history"][-1]["changes"] == ["Moved Engine"]
    expected = copy.deepcopy(before["spec"])
    expected["blocks"][0]["nodes"][1] = moved
    assert now["spec"] == expected and before["spec"] == BASE


@pytest.mark.asyncio
async def test_failed_edit_keeps_the_last_version(phone):
    made, _, _ = await draw(phone, BASE, facts="135 140")
    bad = {"edits": [dict(op="put_node", block="map", node=node("engine", 0, 0))]}
    _, state, provider = await draw(phone, bad, bad, bad, request="Move it", artifact=made["artifact"], base=1)
    assert state == "failed" and [c["strong"] for c in provider.calls] == [False, False, True]
    assert "share column 0, row 0" in provider.calls[1]["content"]
    shown = artifacts.view(phone, made["artifact"])
    assert shown["revision"] == 1 and "building" not in shown and shown["spec"] == BASE


@pytest.mark.asyncio
async def test_edits_need_the_current_revision_and_queue_in_order(phone):
    made, _, _ = await draw(phone, BASE, facts="135 140")
    with pytest.raises(ValueError, match="latest revision is 1"):
        artifacts.submit(phone, None, "x", artifact=made["artifact"], base=2)
    # Two edits spoken in a row share a visible revision and run one after the other.
    first = artifacts.submit(phone, None, "Title A", artifact=made["artifact"], base=1)
    second = artifacts.submit(phone, None, "Remove data", artifact=made["artifact"], base=1)
    work = artifacts.claim()
    assert work["job"] == first["job"] and artifacts.claim() is None
    assert await artifacts.run(work, answering({"edits": [dict(op="set_title", title="A")]})) == "succeeded"
    work = artifacts.claim()
    assert work["job"] == second["job"]
    assert await artifacts.run(work, answering({"edits": [dict(op="remove_node", block="map", id="data")]})) == "succeeded"
    shown = artifacts.view(phone, made["artifact"])
    assert shown["revision"] == 3 and shown["title"] == "A"
    assert [n["id"] for n in shown["spec"]["blocks"][0]["nodes"]] == ["phone", "engine"]
    with pytest.raises(ValueError):
        artifacts.submit(phone, None, "x", artifact=made["artifact"], base=1)


@pytest.mark.asyncio
async def test_preview_appears_before_the_rest(phone):
    made = artifacts.submit(phone, None, "Two parts", facts="135 140")
    work, seen = artifacts.claim(), []

    async def slowly(on_text):
        text = json.dumps(BASE)
        cut = text.index('{"type": "chart"') + 20
        await asyncio.sleep(0.45)
        await on_text(text[:cut])
        seen.append(artifacts.view(phone, made["artifact"]))
        return BASE

    assert await artifacts.run(work, answering(slowly)) == "succeeded"
    assert seen[0]["revision"] == 0 and [b["id"] for b in seen[0]["building"]["blocks"]] == ["map"]
    assert "building" not in artifacts.view(phone, made["artifact"])


def drawn_node(key, col, row, *links):
    return node(key, col, row) | {"links": [dict(source=a, target=b, label="", dashed=False, both=both) for a, b, both in links]}


DRAWN = dict(title="Load balancer", blocks=[
    dict(type="diagram", id="map", heading="Map", groups=[dict(id="copies", label="Copies", nodes=["one", "two"])],
         nodes=[drawn_node("browser", 1, 0), drawn_node("balancer", 1, 1, ("browser", "balancer", False)),
                drawn_node("one", 0, 2, ("balancer", "one", False)), drawn_node("two", 2, 2, ("balancer", "two", False)),
                drawn_node("data", 1, 3, ("one", "data", True), ("two", "data", False))]),
    dict(type="table", id="roles", heading="", columns=["Part", "Job"], rows=[["One", "Serves"], ["Two", "Serves"]]),
    chart(135, 140)], summary="How it fits together")


def test_every_arriving_prefix_can_be_shown():
    """Parts only ever appear with what they connect to, and nothing half-written is shown."""
    text, sizes = json.dumps(DRAWN), []
    known = visual_spec.numbers("135 140")
    for end in range(0, len(text) + 1):
        shown = visual_spec.preview(text[:end], known=known)
        for block in shown["blocks"]:
            if block["type"] == "diagram":
                keys = {n["id"] for n in block["nodes"]}
                assert all({e["source"], e["target"]} <= keys for e in block["edges"])
                assert all(n["label"] and "links" not in n for n in block["nodes"])
                sizes.append((len(block["nodes"]), len(block["edges"])))
    assert sizes == sorted(sizes) and set(sizes) >= {(0, 0), (1, 0), (2, 0), (2, 1), (3, 2), (5, 5)}
    final = visual_spec.check(copy.deepcopy(DRAWN), known=known)
    assert visual_spec.preview(text, known=known)["blocks"] == final["blocks"]
    edges = {e["id"]: (e["source"], e["target"], e["both"]) for e in final["blocks"][0]["edges"]}
    assert edges["browser-balancer"] == ("browser", "balancer", False) and edges["one-data"][2]


def test_arriving_edits_change_only_what_they_name():
    current = visual_spec.check(copy.deepcopy(DRAWN), known=visual_spec.numbers("135 140"))
    page = dict(type="custom", id="art", heading="", height=200, alt="A dot", html="<p>dot</p>")
    current["blocks"].append(page)
    text = json.dumps({"edits": [
        dict(op="remove_node", block="map", id="two"), dict(op="put_edge", block="map", edge=edge("data", "cache")),
        dict(op="put_node", block="map", node=node("cache", 2, 3)),
        dict(op="replace_text", block="art", old="dot", new="<script>x</script>")]})
    steps = []
    for end in range(0, len(text) + 1):
        shown = visual_spec.preview(text[:end], current)
        assert shown["blocks"][1:] == current["blocks"][1:]  # Unsafe markup never reaches the screen.
        diagram_now = shown["blocks"][0]
        step = [n["id"] for n in diagram_now["nodes"]], len(diagram_now["edges"])
        if not steps or steps[-1] != step:
            steps.append(step)
    assert steps == [(["browser", "balancer", "one", "two", "data"], 5), (["browser", "balancer", "one", "data"], 3),
                     (["browser", "balancer", "one", "data", "cache"], 4)]


def test_unsupplied_numbers_never_flash_on_screen():
    text = json.dumps(dict(title="Lifts", blocks=[chart(135, 999)], summary="x"))
    for end in range(0, len(text) + 1):
        for block in visual_spec.preview(text[:end], known=visual_spec.numbers("135"))["blocks"]:
            assert 999 not in block["series"][0]["values"]


@pytest.mark.asyncio
async def test_changes_can_be_asked_for_while_the_first_drawing_arrives(phone):
    made = artifacts.submit(phone, None, "Draw it", facts="135 140")
    work = artifacts.claim()
    assert "still being drawn" in artifacts.context(phone, None)
    later = artifacts.submit(phone, None, "Remove data", artifact=made["artifact"], base=0)
    assert artifacts.claim() is None
    assert await artifacts.run(work, answering(BASE)) == "succeeded"
    work = artifacts.claim()
    assert work["job"] == later["job"]
    assert await artifacts.run(work, answering({"edits": [dict(op="remove_node", block="map", id="data")]})) == "succeeded"
    assert artifacts.view(phone, made["artifact"])["revision"] == 2


@pytest.mark.asyncio
async def test_an_earlier_visual_opens_on_the_right_phone(phone):
    from types import SimpleNamespace
    from app import v2
    old, _, _ = await draw(phone, BASE | {"title": "Load balancer basics"}, facts="135 140")
    new, _, _ = await draw(phone, BASE | {"title": "Bench"}, facts="135 140")
    ctx = SimpleNamespace(device=phone, session_id="another conversation")
    found = await artifacts.list_tool({"search": "the load balancer picture"}, ctx)
    assert found["visuals"][0]["id"] == old["artifact"]
    events, busy, token = v2.visuals(phone, {}, None)
    assert not events and not busy
    assert (await artifacts.show_tool({"id": old["artifact"]}, ctx))["status"] == "opened"
    events, _, token = v2.visuals(phone, {}, token)
    assert events == [("open-visual", {"token": token, "id": old["artifact"], "revision": None})]
    assert not v2.visuals(phone, {}, token)[0]
    assert "Load balancer basics" in artifacts.context(phone, "another conversation")
    other = devices.enroll("tablet", ["nova.visuals", "app.home"])[0]
    assert not v2.visuals(other, {}, None)[0] and not artifacts.context(other, None)
    refused = await artifacts.show_tool({"id": old["artifact"]}, SimpleNamespace(device=other, session_id=None))
    assert not refused["ok"]


@pytest.mark.asyncio
async def test_the_stream_sends_each_new_state_once(phone):
    from app import v2
    artifacts.submit(phone, None, "Draw it", facts="135 140")
    work, sent = artifacts.claim(), {}
    first, busy, _ = v2.visuals(phone, sent, None)
    assert busy and not v2.visuals(phone, sent, None)[0]

    async def slowly(on_text):
        text = json.dumps(BASE)
        await asyncio.sleep(artifacts.FRAME)
        await on_text(text[:text.index('"engine"')])
        await asyncio.sleep(artifacts.FRAME)
        states.extend(v2.visuals(phone, sent, None)[0])
        await on_text(text)
        states.extend(v2.visuals(phone, sent, None)[0])
        return BASE

    states = []
    assert await artifacts.run(work, answering(slowly)) == "succeeded"
    assert [len(s[1]["blocks"][0]["nodes"]) for s in states] == [1, 3] and states[1][1]["title"] == "Example"


@pytest.mark.asyncio
async def test_cancel_stops_work_and_nothing_is_published(phone):
    made = artifacts.submit(phone, None, "Draw it")
    work = artifacts.claim()
    assert status(made["job"])["cancelable"]

    async def canceled(on_text):
        with jobs.transaction() as db:
            assert jobs.change(db, made["job"], "canceled", reason="Canceled")
        return BASE

    assert await artifacts.run(work, answering(canceled)) == "canceled"
    assert status(made["job"])["status"] == "canceled"
    with pytest.raises(LookupError):
        artifacts.view(phone, made["artifact"])


@pytest.mark.asyncio
async def test_restart_repeats_the_build_once(phone):
    made = artifacts.submit(phone, None, "Draw it", facts="135 140")
    lost = artifacts.claim()
    with jobs.transaction() as db:
        db.execute("UPDATE jobs SET lease=1 WHERE id=?", (made["job"],))
    again = artifacts.claim()
    assert again["job"] == lost["job"] and again["fence"] != lost["fence"]
    assert await artifacts.run(again, answering(BASE)) == "succeeded"
    # The stale worker finishes late. Its version is not added.
    artifacts.publish(lost, spec(chart(1)), [], [])
    assert artifacts.view(phone, made["artifact"])["revision"] == 1
    assert status(made["job"])["status"] == "succeeded"


@pytest.mark.asyncio
async def test_visuals_stay_with_their_device_and_scopes(phone):
    week = {"calendar": {"state": "ok"}, "goals": [], "tasks": [], "homework": [], "activities": [],
            "now": "2026-12-28T08:00:00", "zone": "America/Chicago"}
    original = artifacts.evidence.gather

    async def gather(*args, **kwargs):
        return week
    artifacts.evidence.gather = gather
    try:
        made, state, _ = await draw(phone, spec(dict(type="text", id="t", heading="", body="Free")), source="my_week")
    finally:
        artifacts.evidence.gather = original
    assert state == "succeeded" and artifacts.view(phone, made["artifact"])["sources"][0]["calendar"] == "ok"
    other = devices.enroll("tablet", ["*"])[0]
    with pytest.raises(LookupError):
        artifacts.view(other, made["artifact"])
    assert artifacts.recent(other)["visuals"] == []
    devices.set_scopes("phone", ["nova.visuals", "app.home"])
    limited = devices.get_active("phone")
    assert artifacts.recent(limited)["visuals"] == []
    with pytest.raises(LookupError):
        artifacts.view(limited, made["artifact"])
    with pytest.raises(PermissionError):
        artifacts.submit(limited, None, "My week", source="my_week")


@pytest.mark.asyncio
async def test_revoked_device_builds_nothing(phone):
    made = artifacts.submit(phone, None, "Draw it")
    work = artifacts.claim()
    devices.set_scopes("phone", ["app.home"])
    provider = answering(BASE)
    assert await artifacts.run(work, provider) == "failed" and not provider.calls
    assert status(made["job"])["reason"] == "Device access changed"


@pytest.mark.asyncio
async def test_unsupplied_numbers_are_refused(phone):
    invented = spec(chart(135, 999))
    made, state, provider = await draw(phone, invented, spec(chart(135, 140)), facts="Week 1 135 lb, week 2 140 lb")
    assert state == "succeeded" and "999 is not in the supplied facts" in provider.calls[1]["content"]
    visual_spec.check(spec(chart(1, 2, illustrative=True)), known={5.0})


@pytest.mark.asyncio
async def test_architecture_uses_only_the_reviewed_topology(phone):
    good = spec(diagram(node("phone", 0, 0), node("caddy", 0, 1), edges=[edge("phone", "caddy")]))
    fake = spec(diagram(node("phone", 0, 0), node("kafka", 0, 1), edges=[edge("phone", "kafka")]))
    made, state, provider = await draw(phone, fake, good, source="nova_architecture")
    assert state == "succeeded" and "kafka is not in the reviewed topology" in provider.calls[1]["content"]
    # Invented links are left out and reversed ones corrected, both live and in the finished visual.
    loose = spec(diagram(node("phone", 0, 0), node("caddy", 0, 1), node("finance", 0, 2),
                         edges=[edge("caddy", "phone"), edge("phone", "finance")]))
    early = visual_spec.preview(json.dumps(loose), topology=artifacts.topology())
    made, state, _ = await draw(phone, loose, source="nova_architecture")
    for blocks in (early["blocks"], artifacts.view(phone, made["artifact"])["spec"]["blocks"]):
        assert [(e["source"], e["target"]) for e in blocks[0]["edges"]] == [("phone", "caddy")]
    assert artifacts.view(phone, made["artifact"])["sources"][0]["kind"] == "reviewed"


@pytest.mark.asyncio
async def test_architecture_change_may_add_the_described_part(phone):
    queue = spec(diagram(node("gateway", 0, 0), node("queue", 0, 1, tone="amber"),
                         edges=[edge("gateway", "queue", dashed=True)]))
    made, state, provider = await draw(phone, queue, source="nova_architecture_change")
    assert state == "succeeded" and "current reviewed architecture" in provider.calls[0]["prompt"]
    assert artifacts.view(phone, made["artifact"])["sources"][0]["kind"] == "described"


@pytest.mark.asyncio
async def test_architecture_tool_returns_the_facts_it_draws(phone):
    from types import SimpleNamespace
    ctx = SimpleNamespace(device=phone, session_id=None)
    out = await artifacts.create_tool(dict(request="How requests flow", source="nova_architecture"), ctx)
    assert out["status"] == "queued" and "gateway" in out["architecture"]["nodes"]
    assert "architecture" not in await artifacts.create_tool(dict(request="Chart my lifts"), ctx)


def test_only_devices_with_visuals_are_told_to_draw(phone):
    from app import bootstrap
    other = devices.enroll("speaker", ["app.home"])[0]
    for prompt in (bootstrap.live_voice_instructions, bootstrap.live_backend_instructions,
                   bootstrap.classic_instructions):
        assert "explanation" in prompt(phone) and "visual" in prompt(phone).lower()
        assert "create_visual" not in prompt(other) and "visuals on the user" not in prompt(other)


@pytest.mark.parametrize("html", [
    "<script>alert(1)</script>", "<img src=x onerror=alert(1)>", '<div onclick="x()">a</div>',
    '<a href="https://example.com">a</a>', '<svg><use href="#a"/></svg>', '<svg><foreignObject><p>a</p></foreignObject></svg>',
    "<style>body{background:url(https://example.com/x)}</style><p>a</p>", "<style>@import 'x';</style><p>a</p>",
    "<style>p{background:u\\72l(//x)}</style><p>a</p>", '<p style="background:image-set(\'x\' 1x)">a</p>',
    '<meta http-equiv="refresh" content="0;url=//x">', "<iframe></iframe>", "<div><p>a</div>", "<p>unclosed",
    '<svg><animate attributeName="href" to="javascript:x"/></svg>', '<rect fill="url(//example.com#a)"/>', "",
    "<style>p{}</style  ><style>a{b:</style><p>x</p><script >1</script >",
])
def test_unsafe_markup_is_refused(html):
    with pytest.raises(ValueError):
        visual_spec.clean_markup(html)


def test_useful_markup_survives():
    html = ('<style>.a{fill:var(--mint)}</style><svg viewBox="0 0 10 10"><defs><linearGradient id="g"><stop offset="0" '
            'stop-color="red"></stop></linearGradient></defs><rect class="a" fill="url(#g)" width="5" height="5"/>'
            '<text x="1" y="2">5 &lt; 6 &amp; ok</text></svg>')
    clean = visual_spec.clean_markup(html)
    assert "url(#g)" in clean and "5 &lt; 6 &amp; ok" in clean and "<script" not in clean
    assert visual_spec.clean_markup(clean) == clean


def test_layout_and_edit_rules():
    with pytest.raises(ValueError, match="share column"):
        visual_spec.check(spec(diagram(node("a", 0, 0), node("b", 0, 0))))
    with pytest.raises(ValueError, match="two existing nodes"):
        visual_spec.check(spec(diagram(node("a", 0, 0), edges=[edge("a", "z")])))
    base = spec(diagram(node("a", 0, 0), node("b", 0, 1), edges=[edge("a", "b")],
                        groups=[dict(id="g", label="Both", nodes=["b"])]), chart(1, 2))
    after = visual_spec.apply(base, [dict(op="remove_node", block="map", id="b"),
                                     dict(op="set_value", block="lift", series="Bench", category="2", value=3)])
    assert after["blocks"][0]["edges"] == [] and after["blocks"][0]["groups"] == []
    assert visual_spec.changes(base, after) == ["Removed B", "Removed link a to b", "Changed grouping", "Bench, 2 is now 3"]
    # Removing a part already took its group, so removing that group again changes nothing.
    again = [dict(op="remove_node", block="map", id="b"), dict(op="remove_group", block="map", id="g"),
             dict(op="set_heading", block="map", heading="After")]
    after = visual_spec.apply(base, again)["blocks"][0]
    assert after["groups"] == [] and after["heading"] == "After" and [n["id"] for n in after["nodes"]] == ["a"]
    for edit in (dict(op="replace_text", block="map", old="A", new="B"), dict(op="remove_node", block="lift", id="a"),
                 dict(op="set_value", block="lift", series="Bench", category="9", value=3)):
        with pytest.raises(ValueError):
            visual_spec.apply(base, [edit])


def live_block():
    return dict(type="interactive", id="i", heading="", height=200, alt="A wave", program="function draw(i,w,h){return []}",
                controls=[dict(id="rate", label="Rate", kind="slider", min=1, max=9, step=1, value=2, options=[])])


@pytest.mark.asyncio
async def test_interactive_switch_covers_new_and_saved_visuals(phone, monkeypatch):
    made, state, _ = await draw(phone, spec(live_block()))
    assert state == "succeeded" and artifacts.view(phone, made["artifact"])["spec"]["blocks"][0]["program"]
    monkeypatch.setenv("NOVA_INTERACTIVE_VISUALS", "0")
    shown = artifacts.view(phone, made["artifact"])["spec"]["blocks"][0]
    assert shown["program"] == "" and shown["alt"] == "A wave"
    _, state, provider = await draw(phone, spec(live_block()), spec(chart(1, illustrative=True)))
    assert state == "succeeded" and "unsupported block type" in provider.calls[1]["content"]


def test_visuals_can_be_switched_off(phone, monkeypatch):
    monkeypatch.setenv("NOVA_VISUALS", "0")
    with pytest.raises(ValueError, match="turned off"):
        artifacts.submit(phone, None, "Draw it")


def test_queue_limits_and_expiry(phone):
    for _ in range(6):
        artifacts.submit(phone, None, "Draw it")
    with pytest.raises(ValueError, match="Several visuals"):
        artifacts.submit(phone, None, "Draw it")
    assert artifacts.claim() and artifacts.claim() and artifacts.claim() is None
    with jobs.transaction() as db:
        db.execute("UPDATE jobs SET created=created-1000 WHERE status='queued'")
        db.execute("UPDATE jobs SET status='succeeded' WHERE status='running'")
    assert artifacts.claim() is None
    with jobs.transaction(False) as db:
        assert db.execute("SELECT count(*) FROM jobs WHERE status='failed'").fetchone()[0] == 4


def test_routes_check_owner_base_and_repeats(phone, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app import v2, visual_routes
    app = FastAPI()
    app.include_router(visual_routes.router)
    app.dependency_overrides[v2.principal] = lambda: devices.get_active("phone")
    client = TestClient(app)
    key = {"Idempotency-Key": "a" * 16}
    first = client.post("/api/v2/artifacts", json={"request": "Draw it", "facts": "135 140"}, headers=key)
    assert first.status_code == 200
    assert client.post("/api/v2/artifacts", json={"request": "Draw it", "facts": "135 140"}, headers=key).json() == first.json()
    assert client.post("/api/v2/artifacts", json={"request": "Another"}, headers=key).status_code == 409
    art = first.json()["artifact"]
    assert client.get("/api/v2/artifacts").json()["building"][0]["id"] == art
    asyncio.run(artifacts.run(artifacts.claim(), answering(BASE)))
    assert client.get(f"/api/v2/artifacts/{art}").json()["revision"] == 1
    stale = client.post(f"/api/v2/artifacts/{art}/revisions", json={"base": 9, "change": "x y"}, headers={"Idempotency-Key": "b" * 16})
    assert stale.status_code == 409
    assert client.get("/api/v2/artifacts/art_" + "0" * 32).status_code == 404
    assert client.post("/api/v2/artifacts", json={"request": "Draw it", "thread": "nope"},
                       headers={"Idempotency-Key": "c" * 16}).status_code == 404
    devices.set_scopes("phone", ["app.home"])
    assert client.get("/api/v2/artifacts").status_code == 403


@pytest.mark.asyncio
async def test_job_recovery_leaves_visuals_to_their_builder(phone):
    made = artifacts.submit(phone, None, "Draw it")
    artifacts.claim()
    await jobs.reconcile()
    assert status(made["job"])["status"] == "running"


@pytest.mark.asyncio
async def test_a_stalled_answer_is_tried_again(phone):
    made, state, provider = await draw(phone, TimeoutError(), BASE, facts="135 140")
    assert state == "succeeded" and "rejected" not in provider.calls[1]["content"]
    _, state, provider = await draw(phone, TimeoutError(), TimeoutError(), TimeoutError(), request="Again")
    assert state == "failed" and len(provider.calls) == 3


@pytest.mark.asyncio
async def test_silent_stream_times_out(phone, monkeypatch):
    class Silent:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return False
        def __aiter__(self): return self
        async def __anext__(self): await asyncio.sleep(30)

    class Client:
        def __init__(self, **_): self.responses = self
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return False
        async def create(self, **_): return Silent()

    monkeypatch.setattr(artifacts, "AsyncOpenAI", Client)
    monkeypatch.setattr(artifacts, "SILENCE", 0.05)
    with pytest.raises(TimeoutError):
        await artifacts.generate("p", "c", {})
