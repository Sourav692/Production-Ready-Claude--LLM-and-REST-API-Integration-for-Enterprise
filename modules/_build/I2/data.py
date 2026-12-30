"""Interview questions, quiz and Markdown version of the diagram for module I2."""
TITLE = "External REST APIs and idempotency"
LEAD = "Give Claude a tool that pays money, and make sure that a timeout, a crash or a second run never pays twice."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "What does idempotent mean, and which HTTP methods are idempotent?",
  "An operation is idempotent if doing it several times has the same effect as doing it once. The effect counts, and the answer may differ: a second `DELETE` can return `404`. By the HTTP standard, `GET`, `HEAD`, `OPTIONS`, `TRACE`, `PUT` and `DELETE` are idempotent. `POST` is not, and `PATCH` is not guaranteed to be. This matters because networks lose answers. After a timeout I do not know whether the server did the work. If the operation is idempotent, I can simply send it again. If it is a `POST` that creates a refund, a repeat can pay twice. Then I need an idempotency key that the server supports.",
  "Is PUT always safe to repeat?", "Only if the server implements it that way, for example by setting a value. A `PUT` that sends an email each time breaks the promise. And a late repeat can overwrite a newer value of somebody else.",
  "\"Idempotent means the server always returns the same response.\"", "It confuses the effect with the answer, and misses why it matters: whether a repeat is safe."),
 ("Basic", "What is an idempotency key?",
  "It is a name for one action that the client sends with a request, usually in the `Idempotency-Key` header. The first time, the server does the work and saves the key with the answer. If the same key comes again, it sends the saved answer and does nothing else. The client has to use the same key for each repeat, so it is created before the first attempt and never inside the retry loop. If the key comes with different content, the server should refuse, for example with `422`. There is no finished standard, only an IETF draft, so I read the documentation of each API: which header, how long keys are kept, and what happens to errors.",
  "How long should the server keep keys?", "Longer than the longest time after which a client may repeat. Stripe can delete them after 24 hours. If our tickets can be reopened after three days, I also need my own record.",
  "\"A random UUID that I add to every request.\"", "If each attempt gets a new one, the server cannot recognise the repeat. The sentence leaves out the only important property."),
 ("Basic", "When do you retry a failed request, and how?",
  "First I check whether a repeat is safe: a `GET`, or a `POST` with an idempotency key. Then whether it can help: timeouts, broken connections, `429` and `5xx` yes, but `400`, `403`, `404` or `422` no, because the same request gets the same answer. Between attempts I wait, with a limit that doubles each time, and I choose a random time below that limit. This jitter keeps many clients from coming back together. If the server sends `Retry-After`, I wait at least that long. I limit the attempts, for example to four, and I log each one. After the last, the caller gets the real error.",
  "Why jitter, if the waiting time already grows?", "Because all clients that failed in the same moment would grow in the same steps and return in the same moments. Randomness spreads them.",
  "\"I retry three times on any error.\"", "It repeats payments, and it repeats requests that can never work. It also hits an overloaded server without a pause."),
 ("Intermediate", "Claude calls a refund tool. How do you build the idempotency key?",
  "From the business action. I ask what may happen only once. For us: one refund for each order in a ticket. So the key is a hash of tenant, ticket, action and order. All of them are known before the request, and they are the same after a crash. I do not use the `tool_use_id`. It protects against a lost answer in the same run, but a second run of the ticket gives a new ID. I also leave the amount out of the key. The model can name another amount in a second run. With the amount in the key, that is a new refund. Without it, the server sees a known key with different content and refuses, and a person can look at it.",
  "What if a customer deserves two refunds for one order in one ticket?", "Then the rule \"one for each order in a ticket\" is too strict, and I change it together with the business, for example with a line item in the key. For a machine that pays small amounts, I prefer to be strict and send the second case to a person.",
  "\"I use the tool_use_id, it is unique for each call.\"", "Unique for each call is the problem. The action is the same, and the call after a restart is a new one."),
 ("Intermediate", "How do you implement idempotency keys on the server?",
  "I add a table with the caller, the key, a fingerprint of the request and the saved answer. Caller and key together are the primary key. The work happens in one database transaction. I look for the key first. If it exists with the same fingerprint, I return the saved answer. If the fingerprint is different, I return `422`. If it is new, I check the business rules, save the refund, save the key with the answer, and commit. The refund and the key must be in the same transaction, or a crash between them leads to a second refund. The search for the key comes before the business rules. Otherwise a repeat after a full refund would get \"nothing left\" and not the first answer.",
  "What about two requests with the same key at the same time?", "The database decides. In SQLite I use `BEGIN IMMEDIATE`, so the second waits and then finds the key. In Postgres, I would insert the key first and let the unique index block the second request until the first commits. Another choice is to answer `409`, as the IETF draft suggests.",
  "\"I check Redis for the key, and set it after the payment.\"", "Two requests can both find nothing, and a crash after the payment leaves no key. Both gaps lead to a double payment."),
 ("Intermediate", "What do you change in an agent loop when a tool has side effects?",
  "Three things. First, order: calls that only read can run at the same time, but as soon as one writes, I run all calls of that turn one after the other. Second, the error text. For a lookup, \"this did not work\" is fine. For a payment, a timeout means that I do not know, so Claude is told exactly that and may promise neither success nor failure. Third, I stop: after an unknown outcome, the remaining calls are not run, and each gets a result that says so, because every `tool_use` needs its `tool_result`. Around the loop, the program gets a list of the uncertain calls and keeps the ticket open. Running the ticket again uses the same key and finds out what happened.",
  "Do you let the model retry the refund?", "It can ask again, and the key makes it harmless. But I do not depend on it. Retries belong in the client, where they have the same key, a waiting time and a limit.",
  "\"I tell Claude in the system prompt to refund only once.\"", "A prompt is no guarantee, and Claude cannot see a lost answer or a crash. The protection has to be in code and in the database."),
 ("Scenario", "You have to call a payment API that has no idempotency keys. How do you avoid paying twice?",
  "I cannot save my record and their payment together, so I write down my intention first. My own table has one row for each action, with a unique reference, the amount and a status. I change it from `new` to `pending` and commit before I send. Only the worker that made this change may send. If I get a clear yes or no, I save `paid` or `refused`. If there is no answer, or if I find `pending` after a crash, I never send again directly. I ask their API for my own reference. If the payment is there, I mark it as paid. If it is not there, that is no proof, because the request may still be on its way. Then I wait and ask again, and at the end a person decides.",
  "And if the API cannot search by reference?", "Then I look for another source, such as a daily statement or an export, and compare it with my pending rows. Until then, uncertain payments go to a person. I would also tell the business that this supplier makes automatic refunds risky.",
  "\"I set the timeout high and retry only on connection errors.\"", "A connection can also break after the payment, and a crash of our own process is not covered at all."),
 ("Scenario", "Finance reports double refunds on some days. Each request in your log returned 201. How do you investigate?",
  "I start with the pairs in the payment data: same order, close in time. Then I compare the idempotency keys of both requests. If the keys are different, the client is the problem. I check how the key is built: random, per attempt, with a time, with the `tool_use_id`, or with an amount that changed. The ticket and the run ID tell me whether it was a retry, a second run after a deployment, or two tickets. If the keys are the same, the server is the problem: the key was saved outside the transaction, it had been deleted already, or two requests ran at the same time. In both cases I stop automatic refunds first and list the affected customers. Then I write a test that reproduces the pair, and repair it.",
  "How would you notice earlier next time?", "With a daily comparison: refunds per ticket and order must be at most one. I would also count replays and unknown outcomes. If timeouts go up and replays stay at zero, the keys are not working.",
  "\"I would increase the timeout so that the retries stop.\"", "It hides one cause and leaves restarts and second runs open. Nobody has looked at the keys, and the affected customers are not found."),
]

# question, options, index of the right one, explanation
QUIZ = [
 ("A POST that creates a refund ends with `ReadTimeout`. What do you know?",
  ["The refund failed", "The refund was paid", "Nothing about the refund", "The server is down"], 2,
  "The client got no answer in time. The refund may be missing, still running, or paid."),
 ("Which key is right for \"one refund for each order in a ticket\"?",
  ["A hash of tenant, ticket, action and order", "`uuid4()` in the retry loop", "The `tool_use_id`", "A hash of ticket and current time"], 0,
  "Only these facts are the same in each attempt and in each later run."),
 ("Why is the amount not part of the key in this module?",
  ["Amounts are secret", "Numbers cannot be hashed", "It would make the key too long", "A second run with another amount would be a new refund"], 3,
  "Without it, the server finds a known key with different content and answers `422`."),
 ("The server saves the refund, commits, and then saves the key. What can go wrong?",
  ["Nothing, both are saved", "A crash between the two leaves a refund without a key, and the next request pays again", "The key is saved twice", "The client gets the wrong status"], 1,
  "Both have to be in one transaction. You produced this failure yourself in the section Break it on purpose."),
 ("An order was refunded in full. The same request comes again with the same key. What is the right answer?",
  ["The first answer again, `201`", "`409`, nothing is left", "`404`", "`500`"], 0,
  "The key is checked before the business rules. A `409` would report a failure for a refund that worked."),
 ("Which request may the client repeat automatically after a `503`?",
  ["Any POST", "A POST without a key, but only once", "A POST with a key that the server honours", "None"], 2,
  "The key makes the repeat recognisable. Without it, a `503` can hide a payment that worked."),
 ("The server answers `429` with `Retry-After: 3600`. What does our client do?",
  ["It waits for one hour", "It ignores the header and repeats at once", "It repeats after 8 seconds", "It gives up now, and the ticket stays open"], 3,
  "More than 30 seconds is too long for a waiting program, and a repeat before the hour is over would be impolite and useless."),
 ("Claude asks for three refunds in one turn. The first ends in a timeout. What happens to the others?",
  ["They run at the same time", "They are not run, and each gets a `tool_result` that says so", "They are left out of the next message", "They run after a pause"], 1,
  "While one outcome is unknown, no more money should move. Each `tool_use` still needs its result."),
 ("What should Claude read after a refund with an unknown outcome?",
  ["\"The refund failed\"", "The text of the exception", "\"It is not known whether this worked\", and what to tell the customer", "Nothing"], 2,
  "\"Failed\" leads to a second request by the customer. In the lab, this one sentence caused a double refund."),
 ("A bank has no idempotency keys. Your table says `pending`, and the bank shows no payment. What now?",
  ["Do not send again. Ask later, or call a person", "Send again, because the bank shows nothing", "Mark it as refused", "Delete the row and start again"], 0,
  "The first request may still be on its way. \"Not visible\" is no proof that it was not paid."),
]

MD_DIAGRAMS = {
"keys": '''```mermaid
sequenceDiagram
  participant P as Your program
  participant O as Orders API
  P->>O: POST refund 100, key K
  Note over O: One transaction: refund and key K
  O--xP: 201 is lost
  Note over P: Timeout. The outcome is unknown
  P->>O: POST refund 100, key K again
  Note over O: K is known, the content is the same
  O->>P: 201, the first answer again. Nothing is paid
```

How many refunds are paid:

| Key made from | Answer lost, client repeats | Program killed, ticket runs again | Second run, Claude says 110 |
|---|---|---|---|
| A random number for each attempt | **2** | **2** | **2** |
| `tool_use_id` | 1 | **2** | **2** |
| Ticket, order and amount | 1 | 1 | **2** |
| Ticket and order | 1 | 1 | 1, the second request gets `422` |''',
}

TURNS = []
