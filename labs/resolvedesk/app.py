import json
from contextlib import asynccontextmanager

import anthropic
from anthropic import AsyncAnthropic
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from triage import MODEL, Triage, TriageError, triage


@asynccontextmanager
async def lifespan(app: FastAPI):
    # one client, so all requests share its connection pool
    async with AsyncAnthropic(timeout=60.0, max_retries=2) as client:
        app.state.claude = client
        yield


app = FastAPI(lifespan=lifespan)


class TicketIn(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


@app.post("/v1/triage", response_model=Triage)
async def create_triage(body: TicketIn, request: Request):
    try:
        return await triage(request.app.state.claude, body.text)
    except TriageError as e:
        raise HTTPException(502, "Model output unusable") from e
    except anthropic.RateLimitError as e:
        raise HTTPException(503, "Busy", headers={"Retry-After": "10"}) from e
    except anthropic.APITimeoutError as e:
        raise HTTPException(504, "Upstream timeout") from e
    except anthropic.APIError as e:
        raise HTTPException(502, "Upstream error") from e


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/v1/reply/stream")
async def stream_reply(body: TicketIn, request: Request):
    async def events():
        try:
            async with request.app.state.claude.messages.stream(
                model=MODEL,
                max_tokens=4096,
                messages=[{"role": "user", "content": body.text}],
            ) as stream:
                async for text in stream.text_stream:
                    yield sse("delta", {"text": text})
                final = await stream.get_final_message()
            yield sse("done", {"stop_reason": final.stop_reason})
        except anthropic.APIError:
            # the 200 has already gone out, so errors must be sent as events
            yield sse("error", {"message": "Stream interrupted"})

    return StreamingResponse(events(), media_type="text/event-stream")
