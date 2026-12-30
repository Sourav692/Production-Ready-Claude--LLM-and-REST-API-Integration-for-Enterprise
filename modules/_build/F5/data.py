"""Interview questions, quiz and Markdown versions of the diagrams for module F5."""
TITLE = "FastAPI service and streaming"
LEAD = "Put Claude behind your own API, show replies while they are written, and never mistake half an answer for a whole one."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "Why do we use async code for a service that calls an LLM?",
  "Because almost all of the time is spent waiting. A call to Claude takes seconds, and my process does nothing during that time. With async code, a function gives the event loop back at every `await`, and the same process can look after many other requests. It does not make a single answer faster. It lets one process hold many open calls at low cost. The condition is that nothing blocks. One normal `Anthropic()` call or a `time.sleep` inside an `async def` stops everything, including the health check. So I use `AsyncAnthropic`, async drivers, and `asyncio.to_thread` for libraries that have no async version.",
  "How would you find a blocking call in production?", "Waiting times that grow with the number of callers while the CPU is idle. I reproduce it with a small load test. Python's asyncio debug mode also logs steps that hold the loop for too long.",
  "\"Async makes the calls run faster.\"", "Each call takes as long as before. What changes is how many can wait at the same time."),
 ("Basic", "When do you stream, and when not?",
  "I stream when a person reads a long text, because the first words arrive early and the person can stop. I also stream very long outputs, because a silent connection can be cut on the way. I do not stream when a program reads the result. Half of a JSON object is useless, so triage returns everything in one piece. I also do not stream if the text has to be checked before anyone sees it, because I cannot take words back. And streaming is not free: a stream can fail after the `200`, so it needs its own error event and a clear signal for the end.",
  "Which number tells you whether streaming helps?", "Time to first token compared with total time, for the median and the slowest five percent. If both are close together, streaming only adds complexity.",
  "\"Always, because it is more modern.\"", "It ignores the reader. For machine-readable output, streaming adds failures and saves no time."),
 ("Basic", "Why should all requests share one API client?",
  "The client owns a pool of open connections. Setting up a secure connection takes several round trips, and the pool lets the next request skip that. If I create a client per request, I pay for the setup each time and may leave connections open. In FastAPI I create the client in the lifespan function, keep it in `app.state`, and close it when the app stops. That is also the place where the service checks its settings. If a key is missing, it does not start.",
  "Does one client also work with several worker processes?", "Each worker has its own client, which is fine. But limits and counters in memory then exist once per worker, so a global limit needs a shared store.",
  "\"To save memory.\"", "Memory is a small part of it. The connections are the point, and the answer misses where the client is created and closed."),
 ("Intermediate", "An error happens in the middle of a stream. What can you still do?",
  "The `200` has been sent, so I cannot change the status. The failure has to be part of the data. My stream has three kinds of events: `delta`, `done` and `error`. If Claude reports an overload or the connection breaks, I send an `error` event with a code and whether a retry makes sense. The client has a strict rule: only `done` means complete. For everything else, including silence, it throws the text away. The SDK does not repeat a stream that has started, so a retry is a new request with an empty screen. And I open Claude's stream before I send my own `200`, so that early failures still get a real `503`.",
  "Why not continue from where it stopped?", "It is possible with a new request that contains the partial text. For a short reply it is simpler and safer to start again. Two halves from two requests can contradict each other.",
  "\"I return a 500.\"", "The status line has already been sent. This shows that the person has not thought about how a stream works."),
 ("Intermediate", "Which endings of a stream raise no exception, and why does that matter?",
  "Three of them. The token limit and a refusal arrive as a `stop_reason`. And a connection that is closed politely but too early leaves the stop reason empty. In all three cases, the loop over the text ends normally. If I send `done` after the loop, I mark half an answer as complete. So after the last piece I read the final message and accept only `end_turn`. The same function checks my calls without streaming, so the rule exists once. I test each ending with a mock that can break streams on purpose, because on a good day none of them occurs.",
  "How would you notice such a bug in production?", "I compare the number of `done` events with the number of calls that Claude finished with `end_turn`. They must be equal.",
  "\"I put try and except around the loop.\"", "That catches broken connections and error events only. The three quiet endings pass."),
 ("Intermediate", "How do you design the errors of an API that depends on another API?",
  "I start from the caller. They need to know what to tell the person and whether to try again. I define a short list of codes, each with a status and a `retry` flag: needs a person, busy, timeout, our fault. One function maps every internal exception to this list, and all endpoints use it. I never pass on the other API's status. Claude's `401` means that my key is wrong, and my caller would ask its user to log in. The cause and the request ID go to my log. I also document the statuses in OpenAPI, and set `Retry-After` when waiting helps.",
  "Is a 429 from Claude always temporary?", "No. If our spend limit is reached, waiting does not help. The SDK has its own exception for it, and I report it as our fault and raise an alarm.",
  "\"I return the original message, so that they can debug it.\"", "It reveals internals, ties the caller to my supplier, and does not say whether to try again."),
 ("Scenario", "Users report that replies sometimes end in the middle of a sentence. Your monitoring shows only 200s. What do you do?",
  "I do not trust the `200`, because a stream sends it before the first word. First I look at the log for the share of streams by stop reason, and for streams without one. Many `max_tokens` point to our limit or the effort setting. A missing stop reason or connection errors point to the network. Then I check whether the page waits for `done`, or whether the server sends `done` without checking. I compare the times of the cuts: always after 60 seconds suggests a proxy, always during releases suggests restarts. As an immediate measure, the page marks replies without `done` as incomplete and disables sending. Then I fix the cause and add a test for that ending.",
  "All the cuts happen exactly after 60 seconds. What now?", "I look for a timeout with that value between the user and us, often in a load balancer. Then I check whether our pings get through. They are sent every 15 seconds to prevent this.",
  "\"I increase max_tokens.\"", "It treats a guess. If a proxy cuts the connection, nothing changes, and nobody has looked at the stop reason."),
 ("Scenario", "Your service works in tests. With 200 users at the same time, it becomes slow and returns many 503s. How do you investigate?",
  "I separate three causes. First, a blocked event loop: then the health check is slow too, and the CPU is idle. I look for synchronous calls in async functions. Second, limits at Claude: then the log shows rate limit errors, and the time to first token grows only for calls that were repeated. Third, our own pool or proxy is too small. A load test with 10, 50 and 200 callers against a mock shows the first and third without costing anything. If the rate limit is the cause, I cap the number of simultaneous calls, let the rest wait briefly, and then answer `503` with `Retry-After`. I also check that only one layer repeats requests, because retries on two layers multiply the load.",
  "Why not simply let everyone wait?", "A long queue means that people leave before their turn, and we still pay for their replies. A quick and honest \"busy\" is better after a short wait.",
  "\"I add more servers.\"", "More servers send more requests to the same rate limit. That can make the errors worse."),
]

QUIZ = [
 ("An `async def` function calls `Anthropic().messages.create(...)`. What happens while Claude works?",
  ["Other requests continue as usual", "Python raises an error", "FastAPI moves the call to a thread", "The whole event loop stands still"], 3,
  "Without `await`, the function never gives the loop back. FastAPI uses threads only for functions with a plain `def`."),
 ("Where should the `AsyncAnthropic` client be created?",
  ["In every request", "In the lifespan function, once", "In the browser", "After each error"], 1,
  "One client means one connection pool. The lifespan function also closes it at the end."),
 ("`timeout=60`, `max_retries=2`, and one repair. What limits a triage to 90 seconds?",
  ["`timeout=60`", "`max_retries=2`", "`asyncio.timeout(90)` around everything", "The browser"], 2,
  "The SDK's timeout counts for each attempt. Up to six attempts are possible. Only a deadline around the whole job limits the sum."),
 ("A stream was answered with `200`. What do you know?",
  ["The stream has started", "The reply is complete", "Claude did not refuse", "No tokens were used"], 0,
  "The status is sent before the first word. Everything after that has to be reported inside the stream."),
 ("Which ending raises an exception in the Python SDK?",
  ["`max_tokens`", "A refusal in the middle", "An error event from Claude", "A connection that closes politely too early"], 2,
  "The other three end the loop normally. You find them only if you check `stop_reason`."),
 ("Claude answers `401` to your service. What should your caller get?",
  ["`401`", "Claude's original message", "`503` with `Retry-After`", "`500` with `our_fault`"], 3,
  "Your key is wrong, and the caller cannot fix that. A `401` would send their users to the login page."),
 ("In the middle of a stream, Claude reports a rate limit. How do you recognize it?",
  ["`except anthropic.RateLimitError`", "`e.status_code == 429`", "`e.type == \"rate_limit_error\"`", "The stream says it in the text"], 2,
  "The stream has the status `200`, so class and status do not help. The type inside the error does."),
 ("Why does ResolveDesk open Claude's stream before it sends its own `200`?",
  ["So that early failures still get a real status code", "To save tokens", "Because FastAPI requires it", "To hide the thinking"], 0,
  "Before the `200`, a `503` with `Retry-After` is still possible. The SDK can also repeat the request at that point."),
 ("The connection closes after a complete sentence, without `done`. What does the client do?",
  ["Accepts the text", "Accepts it if it ends with a full stop", "Marks it as incomplete and removes it", "Adds the missing words"], 2,
  "Only `done` means complete. A sentence can be complete while the answer is not."),
 ("A user closes the page after three words. What should happen?",
  ["Nothing, Claude finishes the reply anyway", "The service closes its stream to Claude and logs that the cost is unknown", "The service sends the rest by email", "The service starts the request again"], 1,
  "Nobody will read the rest. The final token count arrives only at the end, so for this call you do not have it."),
]

MD_DIAGRAMS = {
"loop": '''Three callers ask at the same moment, and Claude needs 5 seconds for each answer:

| Time | `Anthropic()` without `await` | Health check | `AsyncAnthropic()` with `await` | Health check |
|---|---|---|---|---|
| 0 to 5 s | Caller 1 waits, 2 and 3 are not even sent | no answer | All three wait together | ok |
| 5 to 10 s | Caller 2 waits, 3 is not even sent | no answer | All three have their answer | ok |
| 10 to 15 s | Caller 3 waits | no answer | | ok |
| after 15 s | All three have their answer | ok | | ok |

In the left version, the CPU does nothing for 15 seconds, and still nobody else gets a turn.''',
"endings": '''```mermaid
sequenceDiagram
  participant H as Help desk
  participant R as ResolveDesk
  participant C as Claude API
  H->>R: POST /v1/reply/stream
  R->>C: open the stream
  Note over R,C: A failure here becomes a real 503 or 500
  C-->>R: stream has started
  R-->>H: 200 OK
  C-->>R: text
  R-->>H: delta
  C-->>R: stop_reason, or an error, or nothing
  Note over R: last_message() accepts only end_turn
  R-->>H: done, or error
```

The help desk has received "You will get a full refund". The missing words are "only if the parcel was returned."

| Ending | SDK | Server that trusts the end of the loop | Server that checks |
|---|---|---|---|
| Normal, whole text | no exception | `done` | `done` |
| `max_tokens` | no exception | `done`, **wrong** | `error`, `needs_person` |
| Refusal in the middle | no exception | `done`, **wrong** | `error`, `needs_person` |
| Error event | exception | `error` | `error`, `busy` |
| Connection lost | exception | `error` | `error`, `busy` |
| Closed politely, too early | no exception | `done`, **wrong** | `error`, `busy` |''',
}

TURNS = []
