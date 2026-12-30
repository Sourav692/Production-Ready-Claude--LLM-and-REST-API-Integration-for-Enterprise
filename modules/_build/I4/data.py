"""Interview questions, quiz and Markdown version of the diagram for module I4."""
TITLE = "Webhooks and background jobs"
LEAD = "Take tickets from another system, work on them in the background, and lose none of them when a program dies."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "Why should a webhook endpoint answer before the work is done?",
  "The sender does not wait long. GitHub closes the connection after 10 seconds. If my work takes longer, the sender counts the delivery as failed and sends it again. So slow work creates more work. I measured it: Claude needed 6 seconds, the sender waited 5, and one ticket was worked on three times, while the sender still saw a failure. My endpoint does three quick things. It checks the signature, stores the event as a job, and answers `202`. A separate worker does the slow part. The important detail is the order: the `202` goes out after the commit. If I cannot store the event, I answer with an error, so that it is sent again.",
  "Would FastAPI's `BackgroundTasks` be enough?", "Only for work that I can afford to lose. The tasks live in the memory of the app. A restart deletes them, and the sender has its `202` and will not send again.",
  "\"I make the endpoint async, then it is fast.\"", "`async` lets other requests run in the meantime. This request still takes as long as the work."),
 ("Basic", "How do you check that a webhook is real?",
  "With a signature. Both sides share a secret. The sender calculates an HMAC with SHA-256 over the event ID, the time and the body, and sends the result in a header. I calculate the same and compare. There are four details. I use the raw bytes of the body, because JSON that was parsed and written again has other bytes. I refuse times more than five minutes away, so that a recorded delivery cannot be used later. I compare with `hmac.compare_digest`, so that the duration tells nothing. And I accept several signatures in the header, because a sender uses two while it changes its secret. All of this happens before I parse the body.",
  "What does the signature not protect against?", "Harmful content from a real sender. A customer wrote the text of the ticket. The limits for refunds stay in the code.",
  "\"I check the IP address of the sender.\"", "Addresses change and are shared by many customers of a cloud. An address also says nothing about whether the body was changed."),
 ("Basic", "Compare polling, callbacks and streaming for getting a result.",
  "With polling, the caller gets a job ID and asks until the status is final. It is my default. It needs no public address and it always works, because the result is stored. I send `Retry-After`, so the caller knows how often to ask. With a callback, I send the result to the caller's server. That is good for two servers and long waits, but then I am a sender of webhooks: I sign, repeat with growing waits, and tell the receiver to expect duplicates. Streaming keeps the connection open and shows words as they arrive. I use it when a person is watching. I offer polling in every case, also next to callbacks, because a callback can fail for reasons that I cannot repair.",
  "How long do you keep a result?", "For a time that is written in the documentation, 30 days in my project. After that I delete it, because tickets contain personal data.",
  "\"Callbacks are better, because polling wastes requests.\"", "A few cheap requests cost almost nothing. Without polling, one wrong firewall rule makes the result unreachable."),
 ("Intermediate", "How would you do exactly-once processing?",
  "Nobody can deliver exactly once over a network, because an answer can always get lost. What I can build is an effect that happens once. It has two parts. First, at-least-once delivery: the job stays in the table until its end is stored, and if a worker dies, another one takes it. Second, work that can be repeated safely. Duplicate events are found by the event ID, which is the primary key of the table. External actions, such as a refund, carry an idempotency key made from the business action: tenant, ticket and order. I tested it by killing the worker after the refund and before the result was saved. The second run sent the refund again with the same key, and the money was paid once.",
  "Why not use the event ID as the idempotency key?", "Two events with different IDs can be about the same ticket. Then each one would pay. The key must name the action and not the message.",
  "\"My queue has an exactly-once mode.\"", "Such a mode covers what happens inside the queue. My call to a payment API is outside of it and can still happen twice."),
 ("Intermediate", "A worker crashes in the middle of a job. What happens in your system?",
  "Nothing at first, because a dead program cannot report anything. That is why each running job has a lease with an end time. When it has passed, the same SQL statement that looks for new jobs also finds this one, and another worker starts it again. The first worker may have done a part of the work, so each step either only reads or has an idempotency key. If the old worker was only slow and comes back, it cannot store its result, because the update asks for its own lease. I also count the attempts when a job is taken. If I counted failures, a job that kills the process would run for ever. After five attempts, it is dead, and a person looks.",
  "How long is the lease?", "Longer than the longest normal job. The work itself has a deadline at 75 percent of the lease. For very long jobs, the worker extends the lease while it works.",
  "\"At startup, I set all running jobs back to queued.\"", "With two workers, the restart of one takes away the healthy jobs of the other. And if no worker restarts, nothing is repaired."),
 ("Intermediate", "What is the transactional outbox pattern, and why do you need it?",
  "I have to do two things at the end of a job: store the result, and tell the caller. The first is in my database and the second goes over the network. No transaction covers both. If I store first and crash, the caller never hears about it. If I send first and crash, the caller may get a result that I do not have. With an outbox, I store the message itself in the same transaction as the result. In my project, the callback is a second job in the same table. A worker sends it later, with all the usual attempts. The price is that it can be sent twice: the worker may die after sending and before noting it. So the message has a fixed ID, and the receiver ignores one that it knows.",
  "And why is the insert of a new event safe without an outbox?", "There is only one write. The row is the proof that we know the event, and it is also the queued job.",
  "\"I send the callback inside the transaction and roll back if it fails.\"", "The network call cannot be rolled back. If the answer is lost, the caller has the result and my database says that nothing happened."),
 ("Scenario", "A customer says: we got your 202, but the ticket was never answered. How do you investigate?",
  "I start with the event ID, which the customer has in their log. First I look for the job. If there is no row, we answered before we had stored it, and that is a serious bug. If it is `queued`, I look at the age of the oldest job. The worker is down, or there is more work than it can do. If it is `running` for a long time, I check whether its lease has ended and whether any worker is alive. If it is `dead`, the row holds the reason, for example a refusal or a spend cap. I repair the cause and start it again. If it is `done`, our part worked, and I look at the callback job: how many attempts, and which answer. In every case, I can give the result by polling right now.",
  "What would have told you before the customer did?", "An alarm on the age of the oldest queued job, and one on the number of dead jobs. The number of `202`s looks perfect during such a failure.",
  "\"I ask them to send it again.\"", "The event ID is known, so nothing would happen. And the cause would stay unknown."),
 ("Scenario", "Customers want to give a callback URL in each request. What do you say?",
  "I say no to an address in the request, and offer a registered one. If a request can name any address, a stranger decides where my server connects. My server is inside the network. It can reach the metadata service of the cloud at 169.254.169.254, which hands out credentials, and internal tools without a password. That is server-side request forgery. Checking for bad addresses is not enough, since there are many ways to write the same one, and a name can point somewhere else after my check. So each customer registers an address once. It must be `https`, and I send a signed test delivery. I do not follow redirects, and callbacks leave from a network that cannot reach internal systems. And polling works without any address.",
  "Why are redirects dangerous here?", "The registered server is allowed, but it can answer with a redirect to an internal address. If my client follows, all checks were useless.",
  "\"I check with a regular expression that it is not localhost.\"", "The same address can be written as a number, in IPv6, or behind a name. A list of forbidden forms is never complete."),
]

QUIZ = [
 ("When may the endpoint send the `202`?",
  ["As soon as the request arrives", "After the signature was checked", "After the job was committed to the database", "After Claude has answered"], 2,
  "Before the commit, a crash loses the event, and the sender will not repeat it. After Claude has answered, the sender has given up already."),
 ("Why do we check the signature over the raw bytes?",
  ["JSON written again has other bytes, although it means the same", "It is faster", "Bytes cannot be changed by an attacker", "HMAC does not work with text of more than 1 KB"], 0,
  "A space after a colon is enough for another signature. The sender has signed exactly the bytes that it sent."),
 ("The same event arrives for the fifth time. What is the right answer?",
  ["`409 Conflict`", "`429` with `Retry-After`", "`400`", "`202`, and no new job"], 3,
  "The sender only wants to know that we have it. Any error would bring the event a sixth time."),
 ("What does the timestamp in the signature protect against?",
  ["Events in the wrong order", "A recorded delivery that is sent again later", "Two events in the same second", "A slow worker"], 1,
  "After five minutes, the old signature is refused, and a new time cannot be signed without the secret."),
 ("A worker has paid a refund and dies before it stores the result. What makes sure that the money is paid once?",
  ["The lease", "The unique event ID", "The idempotency key", "The signature"], 2,
  "The lease brings the job back, so the refund is requested again. The key lets the Orders API recognise it."),
 ("Why is an attempt counted when the job is taken?",
  ["A job that kills its worker never reaches the code after a failure", "It saves one SQL statement", "The lease needs the number", "Claude bills by attempts"], 0,
  "Otherwise such a job would be started again and again, and would kill one worker after the other."),
 ("A worker finishes, but its lease has ended and another worker has the job. What happens to its result?",
  ["It replaces the other result", "It is stored as a second row", "The job becomes dead", "Nothing is stored"], 3,
  "The update asks for its own lease and changes no row. The new owner will store the result."),
 ("Where is the callback created?",
  ["In the app, when the event arrives", "In the same transaction as the result", "After the transaction, in the memory of the worker", "In the shop"], 1,
  "This is the outbox. There is never a stored result without a stored callback."),
 ("The receiver of a callback answers `307` with a new address. What do we do?",
  ["Follow it, since the receiver knows best", "Save the new address for next time", "Follow it only over `https`", "Treat it as a failure, and try the registered address again later"], 3,
  "A redirect can lead to an address inside our own network. Only the registered address is allowed."),
 ("Every webhook gets a quick `202`, but no ticket is answered. Which number shows the problem first?",
  ["The number of `5xx` answers", "The age of the oldest queued job", "The duration of a webhook request", "The number of duplicates"], 1,
  "A queue hides a dead worker. The app looks healthy, and only the age of the waiting work grows."),
]

MD_DIAGRAMS = {
"crash": '''```mermaid
sequenceDiagram
  participant S as Shop
  participant A as App
  participant D as Table jobs
  participant W as Worker
  participant O as Orders API
  S->>A: event, signed
  A->>D: store the job (unique event ID)
  Note over A: crash here: the shop sends again
  A-->>S: 202
  Note over A: crash here: the job is on the disk
  W->>D: take the job (lease)
  W->>O: refund (idempotency key)
  Note over W: crash here: the lease ends, another worker takes it
  W->>D: store result and callback together
  W->>S: callback, signed
  Note over W: crash here: the callback is sent again
  S-->>W: 200, or "known, ignored"
```

What you find at the end, if one part is missing. A normal end is one job, one refund and one result:

| Missing part | Nothing dies | App dies before the 202 | App dies right after the 202 | Worker dies after the refund | Worker dies after the callback |
|---|---|---|---|---|---|
| Nothing | fine | fine | fine | fine | fine |
| The job is stored after the 202 | fine | fine | **the ticket is lost** | fine | fine |
| No unique event ID | fine | **two jobs, two results** | fine | fine | fine |
| No lease | fine | fine | fine | **paid, but no result, stuck in `running`** | **the callback job is stuck** |
| No idempotency key | fine | fine | fine | **two refunds** | fine |
| The shop does not check `webhook-id` | fine | fine | fine | fine | **the result is processed twice** |

In the second row, the crash "before the 202" becomes "after the 202 and after storing", because the order is different. In the third row, the two jobs lead to only one refund, because the idempotency key is still there.''',
}

TURNS = []
