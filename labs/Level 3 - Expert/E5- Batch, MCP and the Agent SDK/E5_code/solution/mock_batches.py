"""The Message Batches API of the mock. New in E5. mock_claude.py takes it in.

It follows the rules of the documentation: a batch cannot be changed, params are only checked while the batch runs,
results come in another order, and every request has one of four ends.

Plan the ends of the next batch:    python mock_claude.py batch expired=40 server=12 wrong=3
Lose the answer to the next batch:  python mock_claude.py batch lost
MOCK_BATCH_SECONDS=8 is how long a batch takes. The real one needs minutes or hours."""
import json
import os
import random
import re
import time
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

SECONDS = float(os.getenv("MOCK_BATCH_SECONDS", 8))
MOST = 100_000
NOT_IN_BATCHES = {"stream", "speed", "fallbacks"}
ENDS = ("expired", "server", "wrong")
router = APIRouter()
batches: dict[str, dict] = {}  # id -> the batch
plan: list[str] = []


def error(status: int, kind: str, message: str) -> JSONResponse:
    return JSONResponse({"type": "error", "error": {"type": kind, "message": message}}, status)


def failed(kind: str, message: str) -> dict:
    return {"type": "errored", "error": {"type": "error", "request_id": None, "error": {"type": kind, "message": message}}}


def view(batch: dict) -> dict:
    """What the API shows. The counts stay at "processing" until the whole batch has ended."""
    ended = batch["canceled"] or time.time() >= batch["ends"]
    counts = dict.fromkeys(("processing", "succeeded", "errored", "canceled", "expired"), 0)
    for result in batch["results"].values():
        counts[result["type"] if ended else "processing"] += 1
    created = datetime.fromtimestamp(batch["created"], UTC)
    return {"id": batch["id"], "type": "message_batch", "processing_status": "ended" if ended else "in_progress",
            "request_counts": counts, "created_at": created.isoformat(), "expires_at": (created + timedelta(hours=24)).isoformat(),
            "ended_at": datetime.now(UTC).isoformat() if ended else None, "cancel_initiated_at": None, "archived_at": None,
            "results_url": f"/v1/messages/batches/{batch['id']}/results" if ended else None}


@router.post("/v1/messages/batches")
async def create(body: dict, request: Request):
    requests = body.get("requests") or []
    ids = [one.get("custom_id", "") for one in requests]
    if not 1 <= len(ids) <= MOST:
        return error(400, "invalid_request_error", f"requests: between 1 and {MOST} are allowed")
    wrong = next((i for i, name in enumerate(ids) if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name)), None)
    if wrong is not None:
        return error(400, "invalid_request_error", f"requests.{wrong}.custom_id: String should match pattern '^[a-zA-Z0-9_-]{{1,64}}$'")
    if len(set(ids)) < len(ids):
        return error(400, "invalid_request_error", "requests: custom_id must be unique within a batch")
    planned = [end for word in plan if "=" in word for end, n in [word.split("=")] for _ in range(int(n))]
    lost = "lost" in plan
    plan.clear()
    chance = random.Random(238)  # the same each time, so that the lab has one expected output
    ends = dict(zip(chance.sample(ids, len(ids)), planned))
    state, results = request.app.state, {}
    loud, state.quiet = state.quiet, True
    for one in requests:
        name = one["custom_id"]
        match ends.get(name):
            case "expired":
                results[name] = {"type": "expired"}
            case "server":
                results[name] = failed("api_error", "Internal server error")
            case "wrong":
                results[name] = failed("invalid_request_error", "max_tokens: must be at least 1 in a batch")
            case _:
                results[name] = await run(one["params"], state)
    state.quiet = loud
    now = time.time()
    batch = {"id": f"msgbatch_mock_{len(batches) + 1:04}", "created": now, "ends": now + SECONDS, "canceled": False,
             "results": dict(chance.sample(list(results.items()), len(results)))}
    batches[batch["id"]] = batch
    print(f"batch {batch['id']}: {len(results)} requests", flush=True)
    if lost:
        raise ConnectionResetError("planned: the batch exists, and nobody hears about it")
    return view(batch)


async def run(params: dict, state) -> dict:
    """The same answers as POST /v1/messages, at the price of a batch."""
    if no := NOT_IN_BATCHES & params.keys():
        return failed("invalid_request_error", f"{', '.join(sorted(no))}: not supported in a batch")
    if params.get("max_tokens", 0) < 1:
        return failed("invalid_request_error", "max_tokens: must be at least 1 in a batch")
    response = await state.answer(params)
    body = json.loads(response.body)
    if response.status_code != 200:
        return failed(body["error"]["type"], body["error"]["message"])
    body["usage"]["service_tier"] = "batch"
    return {"type": "succeeded", "message": body}


def find(batch_id: str) -> dict:
    if batch_id not in batches:
        raise HTTPException(404, "no such batch")
    return batches[batch_id]


@router.get("/v1/messages/batches")
async def list_all():
    return {"data": [view(batch) for batch in reversed(batches.values())], "has_more": False, "first_id": None, "last_id": None}


@router.get("/v1/messages/batches/{batch_id}")
async def retrieve(batch_id: str):
    return view(find(batch_id))


@router.post("/v1/messages/batches/{batch_id}/cancel")
async def cancel(batch_id: str):
    batch = find(batch_id)
    if view(batch)["processing_status"] == "in_progress":  # what is ready stays, and is paid
        ready = int(len(batch["results"]) * (time.time() - batch["created"]) / max(SECONDS, 0.001))
        for name in list(batch["results"])[ready:]:
            batch["results"][name] = {"type": "canceled"}
        batch["canceled"] = True
    return view(batch)


@router.get("/v1/messages/batches/{batch_id}/results")
async def results(batch_id: str):
    batch = find(batch_id)
    if view(batch)["processing_status"] != "ended":
        return error(400, "invalid_request_error", "the batch has not ended")
    lines = (json.dumps({"custom_id": name, "result": result}, ensure_ascii=False) for name, result in batch["results"].items())
    return PlainTextResponse("\n".join(lines) + "\n", media_type="application/x-jsonl")


@router.post("/mock/batch")
async def plan_batch(words: list[str]):
    if wrong := [w for w in words if w != "lost" and not re.fullmatch(rf"({'|'.join(ENDS)})=\d+", w)]:
        raise HTTPException(400, f"unknown: {wrong}. Use lost, or a number for {ENDS}, such as expired=40")
    plan[:] = words
    return {"planned for the next batch": words}
