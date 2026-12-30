"""Interview questions, quiz and Markdown version of the diagram for module I3."""
TITLE = "Reliability"
LEAD = "Keep ResolveDesk useful when too many customers arrive, when a system behind it breaks, and when Claude says 429."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "What is the difference between a timeout and a deadline?",
  "A timeout limits one attempt. A deadline limits the whole request, with all attempts, pauses and the time in the queue. The Anthropic SDK is a good example. With a timeout of 60 seconds and two retries, one call can take more than three minutes, because each attempt gets its own 60 seconds. So I set both. The SDK timeout finds a connection that hangs. Around everything I put `asyncio.timeout()` with the time that my caller is willing to wait. It cancels whatever is running, also an SDK that is sleeping because of `Retry-After`. The clock starts before the queue, since the customer does not care which part was slow.",
  "What do you do in a stream?", "I save the deadline as a point in time and check it around each wait for the next piece. If it passes after the `200` went out, I send an error event and close the stream.",
  "\"I set `timeout=30`, so nothing takes longer than 30 seconds.\"", "It forgets the retries and the pauses. The real maximum is more than three times as long."),
 ("Basic", "Why can retries make an outage worse?",
  "A retry helps if failures are rare and independent. In an outage, they are neither. The server fails because it has too much to do, and each client now sends the same request again. If several layers retry, the numbers multiply: three layers with three attempts are 27 requests for one click. I measured this: 100 lookups against a server that was down gave 400 requests with one layer, and 1,200 with a second one around it. No lookup worked in either case. So I retry in one layer, with growing random pauses and a small number of attempts. For large systems, I add a retry budget, so that repeats are at most about a tenth of the traffic.",
  "Which layer should retry?", "The one closest to the call. It knows if the request is safe to repeat and it can read `Retry-After`. For Claude, that is the SDK.",
  "\"More retries make the system more reliable.\"", "It is true on a normal day and wrong in an outage, which is the case that matters."),
 ("Basic", "Your service is full. Why answer 503 and not let people wait?",
  "A short queue is good, because it smooths a peak. But if more requests arrive than I can finish, a queue without a limit grows forever. After some minutes, each request has waited so long that it runs into its deadline while it is being worked on. Then all places are busy, and nobody gets an answer. With a limit, I refuse the extra requests in milliseconds, with `503` and `Retry-After`, and all others get a normal answer. In my test, 60 customers came at once. Without a gate, 23 got an answer. With 20 places at work and 20 waiting, it was 40, with less than half of the calls to Claude.",
  "How long should the queue be?", "So long that the last person in it can still be served in an acceptable time. With 20 places and 4 seconds per request, 20 waiting people take 4 more seconds.",
  "\"503 is an error, so we should avoid it with a longer queue.\"", "A longer queue only turns fast refusals into slow ones, and pays for work that nobody waits for."),
 ("Intermediate", "What kinds of 429 does the Claude API have, and how do you react?",
  "First the ordinary rate limits: requests, input tokens and output tokens per minute. The headers show which one is empty, and the SDK waits for `Retry-After`. Second, the ramp limit: usage grew too fast, although I am below my limits. The error code is `ramp_limit_exceeded`, and I have to raise the traffic slowly. Third, the monthly spend cap of the tier, with the code `enforced_spend_limit_reached` and no `Retry-After`. A retry never helps there. My app reports `retry: false`, and a person must act. There is also one for compiling too many JSON schemas. I read the error code or the class of the SDK, never the text, and I write the name of the limit into the log.",
  "And a 529?", "That is not about my limits. The API is overloaded by all users. The SDK tries again, and then I tell the caller to come back later, or use another model.",
  "\"429 means too many requests, so I wait a minute.\"", "It can be tokens, growth or money. Waiting for a spend cap means waiting until next month."),
 ("Intermediate", "How do you choose how many requests run at the same time?",
  "I calculate from the limits behind me. Places divided by seconds per request gives requests per second. With 20 places and 4 seconds, I finish 5 questions per second, or 300 per minute. Each one makes two calls to Claude with about 1,800 input and 230 output tokens together. So one process needs 600 RPM, 540,000 ITPM and 69,000 OTPM. I compare that with the limits of my organization and multiply by the number of processes, because an `asyncio.Semaphore` knows only its own process. I leave space for other programs that share the limits. Then I test it with a burst, and I look at p95, at the number of `503`s and at the number of `429`s.",
  "What if the limit has to hold for all processes?", "Then the counter must be shared, for example in Redis, or all calls go through one gateway. I would start with a fixed part of the limit for each process, because it is simple and cannot fail.",
  "\"I try 100 and lower it if there are errors.\"", "It has no relation to the limits, and the errors appear first in production on the busiest day."),
 ("Intermediate", "How many upstream calls can one user request cause in your system?",
  "At most 40, plus a shared login to the Orders API. I could not calculate this number from the parts. Claude may take 8 turns with 3 attempts each, but it decides itself how many tools it wants in one turn, and each lookup has 4 attempts. A question with 12 orders caused 48 requests while the API was down. So I count at the exit. Each request gets an allowance in a `ContextVar`. A middleware of the Anthropic SDK and an event hook of `httpx` take one for each attempt, retries included. When it is empty, the next attempt raises an exception that nobody retries, and the caller gets `needs_person`.",
  "Why a `ContextVar` and not a parameter?", "Every function on the way would need it, and one that forgets it would not be counted. The context is separate for each request, and tasks started with `gather` see the same allowance.",
  "\"The agent has `max_turns`, so it is limited.\"", "It limits the turns, and not the tools per turn or the retries below them."),
 ("Scenario", "Traffic has doubled and you see many 429s from Claude. What do you do?",
  "First I find out which limit it is, from the headers and the error code: requests, input tokens, output tokens, or the ramp limit. For input tokens, I look at prompt caching, because by default tokens read from the cache do not count. Then at shorter history and smaller tool results. For output tokens, I make answers shorter and lower the effort. For requests, I reduce turns. For the ramp limit, I let traffic grow in steps. At the same time, I protect the users: work that can wait, such as nightly summaries, goes to the Batches API with its own limits, and user requests get priority. My gate refuses what is too much, so that the rest works. Only then do I ask for a higher limit, with numbers.",
  "Why not ask for a higher limit first?", "It takes time, and it hides waste. If half of the input is a system prompt that could be cached, a higher limit only means a higher bill.",
  "\"I add more retries with backoff.\"", "The traffic is constantly above the limit. Retries add more requests to the same empty bucket."),
 ("Scenario", "After an outage of ten minutes, the Orders API is healthy again, but your service still answers nobody. Why?",
  "I suspect a queue without a limit. During the outage, each request took longer, and more came in than went out. The queue now holds thousands of requests. Each one starts so late that it reaches its deadline in the middle, so all workers are busy and produce nothing. New requests line up behind the old ones, so it does not recover by itself. I check three numbers: queue length, age of the oldest request, and answers per second. The quick repair is to throw the queue away, usually with a restart. The real repair is a limit for the queue, a deadline that includes the wait, and retries in one layer only, because the callers probably repeat as well.",
  "What would you add to the monitoring?", "The age of the oldest waiting request, the number of refused requests, and calls to upstream systems per user request. The last one rises first when retries multiply.",
  "\"We need more servers.\"", "More servers empty the queue faster and hit the limits behind them. Without a limit for the queue, the next outage ends the same way."),
]

QUIZ = [
 ("The SDK has `timeout=60` and `max_retries=2`. How long can one call take without a deadline?",
  ["At most 60 seconds", "At most 120 seconds", "Exactly 180 seconds", "More than 180 seconds"], 3,
  "There are three attempts with 60 seconds each, and the pauses between them. A long `Retry-After` adds more."),
 ("Three layers try three times each. The last system is down. How many calls does it get for one click?",
  ["27", "9", "3", "1.43 on average"], 0,
  "In an outage, each attempt fails, so the attempts multiply: 3 × 3 × 3. The average of 1.43 is only right for independent failures at 30 percent."),
 ("Which `429` is never cured by waiting a few minutes?",
  ["An empty bucket for input tokens", "The ramp limit", "The monthly spend cap", "An empty bucket for requests"], 2,
  "It ends with the next month, or when somebody moves the organization to a higher tier."),
 ("The clock starts after a request has passed the gate. What is wrong with that?",
  ["The gate lets too many in", "The time in the queue is not limited", "The SDK stops retrying", "Nothing"], 1,
  "Customers can then wait for any time. In the lab, a limit of 10 seconds led to answers after 20."),
 ("All 20 places at work and all 20 places to wait are taken. What should the next request get?",
  ["`503` with `Retry-After`, at once", "A place at the end of the queue", "`504` after the deadline", "`429` from Claude"], 0,
  "The answer costs nothing, the caller can come back, and everybody inside is served in time."),
 ("Which tokens do not count towards the default input token limit?",
  ["Tokens of the system prompt", "Tokens written to the cache", "Tokens of tool results", "Tokens read from the cache"], 3,
  "By default, only uncached input and cache writes count. That is why caching raises your throughput as well as lowering the cost."),
 ("Where do we count the calls of one request?",
  ["In the loop of the agent", "In a middleware and an event hook, directly before the network", "In the web page", "In the log, afterwards"], 1,
  "Only there are all attempts visible, also the retries inside the SDK and inside `CRMClient`."),
 ("A request is cancelled while it waits at the gate. What must happen?",
  ["The semaphore is released", "Nothing, it was never inside", "The counter of taken places goes down by one", "The app restarts"], 2,
  "It was counted when it lined up. It never got a place at work, so there is nothing to release in the semaphore."),
 ("You get `529`. What does it mean?",
  ["Your organization has used up its limit", "The API is overloaded by all its users", "Your request is too large", "Your key is wrong"], 1,
  "A higher limit does not help. Try again a little later, or use a fallback."),
 ("Ten requests per second arrive, and five can be finished. The queue has no limit, and the deadline is 90 seconds. What happens after some minutes?",
  ["Half of the customers get an answer", "Every second answer is late", "All get an answer, but slowly", "Almost nobody gets an answer, although all places are busy"], 3,
  "Each request starts after almost 90 seconds of waiting and is cut off in the middle. In the diagram, this begins in the third minute."),
]

MD_DIAGRAMS = {
"queue": '''```mermaid
flowchart LR
  A[New request] --> B{Place free?<br/>20 at work, 20 waiting}
  B -- no --> C[503 at once<br/>Retry-After: 10]
  B -- yes --> D[Wait for a place at work]
  D --> E[Work: Claude and Orders API]
  E --> F[Answer]
  D -. deadline 90 s .-> G[504]
  E -. deadline 90 s .-> G
```

20 places at work, 4 seconds for each request, a deadline of 90 seconds. Ten new requests per second, which is twice too many:

| Minute | No limit: answered | No limit: too late (504) | No limit: calls to Claude without an answer | 20 waiting: answered | 20 waiting: refused at once (503) |
|---|---|---|---|---|---|
| 1 | 280 | 0 | 0 | 280 | 280 |
| 2 | 300 | 0 | 0 | 300 | 300 |
| 3 | 300 | 20 | 20 | 300 | 300 |
| 4 | **0** | 600 | 600 | 300 | 300 |
| 5 | **0** | 600 | 600 | 300 | 300 |

With six new requests per second, the queue without a limit works for eight minutes. In minute 9, 220 are answered and 100 are too late. From minute 10 on, nobody gets an answer.''',
}

TURNS = []
