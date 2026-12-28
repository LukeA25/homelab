"""Bounded reasoning calls. Prices are operator estimates, never provider invoices."""
import asyncio
import os
import time
import uuid

from . import knowledge, migrations, sessions
from .config import settings


def models():
    cfg = settings()
    return {"voice": cfg["live_model"], "delegate": cfg["live_backend_model"],
            "text": os.getenv("NOVA_TEXT_MODEL") or cfg["background_model"],
            "memory": cfg["background_model"],
            "planning": os.getenv("NOVA_PLANNING_MODEL") or cfg["live_backend_model"],
            "visual": os.getenv("NOVA_VISUAL_MODEL") or cfg["background_model"], "strong": os.getenv("NOVA_STRONG_MODEL", "gpt-6.2-sol")}


def allowance():
    return min(5.0, max(0., float(os.getenv("NOVA_ESCALATION_USD", "5"))))


def prices(strong):
    cfg = settings()
    if strong:
        return float(os.getenv("NOVA_STRONG_INPUT_USD_M", "2")), float(os.getenv("NOVA_STRONG_OUTPUT_USD_M", "10"))
    return cfg["backend_in_per_m"], cfg["backend_out_per_m"]


async def run(purpose, invoke, *, strong=False, size=0):
    model = models()["strong" if strong else purpose]
    inp, out = prices(strong)
    key = uuid.uuid4().hex
    now = time.time()
    tracked = migrations.active()
    reserve = (size * inp + 4096 * out) / 1e6 if strong else 0
    if strong and (not tracked or not model or min(inp, out) <= 0 or size <= 0):
        raise ValueError("Strong route unavailable")
    if tracked:
        voice = sessions.month_cost() if strong else 0
        with knowledge.connection(write=True) as db:
            if strong:
                total, extra = db.execute("""SELECT coalesce(sum(cost),0),coalesce(sum(cost*escalated),0)
                    FROM model_usage WHERE ts>=?""", (sessions.month_start(),)).fetchone()
                if extra+reserve > allowance() or voice+total+reserve > settings()["budget_limit_usd"]:
                    raise ValueError("Escalation budget exhausted")
            db.execute("INSERT INTO model_usage VALUES(?,?,?,?,0,0,?,?,'pending',0)",
                       (key, now, purpose, model, reserve, int(strong)))
    result = None
    try:
        result = await asyncio.wait_for(invoke(model), timeout=90 if purpose == "text" else 120)
        return result
    finally:
        if tracked:
            usage = getattr(result, "usage", None)
            i = getattr(usage, "input_tokens", 0) or 0
            o = getattr(usage, "output_tokens", 0) or 0
            with knowledge.connection(write=True) as db:
                db.execute("UPDATE model_usage SET input=?,output=?,cost=?,state=?,elapsed=? WHERE id=?",
                           (i, o, (i*inp+o*out)/1e6 if usage else reserve,
                            "estimated" if usage else "unknown", time.time()-now, key))


def report():
    with knowledge.connection() as db:
        rows = [dict(r) for r in db.execute("""SELECT purpose,model,escalated,count(*) calls,sum(input) input,
            sum(output) output,sum(cost) usd,sum(state!='estimated') unknown FROM model_usage
            WHERE ts>=? GROUP BY purpose,model,escalated""", (sessions.month_start(),))]
        voice = dict(db.execute("""SELECT sum(active_seconds) active,sum(paused_seconds) paused,
            sum(backend_input) input,sum(backend_output) output FROM sessions WHERE started_at>=?""",
            (sessions.month_start(),)).fetchone())
    return dict(models=models(), calls=rows, voice=voice, budget=sessions.budget(), escalation_limit=allowance())
