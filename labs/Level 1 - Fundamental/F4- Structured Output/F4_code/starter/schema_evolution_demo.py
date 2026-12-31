from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

class TriageV1(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    category: Literal["billing", "technical", "account", "other"]
    priority: int = Field(ge=1, le=4)
    order_id: str | None
    summary: str = Field(max_length=200)
    needs_human: bool

class TriageV2(TriageV1):
    # TODO (Step 10): add an optional routing_note with a default.
    pass

def read_record(version: int, payload: dict) -> TriageV1:
    # TODO (Step 10): Select a strict reader using the trusted version and reject unsupported versions. Validate the payload.
    raise NotImplementedError("Complete the production lab TODO")

def rejects(model, payload):
    try:
        model.model_validate(payload)
    except ValidationError:
        return True
    return False

if __name__ == "__main__":
    old = dict(category="billing", priority=2, order_id="ord_0001",
               summary="Charged twice.", needs_human=False)
    new = dict(old, routing_note="Review duplicate payment")
    assert read_record(1, old).priority == 2
    assert TriageV2.model_validate(old).routing_note is None
    assert read_record(2, new).routing_note == "Review duplicate payment"
    v1_view = TriageV1.model_validate(
        read_record(2, new).model_dump(exclude={"routing_note"}))
    assert v1_view == read_record(1, old)
    assert rejects(TriageV1, new)                     # unknown field
    assert rejects(TriageV1, dict(old, priority="2")) # wrong JSON type
    assert rejects(TriageV1, dict(old, priority=True))
    assert rejects(TriageV1, {k: v for k, v in old.items() if k != "order_id"})
    try:
        read_record(3, old)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown version accepted")
    print("Schema evolution: compatibility and strict checks passed")
