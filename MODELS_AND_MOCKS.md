# Models and mocks, module by module

Which model each module calls, how the call is made, and where a mock takes its place. Checked against the `solution/` code on 30 December 2026.

File names without a path are in `modules/_build/<module>/code/solution/`. A module ships only the files its lab needs. Learners copy them into one growing project, ResolveDesk.

## Overview

| Module | Topic | Models the code can call | How | Stand-in for the model |
|---|---|---|---|---|
| [F1](#f1-and-f2-no-model) | HTTP and REST | None | | |
| [F2](#f1-and-f2-no-model) | Authentication | None | | |
| [F3](#f3-first-claude-call) | First Claude call | Sonnet | Anthropic SDK | `mock_claude.py` |
| [F4](#f4-structured-output) | Structured output | Sonnet | Anthropic SDK | `mock_claude.py` |
| [F5](#f5-fastapi-and-streaming) | FastAPI and streaming | Sonnet | Anthropic SDK | `mock_claude.py` |
| [F6](#f6-images-and-pdfs) | Images and PDFs | Sonnet | Anthropic SDK | `mock_claude.py` |
| [I1](#i1-tool-calling-loop) | Tool calling loop | Sonnet | Anthropic SDK | `mock_claude.py` |
| [I2](#i2-external-apis-and-idempotency) | External APIs, idempotency | Sonnet | Anthropic SDK | `mock_claude.py` |
| [I3](#i3-reliability) | Reliability | Sonnet | Anthropic SDK | `mock_claude.py` |
| [I4](#i4-webhooks-and-background-jobs) | Webhooks and jobs | Sonnet | Anthropic SDK | `mock_claude.py` |
| [I5](#i5-context-and-prompt-caching) | Context and caching | Sonnet | Anthropic SDK | `mock_claude.py` |
| [I6](#i6-testing-and-tracing) | Testing and tracing | Sonnet | Anthropic SDK | `mock_claude.py`, `fake_claude.py` |
| [I7](#i7-enterprise-systems) | Enterprise systems | Sonnet | Anthropic SDK | `mock_claude.py`, `fake_claude.py` |
| [I8](#i8-legacy-systems) | Legacy systems | Sonnet | Anthropic SDK | `mock_claude.py`, `fake_claude.py` |
| [E1](#e1-gateway-and-fallback) | Gateway and fallback | Sonnet, Opus, Gemma | Gateway | `mock_claude.py`, `mock_ollama.py`, `fake_claude.py` |
| [E2](#e2-security) | Security | Sonnet, Opus, Gemma | Gateway | `mock_claude.py`, `fake_claude.py` |
| [E3](#e3-several-shops) | Several shops | Sonnet, Opus, Gemma | Gateway, with rules per shop | `mock_claude.py`, `fake_claude.py` |
| [E4](#e4-evals-and-releases) | Evals and releases | Sonnet, Opus, Haiku, Gemma | Gateway, model chosen per prompt version | `mock_claude.py` with `mock_quality.py`, `fake_claude.py` |
| [E5](#e5-batches-mcp-and-agent-sdk) | Batches, MCP, Agent SDK | Sonnet, Opus, Haiku, Gemma | Gateway, Batches API, Agent SDK | `mock_claude.py` with `mock_batches.py` |
| [E6](#e6-load-and-failure-drills) | Load and failure drills | Sonnet, Opus, Haiku, Gemma | Gateway | `mock_claude.py` |

## The models

| Name here | Model ID | Role |
|---|---|---|
| Sonnet | `claude-sonnet-5-6` | Default everywhere. Set in `first_call.py`. `CLAUDE_MODEL` overrides it |
| Opus | `claude-opus-5-6` | First fallback from E1 on, and the judge in E4 |
| Haiku | `claude-haiku-5-5` | Triage prompt v3 from E4 on. Never a fallback, and off by default |
| Gemma | `gemma4:e2b` | Last fallback from E1 on. Runs locally in Ollama. `OLLAMA_MODEL` overrides it |

The Fable and Mythos IDs in `tenants.py` (from E3) belong to a data-retention list. No code calls those models.

## How a program picks the mock or the real model

The code is the same in both cases. The Anthropic SDK reads the address from `ANTHROPIC_BASE_URL`. The real key comes from a file `.env`, which `first_call.py` loads.

| `ANTHROPIC_BASE_URL` | Who answers | Cost |
|---|---|---|
| `http://127.0.0.1:9002` | `mock_claude.py`, the normal lab setup | Free |
| Not set | The real Claude API | Billed by Anthropic |

**If the variable is missing and your terminal or a file `.env` has a valid key, a lab command calls the real API and costs money.** The lab key is `not-a-real-key`, which the real API rejects.

To start the mock and point a second terminal at it:

```bash
# terminal 1
python -m uvicorn mock_claude:app --port 9002

# terminal 2
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
```

### Three kinds of stand-in

- **`mock_claude.py`** is an HTTP server. The real SDK sends real requests to it, and it applies many rules of the Messages API. Its answers come from fixed rules, not from a model.
- **`fake_claude.py`** (I6 to I8, E1 to E4) is a Python object that replays a script. It uses no network and checks nothing.
- **`mock_ollama.py`** (E1) imitates Ollama's `/api/chat` on port 9005.

The tests in `code/tests/` start `mock_claude.py` themselves on a free port. They need no key and no second terminal.

The optional steps of F3, I4, I5, I7, I8, E1, E3 and E5 were run once against the real Claude API on 30 December 2026. No other real run is recorded. Token counts, costs and quality scores from the mock say nothing about real Claude.

## The shared call path

Most calls end in one of three functions in `first_call.py`:

| Function | Use | From |
|---|---|---|
| `call_claude()` | One blocking call | F3 |
| `call_claude_async()` | One async call. `structured()` and `run_agent()` use it | F4 |
| `stream_claude()` | Text in pieces | F5 |

Two helpers sit on top:

- **`structured()`** in `repair.py` asks for JSON that fits a schema, checks it, and asks again if a rule is broken.
- **`run_agent()`** in `agent.py` runs the tool loop: Claude asks for a tool, the code runs it, and the result goes back.

The default effort is `medium`. Receipts and streamed replies use `low`.

---

## Foundation modules

### F1 and F2: no model

F1 builds the Orders API, and F2 adds login. That API is itself a local stand-in for a company system. Later modules use it as a data source for Claude's tools.

### F3: first Claude call

**Model:** Sonnet.

| File | What it asks for | Call |
|---|---|---|
| `first_call.py` | One answer to one question | `client.messages.create()` |
| `chat.py` | A conversation that sends its history each time | `call_claude()` |
| `budget.py` | A token count before the request, then the answer | `client.messages.count_tokens()`, `call_claude()` |

**Mock:** `mock_claude.py` returns canned answers and rough token counts. You can plan failures:

```bash
python mock_claude.py next 529 529 refusal
```

### F4: structured output

**Model:** Sonnet.

| File | What it asks for | Call |
|---|---|---|
| `triage.py` | Category, priority, order ID, summary, needs a person | `structured()` |
| `extract.py` | A refund request as data | `structured()` |
| `run_tickets.py` | Triage for every ticket in `tickets.jsonl` | `triage()` |
| `prompt_only.py` | JSON by prompt wording alone, as a bad example | `ask()` |

**Mock:** labels come from a keyword list, and some are wrong on purpose. `next bad_rule` makes it break a rule so that the repair step runs.

### F5: FastAPI and streaming

**Model:** Sonnet.

| Where | What it asks for | Call |
|---|---|---|
| `app.py`, `POST /v1/triage` | Labels for a ticket | `triage()` |
| `app.py`, `POST /v1/reply/stream` | A customer reply, piece by piece | `stream_claude()`, effort `low` |
| `blocking.py` | Three calls at once, with the async and the blocking client | `client.messages.create()`, with the Sonnet ID written in the file |

**Mock:** it can stream. The events `drop`, `silent_end`, `error_midway` and `stall` break or pause a stream.

### F6: images and PDFs

**Model:** Sonnet. F5's endpoints stay.

| Where | What it asks for | Call |
|---|---|---|
| `receipt.py`, `POST /v1/receipts` | Four fields from a receipt image or PDF | `structured()`, effort `low` |
| `shrink.py` | The same receipts at four sizes, 40 calls | `read_receipt()` |
| `pick_pages.py` | An answer from selected PDF pages | `call_claude()` |

**Mock:** it cannot read letters. It reads coded bars that `make_receipts.py` prints at the bottom of each receipt. The event `misread` changes one digit of the total.

---

## Intermediate modules

### I1: tool calling loop

**Model:** Sonnet.

| Where | What it asks for | Call |
|---|---|---|
| `order_tools.py`, `POST /v1/ask` | Answers about a customer's orders, with `get_order` and `list_orders` | `run_agent()` |
| `runner_agent.py` | The same job with the SDK's own loop, for comparison | `client.beta.messages.tool_runner()` |

**Mock:** it picks tools by fixed rules. An order ID in the question leads to `get_order`, and no ID leads to `list_orders`. It never reads the tool descriptions, which real Claude depends on. `next wrong_tool` plans a wrong choice.

### I2: external APIs and idempotency

**Model:** Sonnet.

| Where | What it asks for | Call |
|---|---|---|
| `order_tools.py` | Order questions | `run_agent()` |
| `refund_tools.py` | Look up an order, then request a refund | `run_agent()` with a tool that writes |

**Mock:** if the question contains "refund" and the `refund_order` tool exists, it looks up the order and then asks for the refund.

### I3: reliability

**Model:** Sonnet. The endpoints from I1 stay, and `reliability.py` adds a deadline, a limit on parallel work and a cap on calls. The app's client gets `middleware=[guard_claude]`.

`limits_now.py` sends one raw request and prints the rate-limit headers.

**Mock:** `MOCK_PER_SECOND` limits the request rate and `MOCK_DELAY` slows each answer. The events `ramp_limit`, `input_limit`, `output_limit` and `long_wait` are planned `429` errors.

### I4: webhooks and background jobs

**Model:** Sonnet. Calls can now happen in `worker.py`, with nobody waiting.

1. A webhook stores a job.
2. The worker calls `triage()`.
3. For a suitable billing ticket, it runs the refund agent with `resolve()`.

**Mock:** `mock_claude.py` on port 9002. The app and the worker run in separate terminals, and both need the two settings.

### I5: context and prompt caching

**Model:** Sonnet.

| File | What it asks for | Call |
|---|---|---|
| `policy.py` | Answers from the refund policy | `call_claude_async()`, `cache="system"` |
| `cache_lab.py` | The same system prompt again and again, to measure caching | `call_claude_async()` |
| `context_budget.py` | A token count, and a summary of old messages | `count_tokens()`, `call_claude_async()` |
| `long_chat.py` | A chat that outgrows its budget | Through `context_budget.py` |
| `agent.py` | Every tool loop from here on | `cache="conversation"` |

**Mock:** it copies the cache rules, such as exact prefixes, a 512-token minimum and a five-minute life. `python mock_claude.py forget` empties the cache. When asked for a summary, it always loses the order IDs.

### I6: testing and tracing

**Model:** Sonnet. The app and the worker make the same calls as before. Each call now carries a prompt name, such as `prompt="refunds"`, for the trace.

**Stand-ins:**

| Where | What answers |
|---|---|
| `test_agent.py` | `fake_claude.py`, a script in memory |
| `run_all.py` | `mock_claude.py`, started for you |
| `run_all.py --real` | Real Claude. Costs money |
| `test_live.py` | Real services. Skipped unless `RUN_LIVE=1` |

`mock_enterprise.py` appears here too. It stands in for company systems, not for a model.

### I7: enterprise systems

**Model:** Sonnet. `case_tools.py` uses `run_agent()` with tools that read Salesforce, ServiceNow, Jira and SAP.

**Stand-ins:** Claude is `mock_claude.py` on port 9002. The company systems are `mock_enterprise.py` on port 9000, selected with `ENTERPRISE_URL`. `test_live.py` works as in I6.

### I8: legacy systems

**Model:** Sonnet.

| Where | What it asks for | Call |
|---|---|---|
| `legacy_tools.py` | Stock from a SOAP warehouse, and payments from a file | `run_agent()` |
| `worker.py` | A support answer from all read-only sources | `run_agent()`, prompt `support` |

**Stand-ins:** the same two servers as I7. `fake_letters.py` holds sample SOAP messages for the tests.

---

## Expert modules

### E1: gateway and fallback

**Models:** Sonnet, then Opus, then Gemma. Programs now open `gateway.connect()` instead of making their own Anthropic client.

```mermaid
flowchart LR
    P["App, worker or script"] --> G["gateway.py"]
    G -->|"1"| S["Sonnet"]
    G -->|"2, if Sonnet cannot answer"| O["Opus"]
    G -->|"3, text or JSON only"| L["Gemma in Ollama"]
```

**The gateway tries the next model when:**

- the call fails for a temporary reason, such as `429`, a `5xx` error or a timeout
- the circuit breaker for that model is open
- the shop's contract does not allow that model

**It does not switch:**

- when the first model rejects a bad request, or the budget is used up
- in the middle of a tool loop
- after a stream has started

**Limits of Gemma:** no tools, images or streams. `local_model.py` calls Ollama over HTTP with `httpx`. Only `second_shop` allows it, and `demo_shop` allows Claude only.

`drill.py` asks every model on the route the same four tickets, one model at a time. `outage.py` sends a series of calls so you can watch the fallback.

**Mocks:**

```bash
python -m uvicorn mock_claude:app --port 9002   # Sonnet and Opus
python -m uvicorn mock_ollama:app --port 9005   # Gemma. Needs OLLAMA_URL=http://127.0.0.1:9005
python mock_claude.py down claude-sonnet-5-6    # Sonnet fails until you run "down" with no name
```

`mock_ollama.py` gives every ticket priority 3, like a weaker model. Without `OLLAMA_URL`, the code looks for a real Ollama on port 11434.

### E2: security

**Models:** the E1 route. Personal data is masked in tool loops, triage and streamed replies before the text leaves the program. Receipt images are not masked.

| Command | Who plays Claude |
|---|---|
| `python attack.py` | Nobody. The script acts as a completely fooled model |
| `python attack.py --ask` | Whatever `ANTHROPIC_BASE_URL` points to |

**Mock:** it repeats placeholders such as `[EMAIL_1]`. The event `leak_link` puts a foreign image link in the answer.

### E3: several shops

**Models:** the E1 route, filtered by each shop's contract in `tenants.py`. Calls go through `claude.for_tenant(shop)`.

| Shop | Can use | Reason |
|---|---|---|
| `demo_shop` | Sonnet, Opus | Its contract does not include Ollama |
| `second_shop` | Sonnet, Gemma | It needs zero retention, and Opus is on the 30-day retention list |

Claude requests for `second_shop` carry `inference_geo="us"`.

**Mock:** it returns `inference_geo` in the usage data. `leaks.py` starts its own mocks.

### E4: evals and releases

**Models:** each prompt version in `prompts.py` names its own model and effort.

| Prompt version | Model | Effort |
|---|---|---|
| `triage@v1`, the default | Sonnet | `medium` |
| `triage@v2`, adds Hindi and Bengali | Sonnet | `medium` |
| `triage@v3`, the v2 text | Haiku | `low` |
| `judge@v1`, `judge@v2` | Opus | `medium` |

`release.py` decides which triage version a ticket gets. A version other than v1 must pass `evals.py` first. To send easy tickets to Haiku with v1 for the rest:

```bash
python evals.py golden.jsonl --version v1 --easy v3   # must pass
python release.py easy v3
```

"Easy" means ASCII text of at most 300 characters without common Hinglish words.

| Program | What it does | Fallback |
|---|---|---|
| `app.py`, `worker.py` | Triage with the released version. The worker can also run a hidden second version | Yes |
| `evals.py` | Scores a triage version against labels chosen by people | No, it measures one model |
| `judge.py` | Compares Opus's verdicts on replies with human verdicts | No, Opus only |

`judge.py` is a separate tool. The app never calls the judge.

**Mock:** `evals.py` and `judge.py` start `mock_claude.py` themselves unless `RUN_LIVE=1`. `mock_quality.py` decides how often the mock is wrong for each model and language. **Those error rates are invented,** so the scores do not compare the real models.

### E5: batches, MCP and Agent SDK

| File | Model | Call | Fallback |
|---|---|---|---|
| `batch.py` | The model of the triage version | `messages.batches.create()`, after one normal triage as a test | No, for the batch |
| `mcp_tools.py` | Sonnet first | `run_agent()`, with tools from the MCP server | Yes |
| `agent_sdk_demo.py` | Sonnet | `query()` from the Claude Agent SDK | No |
| `compare.py` | Sonnet first | One question through three kinds of loop | Only in our own loops |

`second_shop` can use neither batches nor the Agent SDK demo. Batches are stored, and the SDK has no setting for the place of processing.

**Mocks:** `serve_lab.py` starts `mock_claude.py` on port 9002 and the order tools on port 9004. `mock_batches.py` adds the Batches API to the mock:

```bash
python mock_claude.py batch expired=40 server=12
```

`compare.py` and `snoop.py` start their own mocks.

### E6: load and failure drills

**Models:** the E4 setup, through `app.py` and `worker.py`. By default, that means `triage@v1` on Sonnet with Opus as the fallback. E6 has no new kind of model call.

Gemma cannot answer under `run_all.py` or `drills.py`. `stack.py` sets `OLLAMA_URL` to a port where nothing listens, also with `--real`.

| Command | Who answers as Claude |
|---|---|
| `python run_all.py` | `mock_claude.py`, even if your terminal has a real key |
| `python run_all.py --real` | Real Claude. Costs money |
| `python drills.py` | `mock_claude.py` always |

Do not run `ramp.py` with `--real`. It sends many tickets at once.

---

## Where to change things

| To change | Edit or set |
|---|---|
| The default model | `CLAUDE_MODEL`. `run_all.py` in E6 ignores it |
| The fallback order | `ROUTE` in `gateway.py` |
| The model of a triage or judge prompt | A new version in `prompts.py`. Never edit a locked one |
| Which models a shop may use | `TENANTS` in `tenants.py` |
| The local model | `OLLAMA_MODEL` |
| Mock or real Claude | `ANTHROPIC_BASE_URL` |

A new Claude model also needs a price in `first_call.py`. The gateway refuses to start without one.
