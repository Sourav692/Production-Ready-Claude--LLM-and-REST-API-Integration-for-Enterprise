## Overview {#overview}

ResolveDesk now has a queue, a worker, two APIs, an agent with tools, and more than 600 tests. Two questions are still hard to answer: "Does it still work with the real systems?" and "What happened to this ticket?" In this module, you build tests in layers, so that each layer finds another kind of error. Then you record a trace for each ticket. It shows every call in every program, with its time, its cost and its prompt.

| | |
|---|---|
| **You will be able to** | Choose the right kind of test for a risk. Test a tool loop without a network, and check that the tests notice bugs. Describe an external API in a contract and find a renamed field. Follow one ticket through four programs. Start from a wrong answer and find its prompt and its tool calls. |
| **Before you start** | Modules F1 to F6 and I1 to I5. You need the tool loop (I1), the Orders API (F1, F2), the Salesforce mock from the course starter, the rate limits (I3), and the queue with its worker (I4). |
| **Time** | About 5.5 hours: 1.5 hours for the lessons, 2.5 hours for the lab, 45 minutes for the challenge, 45 minutes for the interview questions and quiz. |
| **Cost** | Nothing. The lab runs against mocks. One optional test calls the real API. |
| **ResolveDesk milestone** | A renamed field in an external API is caught by a test. Each ticket has one trace, from the webhook to the refund. |

Words used throughout:

- **Unit test:** a test of a small part of our code, without a network.
- **Fake:** a small object that takes the place of a real one. Ours plays a script of answers.
- **Mock:** our word for a small server that follows the rules of a real API. `mock_claude.py` is one.
- **Sandbox:** a test system that the vendor runs. It has the vendor's real software and no real customers.
- **Contract:** a description of the fields that we read from an answer, with their types.
- **Integration test:** a test with a real network and a real service.
- **Eval:** a test of the quality of Claude's answers, with many examples and a score. You build one in E4.
- **Span:** a record of one piece of work: name, start, end, parent, and some facts.
- **Trace:** all spans that belong together. Here, that is everything done for one ticket.
- **OpenTelemetry:** an open standard with libraries for traces. Many monitoring products can read it.

## The problem {#problem}

This is an invented incident. You will reproduce its parts in the lab.

On Friday, a Salesforce administrator cleans up some fields. ResolveDesk reads the status of a case, and this field now has another name. All 600 tests are green. They ask a mock that our own team has written, and nobody has told the mock about Friday.

On Monday, a customer complains: "I asked for a refund. After 50 seconds, you told me to try again." The team looks for the ticket. The API has one log, the worker has another, and the Orders API has a third. Each has its own IDs. After three hours, they know that Claude was called 15 times for this ticket. They do not know why.

One developer remembers that the monitoring tool can store prompts, and switches this on. Now they see everything, and so does everybody with access to the tool: names, e-mail addresses and complaints of all customers.

On Tuesday, Claude gives a wrong answer about a refund. Which version of the prompt was used? It was changed twice on Monday. Nobody can tell.

| What happened | Missing idea | Lesson |
|---|---|---|
| 600 green tests, and the system is broken | Each kind of test answers one question | 1 |
| Nobody knows whether the tests would notice a bug | Break the code on purpose, and look at the tests | 2 |
| A renamed field was noticed by a customer | The same contract for the mock and the sandbox | 3 |
| No prompt version for a wrong answer, but customer data in the monitoring tool | A span holds IDs, numbers and names, and no text | 4 |
| Three logs, three hours | The address of the trace travels with the work | 5 |

## Lesson 1. Four kinds of tests, four questions {#lesson-1}

### The idea

A test answers one question. "Do we stop after three turns?" is a question about our code. "Does Salesforce still call this field `Status`?" is a question about somebody else's system. "Is this summary good?" is a question about a model that gives a slightly different answer each time.

No single test can answer all three. If you try, you get a test that is slow, costs money, fails by chance, and does not tell you what is broken.

**Think of a new car.** The brakes are tested on a bench, a hundred times, before there is a car. A gauge checks whether the wheel from the supplier has the agreed size. Then somebody drives once around the block. And test drivers give marks for comfort. Nobody drives around the block to measure a wheel.

### Step by step

| Kind | It finds | It calls | When |
|---|---|---|---|
| **Unit** | Bugs in our loop, retries and checks | Nothing outside the process | With every commit |
| **Contract** | A changed shape of an external answer | The mock with every commit, the sandbox at night | Both |
| **Integration** | A wrong key, model ID, output schema or network rule | The real service, a few times | At night and before a release |
| **Eval** | Worse answers | The real model, with many examples | When the prompt or the model changes |

This gives the main rule for a system with a language model: **split it into two parts.** The code around the model is deterministic. The same answer from Claude must always lead to the same action, and normal tests with exact results can check that. The answers of the model are not deterministic. You check them with a score over many examples.

Between the two parts, there is a small area that you can check exactly even with the real model. A category from a fixed list, an order ID that was copied from the ticket, and a tool that was called are either right or wrong. Anthropic recommends [automated checks with a clear result](https://platform.claude.com/docs/en/test-and-evaluate/develop-tests) wherever the task allows it.

```mermaid
flowchart TD
  A["A commit"] --> B["Unit tests, and contracts against the mock"]
  B --> C{"Has the prompt or the model changed?"}
  C -->|yes| D["Eval: many examples on the real model"]
  C -->|no| E
  D --> E["At night: contracts against the sandbox, integration tests"]
  E --> F["Before a release: integration tests once more"]
```

### Worked example

Here are five possible bugs. Which kind of test finds them first?

| Bug | Found by | Why not by the others |
|---|---|---|
| The loop allows four turns and not three | Unit | The mock and the real model often finish after two |
| Salesforce sends `status` and not `Status` | Contract, on the sandbox | Unit tests and the mock know only the old name |
| `CLAUDE_MODEL` has a typing error | Integration | A fake does not know which models exist |
| The network blocks `api.anthropic.com` | Integration | All others stay on the same computer |
| After a new prompt, 8 percent of the tickets get the wrong priority | Eval | Each single answer looks fine |

### In production

- **Speed decides which tests are run.** Our unit tests for the loop need less than a second. A test that takes ten minutes is run by nobody before a commit.
- **Integration tests need a switch.** Ours is `RUN_LIVE=1`. Without it, a developer would pay for each run, and the build would fail when the vendor has a bad day.
- **With the switch on, a missing setting must be a failure.** A nightly job that skips its tests is green too. After three months, somebody notices that it has never tested anything.
- **Keep the live tests few and cheap.** Two calls show that key, model, network and schemas work. A third adds nothing to that.

### Check yourself

@@hide A colleague adds `assert answer == "Your order has been shipped."` to a live test. What will happen?
It works today. Tomorrow Claude writes "Your order is on its way", and the build is red although nothing is broken. Check what must be exact, such as the called tool, and leave the wording to an eval.
@@end

@@hide All unit tests are green with a wrong API key. Is that a bug in the tests?
No. They answer another question. The key is checked by the integration tests, and that is one of the reasons to have them.
@@end

## Lesson 2. A fake Claude for the loop {#lesson-2}

### The idea

The tool loop from I1 has many rules: stop after some turns, run tools at the same time, never run a tool from a cut-off answer. To test them, you need Claude to behave in a certain way. You cannot order the real model to ask for tools five times in a row. A fake can do it.

**Think of a flight simulator.** Nobody waits for a real engine fire to find out whether the pilot knows the procedure. The instructor presses a button. The simulator does not have to fly. It has to show the pilot the right picture at the right moment.

Our `FakeClaude` gets a list of answers and gives them one after another. It also remembers each request. A test can then check both sides: what our code did with the answer, and what it sent next.

### Step by step

1. **Write the script.** `wants(("get_order", {"order_id": "ord_0001"}))` is an answer in which Claude asks for a tool. `says("Done.")` is a normal answer.
2. **Run the loop** with the fake as its client. The loop calls `client.messages.create()` and does not notice the difference.
3. **Check what is fixed.** The reason for stopping, the number of requests, the tools that ran, and the results that were sent back.

```mermaid
sequenceDiagram
  participant T as Test
  participant L as Our loop
  participant F as Fake Claude
  T->>F: script: wants get_order, then says Done.
  T->>L: run the loop with the fake
  L->>F: messages.create
  F-->>L: tool_use get_order
  L->>L: run the tool
  L->>F: messages.create with the tool_result
  F-->>L: Done.
  L-->>T: the result
  T->>T: check requests, tools, results and the reason for stopping
```

The fake returns real `Message` objects of the SDK. If you use simple dictionaries or your own class, the test passes with a shape that the SDK never gives you.

A common trap: the Python SDK uses a library called `httpx2` for its requests. Test tools for `httpx` replace another library and do not catch these calls. With a fake client, you do not need to know that.

### Worked example

Claude asks for an order in every turn, and never stops. The limit is three turns.

```python title="Input"
claude = FakeClaude(*[wants(("get_order", {"order_id": f"ord_000{n}"})) for n in range(5)])
go(claude, limits=Limits(turns=3))
```

```text title="Output"
AgentStopped: max_turns
requests to Claude: 3
tool calls that ran: 2
```

Why 2 and not 3? After the third answer, there is no further turn. Nobody would read the result of the third tool. The loop does not run it, and this matters if the tool writes something.

### Do the tests notice anything?

A test can run through all lines and check nothing. The way to find out is to **break the code and look at the tests**. This is called mutation testing. `break_it.py` does it for seven bugs. It copies your files, changes one line in the copy, and runs your tests on it:

```text title="With the one test that you get"
caught  Claude hears the internal error         test_a_broken_tool_is_reported_without_the_cause
caught  a failed tool looks like a success      test_a_broken_tool_is_reported_without_the_cause
MISSED  no limit for turns
MISSED  one turn too many
```

"MISSED" means that somebody could make this mistake tomorrow, and all tests would stay green.

### In production

- **A fake believes everything.** It accepts a request that the real API refuses with a `400`. That is why we also have the mock server, which knows the rules of the API, and the live tests.
- **Test at the edges.** "One turn too many" is found only if the test checks the exact number of requests.
- **Time is hard to test.** "Both lookups took less than 0.2 seconds" fails on a slow computer. Our test lets each lookup wait for the other one. If they run one after the other, they never meet.
- **You do not need a mutation for every line.** Use the method for rules that cost money or protect a customer.

### Check yourself

@@hide The fake returns `stop_reason: "max_tokens"` together with a complete tool call. Can that happen with the real API?
Yes, the answer can be cut off after the tool call, or in the middle of it. You cannot see from outside whether something is missing. The loop must not run the tool.
@@end

@@hide `break_it.py` reports that all seven bugs are caught. Is the loop correct?
No. It means that these seven mistakes would be noticed. The tests show errors that somebody has thought of.
@@end

## Lesson 3. A contract for each API that we do not own {#lesson-3}

### The idea

Our mock of Salesforce says `Status`, because we wrote `Status`. Our code reads `Status`, because we wrote that too. A test with both proves only that we agree with ourselves.

What we need is one description of the answer that is held against **both** systems: against the mock with every commit, and against the real sandbox every night. If the mock is right and the sandbox is not, Salesforce has changed. If the sandbox is right and the mock is not, our tests have been checking a world that does not exist.

**Think of a socket and a plug.** The standard says how far the holes are apart. It says nothing about the colour of the wall. The power company can paint the wall as it likes. If it moves the holes, your lamp stops working.

### Step by step

A contract is a [JSON Schema](https://json-schema.org/understanding-json-schema/reference/object) with three decisions:

1. **Only the fields that our code reads.** A Salesforce case has dozens of fields. We read three. If the others change, nothing happens to us.
2. **More fields are fine.** Vendors add fields all the time. The contract must stay green then. JSON Schema accepts them by default, so do not write `additionalProperties: false`.
3. **A missing field or another type is an error.** The message names the place, such as `$.records[0]`.

```mermaid
flowchart TD
  A["Get an answer from the API"] --> B{"At least one record?"}
  B -->|yes| C{"All fields that we read are there?"}
  B -->|no| X["Red. An empty page proves nothing"]
  C -->|yes| D{"Do they have the right type?"}
  C -->|no| Y["Red, with the place: $.records[0]"]
  D -->|yes| E["Green, even with new extra fields"]
  D -->|no| Z["Red, with the place"]
```

There is one more trap. An empty list has no wrong items, so every contract is fulfilled by a page without records. Ours asks for at least one with `minItems: 1`.

### Worked example

The mock sends a case with a renamed field:

```json title="Input"
{"done": true, "records": [{"Id": "500A", "Subject": "Login", "status": "New", "Priority": "High"}]}
```

```text title="Output"
$.records[0]: 'Status' is a required property
```

`Priority` is new, and nobody cares. The missing `Status` is reported with its place.

The errors must not quote the answer. A copy of the production system is a common source for a sandbox, and then real names are in there. The library writes messages such as `'asha@example.com' is not of type 'integer'`. Our function writes `$.amount: type must be 'integer'`.

### In production

- **Same contract, same function, other address.** `ask_salesforce(http)` does not know whom it asks. One test gives it a client for the mock, another one a client for the sandbox.
- **Keep the two as separate tests.** A single test that chooses its target from an environment variable tests the mock if somebody forgets the variable. It is green, and you believe that it was the sandbox.
- **A failed contract is no reason to repair the mock at once.** First find out who has changed. If you change the mock and the contract together, the alarm is off and the problem is still there.
- **A contract does not check the meaning.** If the vendor sends amounts in cents and not in rupees, an integer is still an integer.

### Check yourself

@@hide The vendor adds a field `status_v2`. Should the contract test fail?
No. We do not read the field, and `Status` is still there. A test that fails with every addition will be ignored after a few weeks.
@@end

@@hide The nightly test on the sandbox is red, and the test on the mock is green. What do you do first?
Read which field is named, and check with the vendor whether this is planned and when it reaches production. Then change our code so that it works with both versions, and after that the contract and the mock.
@@end

## Lesson 4. A span for each piece of work {#lesson-4}

### The idea

A log line says that something happened. It does not say what it belonged to. With ten tickets at the same time, the lines are mixed.

A **span** is a record with a start, an end, and a **parent**. The parent makes the difference. From it, a program can build a tree: this request was sent by this call, which belonged to this turn of the agent, which belonged to this ticket. All spans with the same trace ID are one [trace](https://opentelemetry.io/docs/concepts/signals/traces/).

**Think of the bill of a large repair shop.** It does not say "4 hours of work". It says: engine, 3 hours. Of these, 2 hours for removal, half an hour for waiting for a part, half an hour for the test. You see at once where the time went. The bill also has the number of the part, and it does not have your private phone calls.

### Use what is there

You do not have to write most of the spans. Libraries make them when a program has registered a **tracer provider**. Two that we use do this already:

- **The Anthropic SDK** makes [one span for each call](https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk), named `anthropic.messages.create`. It has the model, the tokens, the stop reason, the request ID and the error type.
- **FastAPI** makes [one span for each request](https://fastapi.tiangolo.com/advanced/opentelemetry/) that arrives, named after the route.

So the question is not "how do I trace a call to Claude?" but "what do these spans not know?"

| Missing | Why | Our span |
|---|---|---|
| Name and version of the prompt | The SDK sees a long text. It does not know that this is "triage" | `ask triage` |
| The cost | Prices are not part of the answer | `ask triage` |
| Each attempt | The SDK has [one span for the call, repeats included](https://platform.claude.com/docs/en/api/opentelemetry/spans) | `POST /v1/messages` |
| Our tools | The SDK makes tool spans only for its own tool runner, and we have our own loop | `execute_tool get_order` |
| The work of the worker | It is no web server | `process ticket` |

This is less code, and it stays correct when the SDK changes. It also avoids a mistake: if you make your own span with tokens around the span of the SDK, a dashboard that adds up all spans shows twice the tokens.

```mermaid
flowchart TD
  A["The webhook request. Span from FastAPI"] -->|is the parent of| B["process ticket. Our span"]
  B -->|is the parent of| C["ask triage. Our span, with prompt version and cost"]
  B -->|and of| X["invoke_agent refunds, with its own calls and tools"]
  C -->|is the parent of| D["anthropic.messages.create. Span from the SDK, with model and tokens"]
  D -->|is the parent of| E["POST /v1/messages. Our span, one for each attempt"]
```

### IDs yes, text no

A trace is copied to a monitoring system. Many people can open it, and it stays there for weeks. So a rule decides what may go in: **IDs, numbers, and names that we have chosen. Never text from a person or from the model.**

The SDK follows this by default. Its spans have [no prompts and no answers](https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk). The setting `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content` changes that, and you will see the effect in the lab.

There are two less obvious leaks:

- **Exceptions.** By default, OpenTelemetry writes the [message and the stack trace of an exception](https://opentelemetry.io/docs/languages/python/instrumentation/) into the span. A message such as `cannot refund for asha@example.com` is customer data. Our spans keep only the class name, such as `ToolError`.
- **Names from the model.** Claude can ask for a tool that does not exist. The name is then text from the model, and we write `unknown`.

How can you find out what Claude was told, if the prompt is not there? By its **version**. We calculate a short hash of the system prompt, the tool definitions and the output schema. The text is stored once in a file with this name. Each span only holds the 12 characters. Changing one word in a tool description gives another version, and that is right: Claude reads it too.

### Worked example

One call for the triage of a ticket. This is what three spans know together:

```text title="Three spans, from our own run against the mock"
  start seconds
   0.30    1.02        ask triage  [worker] prompt=e03005f1c798 cost=$0.002056
   0.30    1.02          anthropic.messages.create  [worker] status=200 stop=end_turn in=393 out=127 request=req_mock_0001
   0.30    1.01            POST /v1/messages  [worker] status=200 request=req_mock_0001
```

The outer span is ours and has prompt and price. The middle one comes from the SDK. The inner one is ours again and stands for one attempt. If Claude is overloaded, there are three of them, with pauses between.

### In production

- **A name must be a kind of work, not a single case.** `GET /orders/{order_id}` is a good name. With the real ID in the name, you have a million names, and no monitoring tool can group them. The ID goes into an attribute.
- **Use standard names for facts.** OpenTelemetry has [conventions for calls to language models](https://github.com/open-telemetry/semantic-conventions-genai), such as `gen_ai.usage.input_tokens`. Their status is still "Development", and names can change. There is no name for the cost, so ours is `resolvedesk.cost_usd`.
- **A trace is not a bill.** Spans can get lost, for example when a program is killed. For the invoice, use the [usage data in the Console](https://platform.claude.com/docs/en/manage-claude/opentelemetry).
- **Register the provider first.** Calls made before that have no span.
- **Personal data in the ticket itself** is a topic of its own. If you must keep a ticket in a log, remove the personal data first. You build this in E2.

### Check yourself

@@hide Why does a changed tool description give a new prompt version, although the system prompt is the same?
Claude reads the tool descriptions and decides with their help. If answers get worse on Monday, you want to see that something changed on Monday.
@@end

@@hide An SDK span says `input_tokens: 5000`, and our span around it says the same. The dashboard shows 10,000. What is the correction?
Remove the tokens from our span. Each number belongs in exactly one place. Our span holds only what the SDK does not know.
@@end

## Lesson 5. One ticket, one trace {#lesson-5}

### The idea

Inside one program, the parent of a new span is found automatically. Between programs, nothing is automatic. The worker takes a job from a database. It cannot know that a webhook put it there a moment ago in another process.

The solution is to **send the address of the current span along with the work**. The address has a standard format, the header [`traceparent`](https://www.w3.org/TR/trace-context/):

```text title="A traceparent"
00-6344a2743d74dea7f64ad50ea2770c70-8e75cc27291a45d7-03
```

The parts are the version, the ID of the trace, the ID of the span, and flags. The receiver makes its own span with this trace ID and this parent.

**Think of a parcel that changes trucks.** Each driver writes down their own times. That helps only because the same tracking number is on the parcel. If one driver sticks on a new number, you have two parcels: one that never arrived, and one that came from nowhere.

### Step by step

A ticket crosses four borders:

| From | To | How the address travels |
|---|---|---|
| Webhook endpoint | Worker | In a column `trace` of the job, because there is no request between them |
| Worker | Orders API | In the header `traceparent` of the request |
| Worker | Claude | The SDK sends the header [by default](https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk) |
| The customer's shop | Webhook endpoint | **Not at all.** We remove it |

The last line is a decision. FastAPI goes on with the trace of any caller who sends a `traceparent`. Between our own programs, that is what we want. At a public door, a stranger could then choose our trace IDs, put a thousand requests into one trace, or switch on recording for all of theirs. The standard describes this under [security considerations](https://www.w3.org/TR/trace-context/). Our public API removes the header, and the Orders API, which only our programs can reach, keeps it.

The header to Anthropic holds only IDs. With a destination set up in the Console, the [spans of the API](https://platform.claude.com/docs/en/manage-claude/opentelemetry) can join your trace. If your company does not want to send any of this outside, set `ANTHROPIC_OPEN_TELEMETRY_PROPAGATION=false`.

@@diagram trace

### Worked example

The ticket "Please refund INR 100 for ord_0021" on our mocks. Claude needs one second for each answer:

```text title="Shortened: without the inner spans of the calls to Claude"
trace 6344a2743d74dea7f64ad50ea2770c70: 4.4 s, 23 spans, 4 calls to Claude, $0.008747, 0 failed
  start seconds
   0.00    0.00    POST /v1/webhooks/tickets  [resolvedesk-api] status=202
   0.30    4.13      process ticket  [worker] attempt=1 job=done
   0.30    1.02        ask triage  [worker] prompt=e03005f1c798 cost=$0.002056
   1.32    3.11        invoke_agent refunds  [worker] stop=end_turn
   1.32    1.00          ask refunds  [worker] prompt=b128d898adbf cost=$0.003545
   2.33    0.08          execute_tool get_order  [worker] order=ord_0021
   2.33    0.08            GET /orders/{order_id}  [worker] status=200
   2.34    0.07              GET /v1/orders/{order_id}  [orders-api] status=200
   2.41    1.01          ask refunds  [worker] prompt=b128d898adbf cost=$0.001592
   3.41    0.01          execute_tool refund_order  [worker] order=ord_0021 inr=100
   3.42    0.01            POST /orders/{order_id}/refunds  [worker] status=201
   3.42    1.00          ask refunds  [worker] prompt=b128d898adbf cost=$0.001554
```

Read it from top to bottom. The webhook answered at once. The job waited 0.3 seconds in the queue. Four calls to Claude took almost all of the rest, and the two systems of our own less than 0.1 seconds.

The pair `GET /orders/{order_id}` and `GET /v1/orders/{order_id}` is one request, seen from both ends. The worker measured 0.08 seconds and the Orders API 0.07. If the first number is large and the second is small, the time was lost on the way.

### In production

- **Only the export changes.** In the lab, each program writes its spans into a file. In production, they go to a collector with a [batch processor and an OTLP exporter](https://opentelemetry.io/docs/languages/python/exporters/). In our code, that is one function.
- **Sampling.** With many requests, you keep only a part of the traces. If the decision is made [at the start](https://opentelemetry.io/docs/concepts/sampling/), it is cheap, and it does not know yet whether the ticket will fail. If it is made at the end, you can keep all failures, and you need a system that holds the spans until then.
- **Batches.** Our worker takes one job at a time, so the webhook can be the parent. If one worker span handles 50 messages from 50 traces, it has no single parent. OpenTelemetry uses [links](https://opentelemetry.io/docs/specs/semconv/messaging/messaging-spans/) for that.
- **Traces do not replace logs and numbers.** A trace explains one ticket. For "how many tickets failed today?", you need metrics. You build them in E6.

### Check yourself

@@hide A trace ends with `POST /v1/webhooks/tickets status=202`, and nothing comes after it. Name two possible reasons.
The job is still waiting or running, since a span is written when it ends. Or the address was not passed on, and the work is in another trace. Search for the event ID to find it.
@@end

@@hide Why does the job keep the address in a column, and not only the event ID?
You could search for the event ID in both traces. But only the parent makes one tree with one timeline. Then you also see how long the job waited in the queue.
@@end

## Code walkthrough {#code}

The tests are in `test_agent.py`, `contracts.py`, `test_contract.py` and `test_live.py`. All tools for traces are in `tracing.py`, which has 90 lines. The other files only got a few lines each.

### Three tests for the loop

@@code solution/test_agent.py#mine

- `len(claude.requests) == 3` finds "one turn too many". The reason alone would not: with four turns, it is also `max_turns`.
- `asyncio.Barrier(2)` lets nobody pass until two have arrived. With lookups one after the other, the first one waits for a second that never starts. After one second, it fails.
- The results must come back in the order of the calls, with the right IDs. If one is missing, the real API answers with a `400`.

**What breaks if you change it:** without `done == []` in the last test, a loop that runs the tool and then stops would pass. For `refund_order`, this would be real money.

### Check an answer against a contract

@@code solution/contracts.py#problems

`iter_errors` finds all errors, not only the first. If three fields were renamed, you see three lines.

**What breaks if you change it:** with `e.message` for every error, the output contains the values. A test log is often open to the whole company.

@@code solution/contracts.py#salesforce

The last two lines describe a rule between two fields: if `done` is false, there must be a link to the next page. Without that link, our code from the course starter would stop in the middle and report too few cases.

### The same question for the mock and the sandbox

@@code solution/test_contract.py#ask

The function gets a client that is already logged in. It checks the list and also a single order, since these are two different answers of the API.

@@code solution/test_live.py#sandboxes

**What breaks if you change it:** if you replace `setting("SF_URL")` with `os.getenv("SF_URL", "http://127.0.0.1:9004")`, a nightly job without settings tests the mock and is green.

### Start tracing

@@code solution/tracing.py#start

Each program calls this once at its start. Without `TRACE_DIR`, no provider is registered. All `span(...)` blocks then do nothing, and no test and no script has to know about traces.

For production, you would replace the exporter and the processor. We have not run these lines:

```python title="Production, needs the package opentelemetry-exporter-otlp-proto-http"
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace.export import BatchSpanProcessor

provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))  # address: OTEL_EXPORTER_OTLP_ENDPOINT
```

The batch processor sends many spans together in the background. The simple one in the lab writes each span at once. That is slow, and you lose less when a program is killed.

### One span

@@code solution/tracing.py#span

- `note` skips `None`. OpenTelemetry does not accept it as a value.
- `except BaseException` also catches a cancellation. A call that was stopped by a timeout is then marked too.
- `raise` stands at the end. A span only watches. It must never swallow an error.

**What breaks if you change it:** without the two settings that are `False`, the message of each exception is in the trace.

### Prompt version

@@code solution/tracing.py#prompt

The file is written only if it does not exist. After a year with 20 changes, you have 20 files and not a copy of the prompt in each of a million spans.

### Our span around the call

@@code solution/first_call.py#ask

@@code solution/first_call.py#call

`record` notes the cost in our span, and it comes before `finished`. A cut-off answer raises an error there, and it has cost money too.

### One span for each attempt

@@code solution/reliability.py#middleware

This is the middleware from I3. The SDK runs it for every attempt, so it is the right place. The new part is the `with` block. The SDK's own span shows the number of repeats. This one shows when they were, and what came back.

### One span for each tool

@@code solution/agent.py#tool

`answer_call` catches all errors, because Claude must get a result for each call. So no exception reaches the span. That is why `failed(...)` is called inside, with the class name.

**What breaks if you change it:** with `block.name` and not `name`, a text that a customer has put into Claude's mouth can become the name of a span.

### Give the address to the next program

@@code solution/tracing.py#carry

@@code solution/crm_client.py#attempt

The header is made **inside** the span. Outside, it would hold the address of the parent, and the span of the Orders API would hang one level too high. The header is added to the others: `Idempotency-Key` from I2 must stay, or a repeated refund would be paid twice.

### Take the address from the job

@@code solution/worker.py#work_on

`parent=job.trace` is the whole connection between two programs. The column was filled when the webhook stored the job. The old jobs in your database have no address. For them, the worker starts a new trace.

### Do not take it from strangers

@@code solution/app.py#public

`is_poll` leaves out the requests that ask for the state of a job. A shop asks every second, and these spans would bury the interesting ones.

## Guided lab {#lab}

You will write three tests in `test_agent.py`, two contracts in `contracts.py`, and the spans in `tracing.py`, `first_call.py`, `agent.py`, `crm_client.py`, `worker.py` and `app.py`. All places are marked with `TODO` and the number of the step.

### Step 1. Set up and measure

Unzip `I6_code.zip` and open a terminal in the `I6_code` folder.

@@shell
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q tests
@@windows
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q tests
@@end

If PowerShell blocks the activate script, run `Set-ExecutionPolicy -Scope Process RemoteSigned` in the same window and try again.

```text title="Expected last line"
43 failed, 32 passed, 1 skipped
```

Keep this **test terminal** in `I6_code`. Open a second one, the **lab terminal**, in `I6_code/starter`:

@@shell
cd starter
source ../.venv/bin/activate
python -m pytest -q test_agent.py
python break_it.py
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
python -m pytest -q test_agent.py
python break_it.py
@@end

```text title="Expected"
1 passed
caught  Claude hears the internal error         test_a_broken_tool_is_reported_without_the_cause
caught  a failed tool looks like a success      test_a_broken_tool_is_reported_without_the_cause
MISSED  no limit for turns
MISSED  one turn too many
MISSED  lookups one after the other
MISSED  one result is lost
MISSED  a cut-off answer is simply asked again
```

The one test is green, and five of seven bugs would go unnoticed.

### Step 2. Three tests for the loop

Read `fake_claude.py` first. It has 40 lines. Then write the three tests that are described in `starter/test_agent.py`. The function `go` runs the loop, and `results` gives you what was sent back to Claude.

Your target is `break_it.py`, not a green test. A test that passes at once has not shown you anything yet.

@@shell
python -m pytest -q test_agent.py
python break_it.py
@@windows
python -m pytest -q test_agent.py
python break_it.py
@@end

```text title="Expected: 4 passed, and every line begins with caught"
caught  no limit for turns                      test_stops_at_max_turns
caught  one turn too many                       test_stops_at_max_turns
caught  lookups one after the other             test_two_lookups_run_at_the_same_time
caught  one result is lost                      test_two_lookups_run_at_the_same_time
caught  a cut-off answer is simply asked again  test_a_cut_off_answer_runs_no_tool
```

In the test terminal, `python -m pytest -q tests/test_my_tests.py` runs the same check.

```text title="Expected last line"
8 passed
```

### Step 3. Two contracts

In `starter/contracts.py`, write the body of `problems`, and then `ORDER` and `SALESFORCE_PAGE`. `ORDERS_PAGE` is given and shows the form. In the test terminal:

@@shell
python -m pytest -q tests/test_contracts.py
@@windows
python -m pytest -q tests/test_contracts.py
@@end

```text title="Expected last line"
21 passed
```

Now play the administrator from the incident. Open `starter/mock_enterprise.py`, find `"Status": "New"` and change it to `"status": "New"`. In the lab terminal:

@@shell
python -m pytest -q test_contract.py
@@windows
python -m pytest -q test_contract.py
@@end

```text title="Expected, shortened"
>       assert asyncio.run(go()) == []
E         Left contains one more item: "$.records[0]: 'Status' is a required property"
1 failed, 1 passed
```

The test names the field and its place. **Undo the change** and run it again. You need `2 passed`.

### Step 4. Spans in one program

Fill in the four places for step 4:

1. `span` in `tracing.py`: no text of an exception in the span, only the class name.
2. `prompt_version` in `tracing.py`.
3. `record` in `first_call.py`: note the cost.
4. `run_tool` in `agent.py`: a span for each tool.

@@shell
python -m pytest -q tests/test_tracing.py tests/test_claude_spans.py tests/test_agent_spans.py
@@windows
python -m pytest -q tests/test_tracing.py tests/test_claude_spans.py tests/test_agent_spans.py
@@end

```text title="Expected last line"
22 passed
```

Now look at a real ticket. Open a third terminal in `starter`, the **server terminal**. `run_all.py` starts the Orders API, the mock of Claude, the API of ResolveDesk and the worker:

@@shell
cd starter
source ../.venv/bin/activate
python run_all.py
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
python run_all.py
@@end

If port 9002 is taken, set `MOCK_PORT` to another one. The script also uses 9001 and 9003.

**Optional, with the real Claude:** `python run_all.py --real` leaves out the mock and uses the key from your file `.env`. Each ticket costs money, so set a spend limit in the [Claude Console](https://platform.claude.com) first. The Orders API stays local, and the settings that begin with `MOCK_` do nothing. Nobody has run this with a real API for this course.

In the lab terminal, send a ticket. The two secrets belong to this lab and protect nothing:

@@shell
export RESOLVEDESK_KEY=dev-key
export WEBHOOK_SECRET=whsec_bGFiLW9ubHktc2VjcmV0LW5vdC1mb3ItcmVhbC11c2U=
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
python shop.py send ticket_701 "Please refund INR 100 for ord_0001. My mail is asha@example.com"
python shop.py poll evt_ticket_701
python show_trace.py
@@windows
$env:RESOLVEDESK_KEY="dev-key"
$env:WEBHOOK_SECRET="whsec_bGFiLW9ubHktc2VjcmV0LW5vdC1mb3ItcmVhbC11c2U="
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
python shop.py send ticket_701 "Please refund INR 100 for ord_0001. My mail is asha@example.com"
python shop.py poll evt_ticket_701
python show_trace.py
@@end

```text title="Expected from show_trace.py. Your IDs are different"
d441b670  POST /v1/webhooks/tickets                0.0 s, 1 spans, 0 calls to Claude, $0.000000, 0 failed
e6efdc21  process ticket                           0.1 s, 19 spans, 4 calls to Claude, $0.008747, 0 failed
2aab1060  POST /oauth/token                        0.0 s, 1 spans, 0 calls to Claude, $0.000000, 0 failed
60322ba6  GET /v1/orders/{order_id}                0.1 s, 1 spans, 0 calls to Claude, $0.000000, 0 failed
1c4b55a7  GET /v1/orders/{order_id}                0.0 s, 1 spans, 0 calls to Claude, $0.000000, 0 failed
1c106d72  POST /v1/orders/{order_id}/refunds       0.0 s, 1 spans, 0 calls to Claude, $0.000000, 0 failed
```

One ticket, six traces. Each program has recorded its own part, and nothing connects them. With two tickets at the same time, you could not tell which request to the Orders API belongs to which ticket.

Look at the worker's part with `python show_trace.py evt_ticket_701`. Take the `prompt=` value of a line `ask refunds` and open `traces/prompts/<value>.json`. This is what Claude was told, with all tool descriptions.

### Step 5. One trace for all programs

Fill in the five places for step 5: `traceparent` and `span` in `tracing.py`, `_attempt` in `crm_client.py`, `work_on` in `worker.py`, and `PublicAPI` in `app.py`.

@@shell
python -m pytest -q tests/test_ticket_trace.py
@@windows
python -m pytest -q tests/test_ticket_trace.py
@@end

```text title="Expected last line"
18 passed
```

Stop the server terminal with Ctrl+C. Start it again with a slower Claude:

@@shell
MOCK_DELAY=1 python run_all.py
@@windows
$env:MOCK_DELAY="1"
python run_all.py
@@end

@@shell
python shop.py send ticket_702 "Please refund INR 100 for ord_0021. My mail is asha@example.com"
python shop.py poll evt_ticket_702
python show_trace.py evt_ticket_702
@@windows
python shop.py send ticket_702 "Please refund INR 100 for ord_0021. My mail is asha@example.com"
python shop.py poll evt_ticket_702
python show_trace.py evt_ticket_702
@@end

```text title="Expected first line"
trace 6344a2743d74dea7f64ad50ea2770c70: 4.4 s, 23 spans, 4 calls to Claude, $0.008747, 0 failed
```

The tree is the one from [Lesson 5](#lesson-5), with 23 lines. The login `POST /oauth/token` still has a trace of its own. That is right: one login serves many tickets.

Now let Claude be overloaded for three requests:

@@shell
python mock_claude.py next 529 529 529
python shop.py send ticket_703 "The app does not work."
python shop.py poll evt_ticket_703
python show_trace.py evt_ticket_703
@@windows
python mock_claude.py next 529 529 529
python shop.py send ticket_703 "The app does not work."
python shop.py poll evt_ticket_703
python show_trace.py evt_ticket_703
@@end

```text title="Expected. Your pauses are different, since they are random"
trace f0d768a34f2bcb343aeb0f6847800a03: 3.6 s, 11 spans, 2 calls to Claude, $0.002026 or more, 6 failed
  start seconds
   0.00    0.00    POST /v1/webhooks/tickets  [resolvedesk-api] status=202
   0.20    1.43  !   process ticket  [worker] error=OverloadedError attempt=1 job=queued
   0.20    1.43  !     ask triage  [worker] error=OverloadedError prompt=e03005f1c798
   0.20    1.43  !       anthropic.messages.create  [worker] error=overloaded_error status=529 repeat=2 request=req_mock_0009
   0.20    0.00  !         POST /v1/messages  [worker] error=529 status=529 request=req_mock_0007
   0.66    0.00  !         POST /v1/messages  [worker] error=529 status=529 request=req_mock_0008
   1.62    0.00  !         POST /v1/messages  [worker] error=529 status=529 request=req_mock_0009
   2.64    1.00      process ticket  [worker] attempt=2 job=done
   2.64    1.00        ask triage  [worker] prompt=e03005f1c798 cost=$0.002026
   2.64    1.00          anthropic.messages.create  [worker] status=200 stop=end_turn in=383 out=126 request=req_mock_0010
   2.64    1.00            POST /v1/messages  [worker] status=200 request=req_mock_0010
```

You see three things from earlier modules at work: the SDK repeats with growing pauses (I3), the queue starts a second attempt (I4), and the customer notices nothing. The cost says "or more", because the failed call has no known cost.

### Step 6. Solve a case, and ask the real system once

**The case.** Stop the server terminal and start it with these settings:

@@shell
MOCK_DELAY=3 LEASE_SECONDS=10 python run_all.py
@@windows
$env:MOCK_DELAY="3"
$env:LEASE_SECONDS="10"
python run_all.py
@@end

@@shell
python shop.py send ticket_707 "Please refund INR 100 for ord_0101. My mail is asha@example.com"
python shop.py poll evt_ticket_707
python show_trace.py evt_ticket_707
@@windows
python shop.py send ticket_707 "Please refund INR 100 for ord_0101. My mail is asha@example.com"
python shop.py poll evt_ticket_707
python show_trace.py evt_ticket_707
@@end

This takes about 50 seconds. If `poll` gives up earlier, call it again. The customer gets this:

```text title="Expected last line of poll"
{"id": "evt_ticket_707", "status": "dead", "result": null, "problem": {"type": "error", "code": "timeout", "retry": true}}
```

Before you open the answer, find out from the trace alone: How many calls to Claude were paid? Why did each attempt end? What would you change?

@@hide Show the answer
```text title="The first line, and one line for each attempt"
trace a6270007499b557f8ea94848edc1c74b: 49.6 s, 71 spans, 15 calls to Claude, $0.018232 or more, 20 failed
   0.00    7.50  !   process ticket  [worker] error=TimeoutError attempt=1 job=queued
   8.51    7.50  !   process ticket  [worker] error=TimeoutError attempt=2 job=queued
  17.52    7.50  !   process ticket  [worker] error=TimeoutError attempt=3 job=queued
  28.53    7.50  !   process ticket  [worker] error=TimeoutError attempt=4 job=queued
  42.05    7.50  !   process ticket  [worker] error=TimeoutError attempt=5 job=dead
```

Every attempt ends after exactly 7.50 seconds. An overloaded system would give different times. A number that repeats like this is a limit of our own: the worker stops after three quarters of its lease, and 0.75 × 10 is 7.5. The ticket needs four calls of 3 seconds. It can never finish, and each new attempt starts from the beginning and pays again.

Ten calls were completed, two for each attempt. The third was cut off each time. It has no known cost, and the real API may still charge for it.

The correction is a longer lease. More attempts would only cost more. A longer timeout for the calls would change nothing. This is the case of the customer in the incident, and with the trace it takes two minutes.
@@end

**The live test.** Without its switch, it does nothing:

@@shell
python -m pytest -q test_live.py
@@windows
python -m pytest -q test_live.py
@@end

```text title="Expected last line"
4 skipped
```

Your lab terminal still points to the mock, so you can try the switch for free:

@@shell
export ANTHROPIC_API_KEY=not-a-real-key
RUN_LIVE=1 python -m pytest -q -s test_live.py -k claude
RUN_LIVE=1 CLAUDE_MODEL=claude-sonnet-5-66 python -m pytest -q test_live.py -k claude
RUN_LIVE=1 python -m pytest -q test_live.py -k salesforce
@@windows
$env:ANTHROPIC_API_KEY="not-a-real-key"
$env:RUN_LIVE="1"
python -m pytest -q -s test_live.py -k claude
$env:CLAUDE_MODEL="claude-sonnet-5-66"
python -m pytest -q test_live.py -k claude
Remove-Item Env:CLAUDE_MODEL
python -m pytest -q test_live.py -k salesforce
Remove-Item Env:RUN_LIVE
@@end

```text title="Expected: the important line of each run"
2 passed, 2 deselected
anthropic.NotFoundError: 404 model: claude-sonnet-5-66 (..., type: not_found_error)
AssertionError: RUN_LIVE=1, but SF_URL is not set
```

The second run shows a mistake that no unit test can find. The third shows that a missing setting is a failure.

**Optional, costs money:** open a new terminal with your real key and without `ANTHROPIC_BASE_URL`, and run the first command there. The test prints `asking https://api.anthropic.com`, so you can see where it went. A triage call with about 400 input and 130 output tokens costs around 0.2 cents with the [prices of Claude Sonnet 5.6](https://platform.claude.com/docs/en/about-claude/pricing). The second test stops when it has spent 2 cents.

**Everything together**, in the test terminal:

@@shell
python -m pytest -q tests
@@windows
python -m pytest -q tests
@@end

```text title="Expected last line"
75 passed, 1 skipped
```

The skipped file belongs to the challenge.

## Break it on purpose {#break}

Start `run_all.py` again before each failure, with the settings that are given. Undo each change afterwards.

### Failure 1. The customer in the trace

Stop the server terminal and start it with the setting that stores prompts and answers:

@@shell
ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content python run_all.py
@@windows
$env:ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE="content"
python run_all.py
@@end

Send `ticket_705` with "Please refund INR 100 for ord_0061. My mail is asha@example.com". Then search the trace files:

@@shell
grep -o "asha@example.com" traces/*.jsonl | sort | uniq -c
@@windows
Select-String -Path traces\*.jsonl -Pattern "asha@example.com" -AllMatches | ForEach-Object { $_.Matches } | Measure-Object
@@end

**Symptom:** the address is there four times, once for each call to Claude. No program reports an error.

**Diagnosis:** the loop sends the ticket again in each turn, so each span has a copy. In a monitoring tool, these copies are outside your rules for deletion and access. **Correction:** remove the setting, and delete the traces that were recorded with it. In code, the client option `open_telemetry` [takes precedence over the environment](https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk). With it, nobody can switch content on with a variable.

On Windows, remove the setting with `Remove-Item Env:ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE`.

### Failure 2. Repair the mock, and silence the alarm

Imagine that the contract test is red, and somebody "repairs" it. Change `"Status": "New"` to `"status": "New"` in `starter/mock_enterprise.py`. In `starter/contracts.py`, change `Status` to `status` in both places of `SALESFORCE_PAGE`.

@@shell
python -m pytest -q test_contract.py
@@windows
python -m pytest -q test_contract.py
@@end

```text title="Expected last line"
2 passed
```

**Symptom:** none, and this is the problem. The mock and the contract agree with each other, and the real system still says `Status`.

Now let a "sandbox" answer. The `solution` folder has the unchanged mock. Start it in a new terminal with the environment activated:

@@shell
cd solution
python -m uvicorn mock_enterprise:app --port 9004
@@windows
cd solution
python -m uvicorn mock_enterprise:app --port 9004
@@end

@@shell
RUN_LIVE=1 SF_URL=http://127.0.0.1:9004 SF_TOKEN=not-a-real-token python -m pytest -q test_live.py -k salesforce
@@windows
$env:RUN_LIVE="1"; $env:SF_URL="http://127.0.0.1:9004"; $env:SF_TOKEN="not-a-real-token"
python -m pytest -q test_live.py -k salesforce
Remove-Item Env:RUN_LIVE
@@end

```text title="Expected, shortened"
E         Left contains one more item: "$.records[0]: 'status' is a required property"
1 failed, 3 deselected
```

**Diagnosis:** only a system that we have not written can tell us that we are wrong. **Correction:** undo both changes, and ask the vendor before you touch a contract.

### Failure 3. A worker dies

Start the servers with `MOCK_DELAY=2`. `run_all.py` prints the process ID of the worker. Send `ticket_706` with "Please refund INR 100 for ord_0081." and kill the worker about three seconds later:

@@shell
kill -9 70597
python show_trace.py evt_ticket_706
@@windows
Stop-Process -Id 70597 -Force
python show_trace.py evt_ticket_706
@@end

Use your own number in place of `70597`.

```text title="Expected"
trace a425b7a5431de46b3f1855b24abd9aaa: 2.5 s, 4 spans, 1 calls to Claude, $0.002056, 0 failed
  start seconds
   0.00    0.00    POST /v1/webhooks/tickets  [resolvedesk-api] status=202
   0.43    2.02    (parent missing) ask triage  [worker] prompt=e03005f1c798 cost=$0.002056
   0.43    2.02      anthropic.messages.create  [worker] status=200 stop=end_turn in=393 out=127 request=req_mock_0001
   0.43    2.01        POST /v1/messages  [worker] status=200 request=req_mock_0001
```

**Symptom:** "0 failed", and yet the ticket is not done. A span has a parent that does not exist.

**Diagnosis:** a span is written when it **ends**. The span `process ticket` never ended. A missing parent is therefore a sign that a program has died. **Correction:** none is needed. Wait 20 seconds and call `poll` and `show_trace.py` again:

```text title="Expected, shortened"
trace a425b7a5431de46b3f1855b24abd9aaa: 28.9 s, 26 spans, 5 calls to Claude, $0.008360, 0 failed
  20.71    8.16      process ticket  [worker] attempt=2 job=done
  26.86    0.01          execute_tool refund_order  [worker] order=ord_0081 inr=100
```

The lease ran out, and a new worker took the job. There is exactly one refund. If your own viewer hides spans without a parent, you would never see the first attempt.

## Challenge: where did the time go? {#challenge}

A trace with 71 spans is long. The first question is usually simple: which kind of work took the time? You cannot just add up the seconds. `process ticket` contains everything below it, and the sum would be several times too large.

Write one function in `starter/where_time_went.py`:

```python title="The interface"
def where(spans: list[Span]) -> list[tuple[str, float]]: ...
```

It gets the spans of one trace and gives pairs of a name and its seconds, the largest first.

Rules:

1. A span counts only for its **own time**: the time in which none of its children was running.
2. Children can run at the same time. The time that they share counts once.
3. A child can start before its parent or end after it. The worker runs long after the webhook has answered. Only the part inside the parent reduces the time of the parent.
4. Spans with the same name are added up.
5. The entry `waiting` holds the time in which no span of the trace was running, for example in the queue or between two attempts.

Let the program print the entries with at least 0.01 seconds:

```text title="python where_time_went.py evt_ticket_702"
   4.02 s  POST /v1/messages
   0.30 s  waiting
   0.07 s  GET /v1/orders/{order_id}
   0.02 s  GET /orders/{order_id}
```

Test with `python -m pytest -q tests/test_where_time_went.py`. You need `6 passed`.

@@hide Hint 1: one helper for everything
Write a function that gets a list of pairs (start, end) and returns how many seconds are covered by at least one of them. Sort the pairs. Go through them, and remember the latest end so far.
@@end

@@hide Hint 2: the parent
The own time of a span is its length minus the covered time of its children. Before you call the helper, cut each child to the time of the parent: `max` of the two starts, `min` of the two ends. A child that is completely outside then has an end before its start. Your helper must count it as zero.
@@end

@@hide Hint 3: waiting
Take the whole trace, from the first start to the last end, as if it were one large parent. All spans are its children. What is not covered is waiting time.
@@end

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the important parts are shown in the [code walkthrough](#code). Check the supplied version from the `I6_code` folder with:

@@shell
python -m pytest -q tests --target solution
@@windows
python -m pytest -q tests --target solution
@@end

```text title="Expected last line"
81 passed
```

@@hide Show the full `test_agent.py` and `fake_claude.py`
@@code solution/test_agent.py
@@code solution/fake_claude.py
@@end

@@hide Show the full `contracts.py`, `test_contract.py` and `test_live.py`
@@code solution/contracts.py
@@code solution/test_contract.py
@@code solution/test_live.py
@@end

@@hide Show the full `tracing.py`
@@code solution/tracing.py
@@end

@@hide Show the full `first_call.py` and `agent.py`
@@code solution/first_call.py
@@code solution/agent.py
@@end

@@hide Show the full `crm_client.py`, `worker.py` and `app.py`
@@code solution/crm_client.py
@@code solution/worker.py
@@code solution/app.py
@@end

@@hide Show the supplied scripts `break_it.py`, `show_trace.py` and `run_all.py`
@@code solution/break_it.py
@@code solution/show_trace.py
@@code solution/run_all.py
@@end

@@hide Show the challenge solution
@@code solution/where_time_went.py

- **The result adds up.** If no children run at the same time, all entries together are the length of the trace.
- **It is not the only way to look at it.** With two lookups at the same time, both own times count, and the sum is larger than the trace. For "what should I make faster?", you need the longest chain and not the sum.
- **It is slow for large traces.** For each span, it looks at all others. With 71 spans, nobody notices. With 100,000, build a dictionary of the children first.
@@end

@@hide Show the tests
@@code tests/test_my_tests.py
@@code tests/test_contracts.py
@@code tests/test_tracing.py
@@code tests/test_claude_spans.py
@@code tests/test_agent_spans.py
@@code tests/test_ticket_trace.py
@@code tests/test_show_trace.py
@@code tests/test_where_time_went.py
@@end

## Common mistakes {#mistakes}

### The exact words of an answer

```python title="Wrong"
assert run.text == "Your order ord_0042 has been shipped."
```

The model may say the same thing in other words. The test fails without a bug, and after the third time nobody looks at it anymore.

```python title="Right"
assert ("get_order", {"order_id": "ord_0042"}) in [(call.name, call.input) for call in run.calls]
```

Check what must be exact. For the quality of the text, use an eval.

### Live tests that skip silently

```python title="Wrong"
@pytest.mark.skipif(not os.getenv("SF_URL"), reason="no sandbox")
```

If the secret is missing in the nightly job, the job is green and has tested nothing.

```python title="Right"
pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="set RUN_LIVE=1")
assert os.getenv("SF_URL"), "RUN_LIVE=1, but SF_URL is not set"
```

One switch decides whether the tests run. After that, everything that is missing is a failure.

### A contract that forbids new fields

```python title="Wrong"
{"type": "object", "properties": {...}, "additionalProperties": False}
```

The vendor adds a field, and your build is red. For the input of our own API, this rule can be right. For the answers of others, it is not.

```python title="Right"
{"type": "object", "required": ["Id", "Subject", "Status"], "properties": {...}}
```

### The error message in the span

```python title="Wrong"
with tracer.start_as_current_span("refund"):
    raise ValueError(f"cannot refund for {email}")
```

By default, the message and the stack trace go into the span.

```python title="Right"
with tracer.start_as_current_span("refund", record_exception=False, set_status_on_exception=False):
    ...  # and note only type(e).__name__
```

### The ID in the name

```python title="Wrong"
with span(f"GET /orders/{order_id}"):
```

Every order gets a kind of work of its own. No tool can tell you the average time.

```python title="Right"
with span("GET /orders/{order_id}", {"resolvedesk.order_id": order_id}):
```

### A second span with the same tokens

```python title="Wrong"
with span("chat", {"gen_ai.usage.input_tokens": usage.input_tokens}):  # around a call that the SDK records already
```

The sum over all spans is twice the truth. We made this mistake while writing this module: the trace showed 8 calls, and there were 4.

```python title="Right"
with span("ask triage", {"gen_ai.prompt.version": version}):  # only what the SDK does not know
```

## Interview questions {#interview}

Answer aloud first, in about 60 seconds. Then compare.

@@interview

## Quiz {#quiz}

@@quiz

## One-page summary {#summary}

### Key rules

1. Split the system: exact tests for our code, scores over many examples for the model.
2. Unit tests use a fake client and no network. They run with every commit.
3. Break the code on purpose. A test that never fails protects nothing.
4. A contract has only the fields that we read. More fields are fine, missing ones are not.
5. The same contract checks the mock with every commit and the sandbox every night.
6. With the live switch on, a missing setting is a failure and not a skip.
7. First use the spans that your libraries make. Add only what they do not know.
8. A span holds IDs, numbers and names that we chose. It holds no text from a person or a model.
9. A prompt has a version: a hash of system prompt, tools and output schema.
10. Between programs, the address of the trace must travel: in a header, or in the job.
11. A public door does not accept trace addresses from strangers.
12. A span is written when it ends. A missing parent means that a program has died.

### Decision table

| Situation | Do this |
|---|---|
| You changed the tool loop | Unit tests with `FakeClaude`, then `break_it.py` |
| You connect a new external API | A contract, the mock, and a sandbox test |
| You changed the prompt or the model | An eval (E4), and one live test |
| You changed a key, a region or a firewall | The live tests |
| Mock green, sandbox red | Ask the vendor. Then change the code, and the mock last |
| Mock red, sandbox green | The mock is wrong. Repair it |
| A wrong answer to a customer | Find the trace by ticket ID, then the prompt version and the tool calls |
| A slow ticket | `where_time_went.py`, then the tree |
| The same duration in every failed attempt | Look for a limit of your own |
| Client span long, server span short | The time was lost on the way or in a queue |
| "(parent missing)" | A program was killed, or the span is not finished yet |
| Two traces for one ticket | The address was not passed on |
| Somebody wants prompts in the traces | Use the prompt version. Real text needs a decision about access and deletion |
| Too many traces | Sampling. Keep the failed ones if your collector can decide at the end |

### Commands

| Task | Command |
|---|---|
| Test the loop | `python -m pytest -q test_agent.py` |
| Test the tests | `python break_it.py` |
| Contracts on the mocks | `python -m pytest -q test_contract.py` |
| Live tests for Claude | `RUN_LIVE=1 python -m pytest -q -s test_live.py -k claude` |
| Start all programs | `python run_all.py` |
| Newest traces | `python show_trace.py` |
| One ticket | `python show_trace.py evt_ticket_701` |
| Where the time went | `python where_time_went.py evt_ticket_701` |
| Overload the mock of Claude | `python mock_claude.py next 529 529 529` |
| Record traces of any script | Set `TRACE_DIR=traces`, if the script calls `start_tracing` |

## Project step {#project}

1. Copy these files from `starter/` into your `resolvedesk` folder. They replace existing ones: `agent.py`, `app.py`, `crm_client.py`, `first_call.py`, `jobs.py`, `order_tools.py`, `orders_api.py`, `receipt.py`, `refund_tools.py`, `reliability.py`, `triage.py`, `worker.py` and `test_contract.py`.
2. Copy the new files too: `tracing.py`, `contracts.py`, `fake_claude.py`, `test_agent.py`, `test_live.py`, `break_it.py`, `show_trace.py` and `run_all.py`. If you still have the `test_agent.py` of the course starter, replace it. It was written for an older version of `run_agent`.
3. Copy `conftest.py` and all `test_*.py` files from `tests/` into `resolvedesk/tests_f3`. The new `conftest.py` replaces the old one. Leave out `test_where_time_went.py` if you have not solved the challenge. If you have, copy `where_time_went.py` as well.
4. Add `opentelemetry-sdk==1.46.2` and `jsonschema==4.26.0` to your `requirements.txt`, and install them.
5. Add `traces/` to your `.gitignore`. Traces hold no texts, but they do hold order IDs.
6. Run `python -m pytest -q` inside `resolvedesk`. The expected last line is `704 passed, 4 skipped`. The four are the live tests. The challenges of I4, I5 and this module add 9, 16 and 6 passed tests.

Your existing `jobs.db` stays. The new column is added when a program opens it.

What changed compared with the old files:

| Old | New | Why |
|---|---|---|
| `test_agent.py` of the starter replaced the reply with a simple object | `FakeClaude` returns real `Message` objects | The loop needs usage and request ID |
| `test_contract.py` chose mock or sandbox by a variable | Two tests in two files | A forgotten variable tested the mock |
| It printed the message of the library | It prints the path, and no value | A sandbox can hold customer data |
| `test_app.py` failed when it was run alone | `conftest.py` sets a default login | A test must not depend on another one |
| Log lines in three programs | One trace for each ticket | Nobody wants to compare clocks |

### Done when

@@checklist
Unit tests run without internet
break_it.py reports no MISSED line
A renamed field in the mock is caught by a test that names the field
The nightly tests fail if a setting is missing
One ticket gives one trace with webhook, worker, Claude and Orders API
I can find the prompt version and the tool calls for any answer
The text of a prompt can be found by its version
No name, address or ticket text is in the trace files
A traceparent from outside does not change our trace
A killed worker is visible in the trace
I can explain why all attempts of a ticket took exactly 7.5 seconds
python -m pytest -q passes inside resolvedesk
@@end

**Next:** I7. The contract for Salesforce covers three fields and one query. Real companies have Salesforce, ServiceNow, Jira and SAP at the same time, each with its own login, paging and rules for writing. You will connect them behind one interface.
