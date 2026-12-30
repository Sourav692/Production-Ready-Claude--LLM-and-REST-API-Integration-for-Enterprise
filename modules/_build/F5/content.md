## Overview {#overview}

So far your Claude code runs in a terminal. Now other programs should use it. You will put triage behind an HTTP endpoint, and add a second endpoint that shows a reply while Claude is still writing it. The hard part is the ending: a stream can stop in the middle and look finished.

| | |
|---|---|
| **You will be able to** | Serve many callers at once with async code. Share one Claude client. Turn every failure into a small, documented error contract. Stream text as events. Make sure that half an answer is never treated as a whole one. |
| **Before you start** | Modules F1 to F4. You need status codes and FastAPI (F1), bearer tokens (F2), `stop_reason` and the mock (F3), and `triage()` (F4). |
| **Time** | About 5 hours: 2 for the lessons, 90 minutes for the lab, 40 minutes for the challenge, 50 minutes for the interview questions and quiz. |
| **Cost** | Nothing. The lab runs against the mock, which has learned to stream. One optional step calls the real API. |
| **ResolveDesk milestone** | Part of Project v1: the triage endpoint and the streaming reply endpoint. |

Words used throughout:

- **Event loop:** the part of an async Python program that switches between waiting tasks. It does one thing at a time.
- **Stream:** a response that arrives in pieces over one open connection.
- **SSE (server-sent events):** a simple text format for such pieces. Each event is a line that starts with `data:`, followed by an empty line.
- **Time to first token (TTFT):** how long a person looks at an empty box before the first words appear.

## The problem {#problem}

This is an invented incident. You will reproduce the main parts in the lab.

A shop connects its help desk to a small Claude service. Support staff click "Draft a reply", and the text appears word by word. Everybody likes it.

On a busy Monday, Claude's servers are overloaded for a few minutes. One stream breaks after the words "You will get a full refund". The next words would have been "only if the parcel was returned". The page shows a green tick, because the connection closed without an error. A colleague presses "Send".

At the same time the whole service stops answering. Even the health check fails. Someone had added a convenient call with the normal `Anthropic()` client to an `async def` function. The load balancer restarts the service, all open streams break, and the help desk tries every request again.

| What happened | Missing idea | Lesson |
|---|---|---|
| One slow call froze every user | A blocking call stops the event loop | 1 |
| Requests hung for minutes and piled up | One shared client, one total deadline | 2 |
| The help desk repeated requests that could never work | An error contract that says whether to try again | 3 |
| People stared at an empty box and clicked twice | Stream long texts | 4 |
| Half a sentence was sent to a customer | Only `done` means complete | 5 |

## Lesson 1. Waiting without blocking {#lesson-1}

### The idea

A call to Claude takes seconds, and your program spends almost all of that time waiting. While it waits for one answer, it could send ten other requests. Async code does that. At every `await`, a function says: "I am waiting now, somebody else may run."

The event loop runs one function at a time. If a function waits **without** `await`, nobody else runs. No other request, no health check, no stream.

**Think of a waiter.** A good waiter takes an order to the kitchen and serves other tables until the bell rings. A waiter who stands at the kitchen door until the food is ready serves one table, and the other guests cannot even order.

### Step by step

1. A request arrives. FastAPI calls your `async def` function.
2. The function sends its request to Claude and reaches `await`.
3. The event loop starts the next function that is ready.
4. Claude's answer arrives. The first function continues after its `await`.

| Your function | What FastAPI does | Safe with a blocking call? |
|---|---|---|
| `async def` with `await` | Runs it on the event loop | No |
| plain `def` | Runs it [in a separate thread](https://fastapi.tiangolo.com/async/) | Yes, but the number of threads is limited |

### Worked example

`blocking.py` sends three requests at once. The mock takes 5 seconds for each. A "heartbeat" wants to run every 0.05 seconds and stands for all other work in the server.

```python title="The two versions"
async def right(client: AsyncAnthropic) -> None:
    await client.messages.create(**REQUEST)

async def wrong(client: Anthropic) -> None:
    client.messages.create(**REQUEST)  # no await: nothing else can run until the answer is here
```

```text title="Output"
AsyncAnthropic three answers after  5.0 s, longest silence of the server  0.1 s
Anthropic      three answers after 15.0 s, longest silence of the server 15.1 s
```

The word `async` in front of `wrong` changes nothing. Only `await` gives the others a turn.

### Interactive: one slow call, three callers

Move the time. Then change the client and watch the health check.

@@diagram loop

### In production

- **Blocking hides well.** `time.sleep`, `requests.get`, a normal database driver and a large PDF parser all block. Use an async version, or move the work to a thread with `await asyncio.to_thread(...)`.
- **You will not see it with one user.** Test with several callers at once. The lab's `load.py` does.
- **Async does not make Claude faster.** One answer takes as long as before. You serve more people with one process.
- **More at once also means more tokens per minute.** Your [rate limits](https://platform.claude.com/docs/en/api/rate-limits) stay the same. The challenge puts a cap on simultaneous calls.

### Check yourself

@@hide Your handler is a plain `def` and uses the normal `Anthropic()` client. Is that a bug?
No. FastAPI runs it in a thread, and the event loop stays free. Each waiting call occupies one thread, and once all threads are busy, new requests queue up. For many long calls, async is the better choice.
@@end

@@hide The health check fails whenever a large export runs, although the CPU is almost idle. What do you suspect?
A blocking wait inside an `async def`, such as a normal HTTP client or database driver. The program does nothing, but it does not give the event loop back either.
@@end

## Lesson 2. One client, one deadline {#lesson-2}

### The idea

Opening a secure connection takes several round trips. A client keeps connections open and uses them again. This store is the **connection pool**. If you create a new client for each request, you build and throw away the pool each time.

So the client belongs to the program, and not to the request. FastAPI has a place for such things: the [lifespan](https://fastapi.tiangolo.com/advanced/events/) function. Code before `yield` runs once at the start, code after it once at the end.

**Think of a phone line to a supplier.** An office keeps one line open for everyone. It does not have a line installed for each question and removed after the answer.

### Step by step

1. At the start, read the settings. If one is missing, **do not start**. A service that starts without its key fails later, in front of a customer.
2. Create one `AsyncAnthropic` client and keep it in `app.state`.
3. Give each request a **total deadline**. The SDK's `timeout` counts for one attempt.
4. At the end, `async with` closes the client and its connections.

```mermaid
flowchart TD
  A["The service starts"] --> B{"Are all settings there?"}
  B -->|yes| C["Create one AsyncAnthropic client"]
  B -->|no| X["Do not start"]
  C --> D["Serve requests, each with a total deadline"]
  D --> E["The service stops and closes the client"]
```

### Worked example

How long can one triage take in the worst case?

| Layer | Attempts | Longest wait |
|---|---|---|
| One request, `timeout=60` | 1 | 60 s |
| Repetitions by the SDK, `max_retries=2` | 3 | 180 s and the pauses |
| One repair from F4 | 2 × 3 = 6 | 360 s and the pauses |

Nobody waits six minutes. The caller gives up, asks again, and now two requests run. One line sets a limit for everything together:

```python title="A deadline for the whole job"
async with asyncio.timeout(TRIAGE_SECONDS):  # 90
    return await triage(request.app.state.claude, body.text)
```

After 90 seconds, Python cancels whatever is running inside, and the caller gets a `504`.

### In production

- **Deadlines get shorter toward the bottom.** If the help desk waits 100 seconds, your service has to give up before that. Otherwise you pay for answers that nobody reads.
- **A timeout is not a refund.** Claude may have finished the work. For triage, asking again is safe, because it changes nothing. For a refund it is not (module I2).
- **Several processes have several clients.** With `uvicorn --workers 4`, each worker runs the lifespan function. That is fine for connections. A counter in memory, however, then exists four times.
- **Every call costs money, so the door needs a lock.** Our service accepts one secret key, sent as a bearer token by the help desk's **server**. Never put this key into a web page, where every visitor can read it. The key says which program is calling. It does not say which person.

### Check yourself

@@hide Why does `os.environ["RESOLVEDESK_KEY"]` suit us better than `os.getenv("RESOLVEDESK_KEY", "")`?
The first stops the program at the start and names the missing setting. The second starts it with an empty key. Depending on the comparison, that means nobody can log in, or everybody.
@@end

@@hide A colleague sets `timeout=60` and `max_retries=2` and promises "at most one minute". What is wrong?
The timeout is for one attempt. Three attempts can take three minutes, plus pauses. Only a deadline around everything keeps the promise.
@@end

## Lesson 3. An error contract {#lesson-3}

### The idea

Your callers do not care that Claude returned a `529`. They need two facts: what should I tell the person, and is it worth trying again? An **error contract** is a short, fixed list of answers to these questions. The details go to your log.

**Think of a hotel reception.** "Your room is ready in ten minutes" or "Please talk to the manager" helps a guest. The repair report of the boiler does not, and it is none of their business.

### Step by step

ResolveDesk knows four problems:

| Status | `code` | Meaning | `retry` |
|---|---|---|---|
| `502` | `needs_person` | Claude answered, but the answer is not usable | false |
| `503` | `busy` | Temporary: overloaded, rate limit, connection lost | true |
| `504` | `timeout` | It took too long | true |
| `500` | `our_fault` | Our request, key or spend limit is wrong | false |

The first two problems can come before any of these. FastAPI answers `401` for a missing key and `422` for a ticket that is empty or too long. Neither reaches Claude, and neither costs anything.

1. Give all four problems the same shape, a Pydantic class.
2. Write **one** function that maps an exception to a problem.
3. Register it for all endpoints with `exception_handlers`.
4. Name the statuses in the OpenAPI documentation with `responses`.
5. Log the cause. Send only the code.

```mermaid
flowchart TD
  A["A ticket arrives"] --> B{"Key and ticket valid?"}
  B -->|yes| C["Ask Claude"]
  B -->|no| X["401 or 422, and no cost"]
  C --> D{"What went wrong?"}
  D -->|nothing| E["200 and the labels"]
  D -->|the answer is not usable| F["502 needs_person"]
  D -->|overloaded, connection lost| G["503 busy, retry"]
  D -->|too slow| H["504 timeout, retry"]
  D -->|our request, key or spend limit| I["500 our_fault"]
```

### Worked example

Claude is overloaded, and all three attempts of the SDK fail:

```text title="What the caller gets"
HTTP/1.1 503 Service Unavailable
retry-after: 10

{"type":"error","code":"busy","retry":true}
```

```text title="What your log says"
claude failed error=OverloadedError status=529 request_id=req_mock_0004 seconds=1.2
resolvedesk failed code=busy cause=OverloadedError
```

With the request ID, you or Anthropic's support can find the call. The caller cannot do anything with it and does not see it.

### In production

- **A `429` is not always temporary.** If your organization reaches its spend limit, the SDK raises `EnforcedSpendLimitReachedError`, a kind of rate limit error. Waiting ten seconds does not help. We report `our_fault`, and somebody has to act.
- **Do not pass Claude's status on.** Claude's `401` means that **our** key is wrong. If the help desk receives a `401`, it asks its user to log in again.
- **Retries multiply.** The SDK already tries three times. If the help desk also tries three times, a bad minute at Claude means nine requests for each click. Let one layer repeat, with pauses that grow (module I3).
- **An unknown exception stays a plain `500`.** Do not catch `Exception` to hide it. FastAPI logs the full trace, and you want to see it.

### Check yourself

@@hide Why is an answer that was cut off at `max_tokens` a `502` with `retry: false`, and not a `503`?
The same request meets the same limit and usually fails in the same way. Trying again only costs money. Somebody has to look at the ticket or at the limit.
@@end

@@hide The log says `cause=AuthenticationError`. The help desk saw `our_fault`. Who has to act?
You do. The key for the Claude API is missing, wrong or was revoked. No user of the help desk can fix that, and trying again is pointless.
@@end

## Lesson 4. Streaming {#lesson-4}

### The idea

A reply of 300 words takes many seconds. Without streaming, a person looks at an empty box until the last word is written. With [streaming](https://platform.claude.com/docs/en/build-with-claude/streaming), each piece is sent as soon as it exists. The whole reply is not finished sooner. It **feels** faster, and the person can stop reading and cancel early.

**Think of subtitles at a live event.** They appear while the speaker is talking. The speech takes just as long, but nobody has to wait for the transcript.

### Step by step

Two streams run one after the other. Claude sends its events to your service, and your service sends its own, simpler events to the caller:

| Claude sends | Your service sends |
|---|---|
| `message_start` with the input tokens | |
| `content_block_start` for thinking, `ping` | `: ping` after 15 quiet seconds |
| `content_block_delta` with a piece of text | `{"type":"delta","text":"..."}` |
| `message_delta` with `stop_reason` and the final token count | |
| `message_stop` | `{"type":"done"}`, if the answer passed the check |
| `error` | `{"type":"error","code":"busy","retry":true}` |

Why not pass Claude's events on? Your callers would depend on another company's format, and would have to know the rules for `stop_reason`.

FastAPI has [built-in support](https://fastapi.tiangolo.com/tutorial/server-sent-events/) for this format. An endpoint with `response_class=EventSourceResponse` that uses `yield` sends each object as one event. FastAPI also sends the pings and [two headers](https://fastapi.tiangolo.com/tutorial/server-sent-events/#technical-details) that tell proxies not to store or hold back the stream.

```mermaid
sequenceDiagram
  participant C as Caller
  participant S as Your service
  participant A as Claude API
  C->>S: ask a question
  S->>A: open the stream
  A-->>S: message_start with the input tokens
  A-->>S: thinking, ping
  S-->>C: ping after 15 quiet seconds
  A-->>S: content_block_delta with a piece of text
  S-->>C: delta
  A-->>S: message_delta with stop_reason, then message_stop
  S->>S: check stop_reason
  S-->>C: done
```

### Worked example

Twenty callers ask for a reply at the same moment:

```text title="Output of load.py (from the mock)"
20 at once: 20 done
first words: middle 0.33 s, worst 0.34 s
whole reply: middle 1.36 s, worst 1.37 s
```

"Middle" is the median: half of the callers waited less. The first words arrive after a quarter of the time. The mock is much faster than a real model, so look at the relation and not at the seconds.

### When to stream

| Situation | Stream? | Reason |
|---|---|---|
| A person reads a long text | Yes | The first words arrive early |
| Code reads JSON, such as triage | No | Half of a JSON object is useless |
| The answer is one short sentence | No | It adds failure cases and saves little |
| Very long output | Yes, at least from Claude to you | An idle connection may be cut. The Python SDK [refuses non-streaming requests](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python#long-requests) that it expects to take over 10 minutes |
| The text must be checked before anyone sees it | No | You cannot take back words that are on the screen |

### In production

- **Thinking comes first.** With Claude Sonnet 5.6, a person sees nothing while Claude thinks. We send `effort="low"` for replies, which shortens that pause. Show "Claude is thinking" right after the `200` arrives.
- **Measure the worst cases.** Report the median and the 95th percentile of the time to first token. The average hides the people who wait longest.
- **A proxy can destroy streaming.** If all the text arrives at once, something between you and the reader is collecting it. Test with `curl -N` from outside and from inside your network, and compare.
- **Browsers:** the built-in `EventSource` can only send GET requests without your headers. For a POST request, read the response of `fetch()` piece by piece.
- **Show text as text.** The reply comes from a model that read a stranger's ticket. If you insert it into a page as HTML, it can contain a script.

### Check yourself

@@hide Your manager says: "Turn on streaming, then we need fewer servers." Is that right?
No. Claude takes as long as before, and each connection stays open for the same time. Streaming improves the experience of the person who waits. Async code is what lets one server handle many waiting callers.
@@end

@@hide Why does triage not stream?
Its reader is a program, which can only start once the JSON is complete and has passed all checks. Streaming would add ways to fail and save no time.
@@end

## Lesson 5. How a stream ends {#lesson-5}

### The idea

A normal response has one status code at the end of the work. A stream sends its `200` at the **beginning**. When something breaks later, the status has already been sent. The `200` only says "I have started".

So the ending has to be part of the data. The rule is short: **only `done` means complete.** An `error` event, a lost connection and a connection that closes politely all mean the same thing: throw the text away.

**Think of a radio message.** Pilots and controllers end with an agreed word. If the voice stops without it, nobody assumes that the message was finished.

### Step by step

What can happen to a stream, and what the SDK tells you:

| Ending | What your code sees | Is the text complete? |
|---|---|---|
| Normal | `stop_reason` is `end_turn` | Yes |
| Limit reached | `stop_reason` is `max_tokens`, **no exception** | No |
| Refusal in the middle | `stop_reason` is `refusal`, **no exception** | No. [Discard the partial output](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback) |
| Error event from Claude | [`APIStatusError` with the stream's status `200`](https://platform.claude.com/docs/en/api/handle-errors#handle-an-error-in-a-stream). The kind is in `e.type` | No |
| Connection breaks | `APIConnectionError` or `httpx2.TransportError` | No |
| Connection closes politely, too early | `stop_reason` is `None`, **no exception** | No |

Three of the six give no exception. If you only wrap the loop in `try`, you miss them.

For a broken connection, the documentation names [`httpx2.TransportError`](https://platform.claude.com/docs/en/api/errors#sdk-error-types). In our tests, version 2.25.0 of the SDK raised `APIConnectionError`. We catch both.

**The SDK [does not repeat](https://platform.claude.com/docs/en/api/handle-errors#handle-an-error-in-a-stream) a stream that has started.** It cannot know what you did with the first half. It does repeat requests that fail before the stream starts. That gives us a useful order:

1. Open the stream to Claude **before** you send your own `200`. A failure here is a normal `503` or `500`.
2. Send the `200` and the pieces.
3. After the last piece, check `stop_reason`.
4. Send `done`, or send `error`.

### Worked example

Claude reports an overload in the middle of a reply:

```text title="What the caller gets"
HTTP/1.1 200 OK
content-type: text/event-stream; charset=utf-8

data: {"type":"delta","text":"First "}

data: {"type":"delta","text":"check "}
...
data: {"type":"error","code":"busy","retry":true}
```

```text title="What our client shows"
First check whether the payment provider shows two captured payments or one payment and one authorization
[incomplete, do not send: busy]
```

The sentence on the screen reads well. The missing half says "that will expire", which changes what the shop has to do.

### Interactive: six endings, two clients

Choose an ending and step through the events. Then compare the two clients.

@@diagram endings

### When the reader leaves

A person closes the page after three words. Your service should stop too:

1. The web server notices that the connection is gone and cancels your function.
2. `async with` closes the connection to Claude.
3. The log gets a line without a price: `claude stream ended early ... out=unknown cost=unknown`.

The final token count arrives only [at the end of the stream](https://platform.claude.com/docs/en/build-with-claude/streaming#event-types). If you leave early, you never see it. We found no statement in the documentation on how Anthropic bills such a stream. Assume that you pay for what was written, and compare your log with the usage page in the Claude Console.

### In production

- **Mark drafts as drafts.** While text is arriving, the "Send" button stays off. `done` turns it on.
- **After an error, start again.** Do not glue a second answer to the first half. It is a new answer and may contradict the old one. Claude's documentation describes [how to continue an interrupted text](https://platform.claude.com/docs/en/build-with-claude/streaming#error-recovery). That costs an extra request and care at the seam, and is worth it only for very long texts.
- **Set a limit for silence.** Our client gives up after 30 seconds without a single byte. The server sends a ping every 15 seconds, so 30 seconds of silence mean that something is broken.
- **Ignore events you do not know.** Then you can add a new event later without breaking old clients.

### Check yourself

@@hide The connection closes normally after a sentence that ends with a full stop. No error, no `done`. Is the reply complete?
You cannot know, and so the answer is no. A proxy or a restarting server can close a connection politely at any point. That is why `done` exists.
@@end

@@hide Why does `except anthropic.RateLimitError` never catch a rate limit in the middle of a stream?
The SDK chooses that class by the HTTP status `429`. The stream already has the status `200`, so the error arrives as a general `APIStatusError`. Its `type` says `rate_limit_error`.
@@end

## Code walkthrough {#code}

This is the complete lab solution. Read it once for the reasons, then close it before you start the lab. `triage.py` and `repair.py` are unchanged from F4.

### Opening a stream to Claude

`first_call.py` gains two functions. They are supplied.

@@code solution/first_call.py#stream

- **`async with`** closes the connection however the block ends: finished, failed or cancelled.
- **The check of `content-type`** catches a company proxy that answers with a web page. The SDK would see a stream without events.
- **The log line in `finally`** is written in every case. If Claude never sent the final count, the line says "unknown" and not zero.
- **`stop_reason is None`** is the polite but early end. Without this check, it would look like success.
- **`finished()`** is the function from F3. The rules for a complete answer exist only once.

### Start and stop

@@code solution/app.py#lifespan

- **`os.environ[...]`** raises `KeyError`, and the server does not start.
- **`app.state`** is FastAPI's place for things that all requests share.
- **`log.info("sending to ...")`** shows at the start whether you talk to the mock or to the real API.

### The lock on the door

@@code solution/app.py#key

- **`hmac.compare_digest`** takes the same time for every wrong key. A normal `==` stops at the first different character, and that time can be measured.
- **`.encode()`** matters. With text, `compare_digest` accepts only ASCII and would crash on a key with other characters.
- **It is registered for the whole app**, in `FastAPI(dependencies=[...])`. A new endpoint is locked without anyone having to remember it. The documentation pages at `/docs` stay open. Switch them off with `docs_url=None, openapi_url=None` if the service can be reached from outside.

### The events

@@code solution/app.py#events

- **Each event carries its `type`,** as Claude's own events do. The original course file used separate `event:` lines. With the type inside the data, one Pydantic class describes both the event and its documentation.
- **`Problem` serves both worlds:** as the body of a `503`, and as the last event of a stream.
- **`Literal` for `code`** makes the list of problems part of the contract. A new code changes the documentation.

### From exception to contract

@@code solution/app.py#errors

- **The order matters.** `EnforcedSpendLimitReachedError` is also a rate limit error. It has to be checked before the general case.
- **`kind` before `status`.** Inside a stream the status is always `200`, and only `type` tells you what happened.
- **`Retry-After`** is a header that HTTP clients understand without knowing our contract.

### Triage

@@code solution/app.py#triage

- **There is no `try`.** The registered handler translates every failure. The endpoint shows only the normal path.
- **`-> Triage`** is the response model. FastAPI checks the result and documents it.

### Reply

@@code solution/app.py#reply

- **`claude_stream` is a [dependency with `yield`](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/).** FastAPI runs it before the endpoint starts to send. Overload at this point becomes a real `503`. The code after `yield` runs when the response is over, which closes the stream to Claude.
- **`await last_message(stream)`** stands between the last piece and `Done()`. Remove it, and every ending without an exception looks complete.
- **`except FAILURES`** and not `except Exception`: an unknown bug breaks the stream without `done`, appears in the log with its trace, and the client still knows that the reply is incomplete.

### Reading the stream

@@code solution/stream_client.py#read

- **There is one way to success:** `case "done"`. Every other path raises `Incomplete`.
- **`lines` is any list of lines.** The tests need no server.
- **Unknown types are ignored,** because `match` has no other case.

## Guided lab {#lab}

You will fill in the `TODO` lines in two files in `starter/`: `app.py` and `stream_client.py`.

### Step 1. Set up

Unzip `F5_code.zip` and open a terminal in the `F5_code` folder.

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
49 failed, 7 passed, 1 skipped
```

Almost everything fails, because the app does not have a Claude client yet. The tests start the mock and your app on free ports and never reach the real API.

You need **three terminals**, all in `F5_code`. Prepare each one like this:

@@shell
source .venv/bin/activate
cd starter
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
@@windows
.venv\Scripts\Activate.ps1
cd starter
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
$env:ANTHROPIC_API_KEY="not-a-real-key"
@@end

In the first one, the **mock terminal**, start the mock and leave it running:

@@shell
python -m uvicorn mock_claude:app --port 9002
@@windows
python -m uvicorn mock_claude:app --port 9002
@@end

If a port is taken ("address already in use"), choose another number and change the address to match: `ANTHROPIC_BASE_URL` for the mock, `RESOLVEDESK_URL` for your app.

### Step 2. See a blocked event loop

In the third terminal, the **client terminal**:

@@shell
python mock_claude.py next slow slow slow slow slow slow
python blocking.py
@@windows
python mock_claude.py next slow slow slow slow slow slow
python blocking.py
@@end

```text title="Expected after about 20 seconds"
AsyncAnthropic three answers after  5.0 s, longest silence of the server  0.1 s
Anthropic      three answers after 15.0 s, longest silence of the server 15.1 s
```

### Step 3. Start the app properly

Complete `lifespan` in `app.py`. In the second terminal, the **app terminal**, start it without a key first:

@@shell
python -m uvicorn app:app --port 9003
@@windows
python -m uvicorn app:app --port 9003
@@end

```text title="Expected last lines"
KeyError: 'RESOLVEDESK_KEY'

ERROR:    Application startup failed. Exiting.
```

That is the goal: no key, no service. Now set a key and start again. For real use, create a long random one with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

@@shell
export RESOLVEDESK_KEY=dev-key
python -m uvicorn app:app --port 9003
@@windows
$env:RESOLVEDESK_KEY="dev-key"
python -m uvicorn app:app --port 9003
@@end

After each change to your code, stop the app with Ctrl+C and start it again. In the client terminal, set the same key and ask twice, once without it:

@@shell
export RESOLVEDESK_KEY=dev-key
curl -i -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/triage
curl -i -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/triage
@@windows
$env:RESOLVEDESK_KEY="dev-key"
curl.exe -i -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/triage
curl.exe -i -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/triage
@@end

```text title="Expected (shortened)"
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer

{"detail":"Key required"}

HTTP/1.1 200 OK

{"category":"billing","priority":2,"order_id":"ord_0001","summary":"The customer reports a problem about: billing.","needs_human":false}
```

@@shell
cd ..
python -m pytest -q tests/test_app.py -k start
cd starter
@@windows
cd ..
python -m pytest -q tests/test_app.py -k start
cd starter
@@end

```text title="Expected last line"
11 passed, 36 deselected
```

### Step 4. Write the error contract

Complete `classify` with the table from lesson 3, and put the deadline into `create_triage`. Restart the app, then let Claude fail three times, because the SDK tries three times:

@@shell
python mock_claude.py next 529 529 529
curl -i -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/triage
@@windows
python mock_claude.py next 529 529 529
curl.exe -i -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/triage
@@end

```text title="Expected (shortened)"
HTTP/1.1 503 Service Unavailable
retry-after: 10

{"type":"error","code":"busy","retry":true}
```

Look at the app terminal. It names the real cause and the request ID.

@@shell
cd ..
python -m pytest -q tests/test_app.py -k contract
cd starter
@@windows
cd ..
python -m pytest -q tests/test_app.py -k contract
cd starter
@@end

```text title="Expected last line"
18 passed, 29 deselected
```

### Step 5. End the stream honestly

`stream_reply` already sends the pieces. Look at it before you change anything:

@@shell
curl -N -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/reply/stream
python mock_claude.py next refusal
curl -N -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/reply/stream
@@windows
curl.exe -N -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/reply/stream
python mock_claude.py next refusal
curl.exe -N -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/reply/stream
@@end

`-N` tells curl to show each piece at once. Both streams end with `{"type":"done"}`, although Claude stopped the second one in the middle. Now complete `stream_reply`, restart the app and repeat the refusal:

```text title="Expected last lines"
data: {"type":"delta","text":"authorization "}

data: {"type":"error","code":"needs_person","retry":false}
```

Other events to plan are `error_midway`, `drop` and `silent_end`.

@@shell
cd ..
python -m pytest -q tests/test_app.py -k stream
cd starter
@@windows
cd ..
python -m pytest -q tests/test_app.py -k stream
cd starter
@@end

```text title="Expected last line"
21 passed, 26 deselected
```

### Step 6. Write a client that does not trust silence

Complete `read_reply` in `stream_client.py`.

@@shell
python stream_client.py
python mock_claude.py next drop
python stream_client.py
@@windows
python stream_client.py
python mock_claude.py next drop
python stream_client.py
@@end

```text title="Expected"
First check whether the payment provider shows ... before you create one.
[complete, 207 characters]
{"planned":["drop"]}
First check whether the payment provider shows two captured payments or one payment and one authorization
[incomplete, do not send: busy]
```

Now break the other connection, the one between your app and the client. The event `stall` lets the text stand still for 5 seconds in the middle, which gives you time:

@@shell
python mock_claude.py next stall
python stream_client.py
@@windows
python mock_claude.py next stall
python stream_client.py
@@end

While the text stands still, **close the window of the app terminal**. This ends the app at once, like a crash.

```text title="Expected"
First check whether the payment provider shows two captured payments or one payment and one authorization
[incomplete, do not send: connection lost (RemoteProtocolError)]
```

On Windows, the name in brackets can differ. Open a new app terminal, prepare it as in steps 1 and 3, and start the app again.

If you use Ctrl+C in place of closing the window, the client gets its complete reply. The web server then accepts no new requests and lets running streams finish. That is what you want when you release a new version. A crash does not give you that time.

@@shell
cd ..
python -m pytest -q tests/test_stream_client.py -k read
python -m pytest -q tests
cd starter
@@windows
cd ..
python -m pytest -q tests/test_stream_client.py -k read
python -m pytest -q tests
cd starter
@@end

```text title="Expected last lines"
8 passed, 1 deselected
56 passed, 1 skipped
```

### Step 7. Measure, leave early, read the documentation

@@shell
python load.py
@@windows
python load.py
@@end

```text title="Expected (your times will differ a little)"
20 at once: 20 done
first words: middle 0.33 s, worst 0.34 s
whole reply: middle 1.36 s, worst 1.37 s
```

Next, start `python stream_client.py` and press Ctrl+C after the first words. The mock terminal says `the reader went away`, and the app terminal says:

```text title="App terminal"
claude stream ended early request_id=req_mock_0045 in=72 out=unknown cost=unknown seconds=0.4
```

Your cancelled click travelled through both connections. Finally, open `http://127.0.0.1:9003/docs` in a browser. The triage endpoint shows its response and the four problems. For the stream, open `http://127.0.0.1:9003/openapi.json` and search for `itemSchema`. It lists `Delta`, `Done` and `Problem`.

### Step 8. Optional: the real API

This step costs money. Each reply is a short request at low effort, and one call of `load.py 3` makes three of them. With `max_tokens=4096`, a reply can cost about $0.05 at the very most. Set a spend limit in the [Claude Console](https://platform.claude.com) first. The author has never run this code against the real API.

The app reads your key from the file `.env`, as in F3. Stop the app. Then, in the app terminal:

@@shell
unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
python -m uvicorn app:app --port 9003
@@windows
Remove-Item Env:ANTHROPIC_BASE_URL, Env:ANTHROPIC_API_KEY
python -m uvicorn app:app --port 9003
@@end

In the client terminal, run `python stream_client.py` and `python load.py 3`. Compare the two times with those from the mock, and look at the log for the cost. Then stop the app and set the two lab variables again.

## Break it on purpose {#break}

The mock must be running. Restart the app after each change.

### Failure 1. The green tick on half an answer

In `stream_reply`, remove the line `await last_message(stream)`. Then:

@@shell
python mock_claude.py next silent_end
python stream_client.py
@@windows
python mock_claude.py next silent_end
python stream_client.py
@@end

```text title="What you see"
First check whether the payment provider shows two captured payments or one payment and one authorization
[complete, 106 characters]
```

**Diagnose it:** the client did its job. The server promised something it had not checked. The app's log has a clue: `claude stream ended early ... out=unknown`, for a reply that was reported as complete. In production, compare the number of `done` events with the number of log lines that have `stop=end_turn`.

**Fix:** put the line back. `done` is a statement about the content, and not about the end of a loop.

### Failure 2. One line that freezes everyone

At the start of `claude_stream`, add this line. It stands for any blocking call, such as a normal database driver:

```python title="In claude_stream"
import time; time.sleep(1)
```

@@shell
python load.py 1
python load.py 5
@@windows
python load.py 1
python load.py 5
@@end

```text title="What you see (second command)"
5 at once: 5 done
first words: middle 5.36 s, worst 5.36 s
whole reply: middle 6.40 s, worst 6.41 s
```

**Diagnose it:** with one caller, the first words come after about 1.4 seconds, and nobody suspects anything. With five callers, everyone waits for all five pauses. A waiting time that grows with the number of callers, while the CPU is idle, is the sign of a blocked event loop.

**Fix:** remove the line. If you need a blocking function, call it with `await asyncio.to_thread(...)`.

### Failure 3. A retry that cannot work

In `classify`, remove the `if` for `EnforcedSpendLimitReachedError`. Then:

@@shell
python mock_claude.py next spend_limit spend_limit spend_limit
curl -i -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/triage
@@windows
python mock_claude.py next spend_limit spend_limit spend_limit
curl.exe -i -H "Authorization: Bearer dev-key" -H "Content-Type: application/json" -d "@ticket.json" http://127.0.0.1:9003/v1/triage
@@end

```text title="What you see (shortened)"
HTTP/1.1 503 Service Unavailable
retry-after: 10

{"type":"error","code":"busy","retry":true}
```

**Diagnose it:** the contract says "busy, try again in ten seconds", and every caller does, for days. In the log, `error=EnforcedSpendLimitReachedError` names the real reason. A rate of `busy` that never goes down is suspicious.

**Fix:** put the check back, and set an alarm on `code=our_fault`.

## Challenge lab {#challenge}

On a busy day, 500 people click "Draft a reply" at once. Async code happily opens 500 calls to Claude, and most of them hit the rate limit. Let only a few run at the same time. The others wait briefly and then hear "busy".

Create `starter/limit.py` with:

- `Full`, an exception that means that no slot became free in time.
- `Slots(size, wait_seconds)`, a class with the method `slot()`. It is used as `async with slots.slot():`. At most `size` blocks run at the same time. Whoever does not get a slot within `wait_seconds` gets `Full`.
- A slot must become free again in every case: normal end, error, and a reader who leaves in the middle.
- A `TimeoutError` **inside** the block is not `Full` and must come through unchanged.

@@shell
python -m pytest -q tests/test_challenge.py
@@windows
python -m pytest -q tests/test_challenge.py
@@end

You are done when it prints `6 passed`. For an extra step, use it in `claude_stream` and add `Full` to the error contract as `busy`.

@@hide Hint 1: counting slots
`asyncio.Semaphore(size)` counts for you. `await semaphore.acquire()` waits for a free slot, `semaphore.release()` gives it back.
@@end

@@hide Hint 2: waiting only for a while
Put `async with asyncio.timeout(wait_seconds):` around the `acquire()` only. If it also surrounds the work, long replies are cut off, and their errors look like `Full`.
@@end

@@hide Hint 3: giving the slot back in every case
`@asynccontextmanager` turns a function with one `yield` into something for `async with`. Put the `yield` into `try` and the `release()` into `finally`. A cancelled task runs `finally` too.
@@end

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the code is shown in the [code walkthrough](#code). Check the supplied version with:

@@shell
python -m pytest -q tests --target solution
@@windows
python -m pytest -q tests --target solution
@@end

```text title="Expected last line"
62 passed
```

@@hide Show the full `app.py`
@@code solution/app.py
@@end

@@hide Show the full `stream_client.py`
@@code solution/stream_client.py
@@end

@@hide Show the full `first_call.py`
@@code solution/first_call.py
@@end

@@hide Show the two measuring scripts
@@code solution/blocking.py
@@code solution/load.py
@@end

@@hide Show the mock
@@code solution/mock_claude.py
@@end

@@hide Show the challenge solution
@@code solution/limit.py

- **Two separate `try` blocks.** The first belongs to the waiting, the second to the work. That is why a `TimeoutError` from the work is not mistaken for `Full`.
- **Why wait at all?** Short peaks pass by themselves. A quarter of a second in a queue is better than an error.
- **Why not wait forever?** A long queue helps nobody. The people at the end have left before their turn, and you still pay for their replies.
- **Known limit:** each process counts for itself. With four workers and `size=10`, up to 40 calls can run. A limit for all processes needs a shared store such as Redis.

To use it in the app, create `app.state.slots = Slots(10, 0.25)` in `lifespan`, put `async with request.app.state.slots.slot():` around the stream in `claude_stream`, add `Full` to `FAILURES`, and return `503` with `busy` for it in `classify`.
@@end

@@hide Show the tests
@@code tests/test_app.py
@@code tests/test_stream_client.py
@@code tests/test_challenge.py
@@end

## Common mistakes {#mistakes}

### The normal client inside async code

```python title="Wrong"
async def create_triage(body: TicketIn):
    msg = Anthropic().messages.create(...)
```

Nothing is awaited. The whole server stands still until Claude has answered.

```python title="Right"
async def create_triage(body: TicketIn, request: Request):
    return await triage(request.app.state.claude, body.text)
```

### A new client for each request

```python title="Wrong"
async def create_triage(body: TicketIn):
    async with AsyncAnthropic() as client:
        ...
```

Each request opens new connections and closes them again.

```python title="Right"
async with AsyncAnthropic(timeout=60, max_retries=2) as client:  # in lifespan
    app.state.claude = client
    yield
```

### Reporting the end of the loop as success

```python title="Wrong"
async for text in stream.text_stream:
    yield Delta(text=text)
yield Done()
```

The loop also ends after a refusal, at the token limit and when the connection closes early.

```python title="Right"
async for text in stream.text_stream:
    yield Delta(text=text)
await last_message(stream)  # raises unless stop_reason is end_turn
yield Done()
```

### Sending the original error to the caller

```python title="Wrong"
except anthropic.APIError as e:
    raise HTTPException(e.status_code, str(e))
```

This passes on internal details, and Claude's `401` tells the caller to log in again.

```python title="Right"
except FAILURES as e:
    status, problem = problem_for(e)  # the cause goes to the log
```

### A client that trusts the status

```python title="Wrong"
if response.status_code == 200:
    save("".join(pieces))
```

The `200` was sent before the first word was written.

```python title="Right"
if last_event["type"] == "done":
    save("".join(pieces))
```

### Repeating a stream without clearing the screen

```python title="Wrong"
while not done:
    for piece in ask_again(ticket):
        screen.append(piece)
```

The second answer is glued to half of the first one, and there is no limit.

```python title="Right"
screen.clear()          # nothing from the first attempt stays
offer_button("Try again")  # the person decides, once
```

## Interview preparation {#interview}

Say each answer aloud in about 60 seconds before you open it.

@@interview

## Quiz {#quiz}

Ten questions. Choose an answer to see the explanation.

@@quiz

## One-page summary {#summary}

### Key rules

1. Inside `async def`, everything that waits needs `await`.
2. One client for the whole program, created at the start.
3. If a setting is missing, do not start.
4. Put a deadline around the whole job. The SDK's timeout covers one attempt.
5. Translate every failure in one place. The caller gets a code and `retry`, the log gets the cause.
6. Stream for people. Send JSON to programs in one piece.
7. Open Claude's stream before you send your own `200`.
8. The `200` of a stream means "started". Only `done` means complete.
9. Check `stop_reason` before you send `done`.
10. When the reader leaves, stop Claude too.

### Decision table

| Situation | Do this |
|---|---|
| Overload or rate limit before the stream | `503`, `Retry-After`, `retry: true` |
| Overload in the middle of the stream | `error` event with `busy`. The caller clears the text |
| `max_tokens` or refusal | `needs_person`, `retry: false` |
| Stream closed, no `done` | Incomplete. Throw it away |
| Spend limit reached or wrong API key | `500`, `our_fault`, alarm |
| Job takes too long | `504` after your own deadline |
| Waiting time grows with the number of callers, CPU idle | Look for a blocking call |
| All text arrives at once | Look for a proxy that collects it |
| Library has no async version | `await asyncio.to_thread(...)` |
| Too many calls at once | Limit with slots, then `503` |

### Commands

| Task | Command |
|---|---|
| Start the mock | `python -m uvicorn mock_claude:app --port 9002` |
| Start the app | `python -m uvicorn app:app --port 9003` |
| Read one reply | `python stream_client.py "Your ticket"` |
| See the raw events | `curl -N ... http://127.0.0.1:9003/v1/reply/stream` |
| Break a stream | `python mock_claude.py next drop` |
| Measure 20 callers | `python load.py 20` |
| Run the tests | `python -m pytest -q tests` |

## Project step {#project}

Turn ResolveDesk into a service that other programs can rely on.

1. Copy `app.py`, `first_call.py`, `mock_claude.py`, `stream_client.py` and `load.py` from `starter/` into your `resolvedesk` folder. The first three replace existing files.
2. Copy `test_app.py` and `test_stream_client.py` into `resolvedesk/tests_f3`. They use the same mock and `conftest.py`.
3. Add a line `httpx2` to `resolvedesk/requirements.txt`. The Claude SDK already installs it. Now that our own code imports it, the list should say so.
4. In the ResolveDesk README, describe the two endpoints, the four problem codes and the setting `RESOLVEDESK_KEY`. Say that only `done` means complete.

The new `app.py` replaces the one from the course archive. The paths are the same. Three things are different for callers: they need a key, errors have the new shape, and stream events carry their `type` inside the data.

Run `python -m pytest -q` inside `resolvedesk`. The expected last line is `204 passed, 1 skipped`.

### Done when

@@checklist
The app does not start without RESOLVEDESK_KEY, and answers 401 without the right key
All requests share one AsyncAnthropic client
Each of the four problem codes appears in the OpenAPI documentation
The documentation lists the events Delta, Done and Problem
An overload before the stream gives 503, and one in the middle gives an error event
My client reports incomplete for drop, silent_end, refusal and an app that crashes
When I cancel the client, the mock says that the reader went away
I can explain why a 200 does not mean that a stream is complete
python -m pytest -q passes inside resolvedesk
@@end

**Next:** F6 lets customers send photos and PDFs with their tickets, and completes Project v1.
