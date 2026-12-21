import asyncio
import pytest
from pydantic import ValidationError
from app import providers
from app.contracts import ActionResult, Principal, EventSignal


def test_contracts():
    p = Principal(kind="service", id="engine", scopes=("memory.process",))
    s = EventSignal(source="job", occurrence="one", observed=1, received=2, principal=p, payload={})
    assert EventSignal.model_validate_json(s.model_dump_json()) == s
    for args in ({"status": "pending"}, {"status": "success", "scopes": ["*"]}):
        with pytest.raises(ValidationError):
            ActionResult(request_id="a", **args)
    with pytest.raises(RuntimeError):
        asyncio.run(providers.current.embedding("x"))
