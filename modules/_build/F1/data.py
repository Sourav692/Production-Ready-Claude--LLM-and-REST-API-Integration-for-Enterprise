TITLE = "HTTP and REST foundations"
LEAD = "Build the mock Orders API, then learn to call it without paying a refund twice."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "What does idempotent mean, and which HTTP methods are idempotent?",
  "A request is idempotent when sending it several times has the same intended effect on the server as sending it once. GET, PUT and DELETE are. POST is not. PATCH is not guaranteed: setting a status repeats safely, adding 10 to a balance does not. It matters because networks lose replies. After a timeout, the client can repeat an idempotent request without knowing whether the first one worked. The replies can differ. A second DELETE may return 404, and it is still idempotent, because the record is gone either way.",
  "Can a POST be made safe to repeat?",
  "Yes, with an idempotency key. The client names the business action, and the server stores the result under that name in the same transaction as the work. A repeat returns the stored result.",
  "\"Idempotent means you get the same response every time.\"",
  "It confuses the reply with the effect on the server, and the DELETE example disproves it."),
 ("Basic", "Explain 401, 403, 429 and 503. Which would you retry?",
  "401 means the server does not know who I am. I would get a new token and try once more. 403 means it knows me and refuses, so repeating is pointless. 429 means too many requests. I would wait for Retry-After and then try again, with a limit on attempts. 503 means the server cannot handle it right now. I would retry that with a growing, randomised wait, but only if the action is safe to repeat. For a refund POST without an idempotency key, I would check the state first.",
  "Is every 429 worth retrying?",
  "No. If it comes from a spending cap, it keeps failing until access resumes. The Claude API documents such a case, and it arrives without a retry-after header.",
  "\"4xx is the client's fault and 5xx is the server's, so I retry all 5xx.\"",
  "It ignores 429 and ignores whether the action is safe to repeat."),
 ("Basic", "What is the difference between PUT and PATCH?",
  "PUT replaces the whole record with what I send. PATCH changes only part of it. With PUT, a field I leave out may be cleared, so I need the full current record first. PUT is idempotent, because the final state is the same however often I send it. PATCH depends on the change. If two clients may write at the same time, both need protection against lost updates. I would use an ETag with If-Match, so an outdated write gets 412.",
  "A client sends PUT with one field missing. What should the server do?",
  "Follow the documented contract. For a required field I would answer 422, because silently clearing data is the worse outcome.",
  "\"PUT is for update and PATCH is also for update. They are the same.\"",
  "It misses replacement against partial change, which is where data gets erased."),
 ("Intermediate", "Can you retry a POST that timed out?",
  "Not directly. A timeout tells me that no answer arrived. The server may have finished the work. For a refund, a blind retry can pay twice. If the API supports idempotency keys, I create one key per business action, store it before the first attempt, and reuse it on each attempt. If it does not, I check the state with a GET, ideally looking for my own reference ID, and retry only when I can show that nothing happened. If I cannot tell, a person decides.",
  "Where does the key come from?",
  "From the business action: tenant, ticket, order, action and amount, or an ID saved with the job. A random value created inside the retry loop defeats the purpose.",
  "\"Yes, I would retry three times with exponential backoff.\"",
  "Backoff decides when to retry. It says nothing about whether repeating is safe."),
 ("Intermediate", "Compare offset and cursor pagination.",
  "Offset remembers a count, a cursor remembers a row. If a row before my position is deleted while I read, offset skips one. If a row is inserted, offset repeats one. A cursor continues after a specific row, so neither happens. It is also faster on deep pages, because an index can seek to the position. The price is that you cannot jump to page 37. The sort needs a unique tie-break, such as created_at plus id, and the sort value should never change. For exports and agents I choose a cursor.",
  "Does a cursor give you a consistent snapshot?",
  "No. Rows that arrive or change during the walk may or may not appear. If I need a snapshot, I ask for an export job or a fixed upper time limit.",
  "\"Cursor pagination is better because it is more modern.\"",
  "It names no failure and no cost, so it does not show understanding."),
 ("Intermediate", "How would you change `amount` from a number to an object without breaking clients?",
  "That is a type change, so it breaks existing clients and needs a new version. I would add /v2 with the object and keep /v1 as it is, both reading the same rows and converting only at the edge. I would test that both return the same orders. Then I would announce the end of v1 with documentation and the Deprecation and Sunset headers, use request logs to find who still calls it, and contact them. I would switch it off when traffic has stopped or the agreed date has passed.",
  "Could you avoid a new version?",
  "Yes. Add an optional amount_details field beside amount. That is compatible, and the cost is two fields that must always agree.",
  "\"I would update the API and tell the clients to upgrade.\"",
  "Clients deploy on their own schedule, and some have no active owner."),
 ("Scenario", "Your agent sent a refund and the payment API returned 504. The customer is waiting. What do you do?",
  "I treat the result as unknown. A 504 comes from a gateway that got no timely answer, and the service behind it may have finished. I do not resend blindly. If I sent an idempotency key, I repeat with the same key. Without one, I look up refunds for that order and match my reference. If it is there, I record success. If I can show it is not, I send it again. If I cannot tell, I send it to a person and tell the customer that the refund is being confirmed. Afterwards I would add a key and an alert for unknown outcomes.",
  "The lookup shows no refund. Is it safe to send it again?",
  "Not always. The first request may still be running, or the lookup may read delayed data. I would wait, check again, and prefer an API that accepts a key.",
  "\"504 is a server error, so it failed. I would retry.\"",
  "It treats an unknown result as a failure. That is how the customer gets paid twice."),
 ("Scenario", "A nightly export from a partner's API is missing a few orders, but every request returned 200. How do you investigate?",
  "I first measure the gap: compare IDs with a trusted source and see what the missing orders share. Then I look at pagination. With offset, deletions during the run cause skips. With a cursor, I check for ties in the sort key: do the missing rows share a timestamp with the last row of a page? I also check whether our client stops on a short page and whether a filter name is being ignored. I would reproduce it with a small page size, fix the cause, and add a check that compares the count or IDs after each run.",
  "The partner cannot change their API. What now?",
  "Read overlapping windows, for example re-read the last hour each time, and remove duplicates by ID. Then compare totals regularly.",
  "\"I would add retries, because some requests probably failed.\"",
  "Every request succeeded. Retries fix failures you can see, and this one is silent."),
]

# question, options, index of the right one, explanation
QUIZ = [
 ("A client sends a refund POST and the connection times out. What does the client know?",
  ["The refund failed", "The refund succeeded", "Only that no answer arrived", "The server is down"], 2,
  "The request or the reply may have been lost, or the server may be slow. All three look the same to the client."),
 ("Which method is not guaranteed to be idempotent?",
  ["GET", "PUT", "DELETE", "PATCH"], 3,
  "It depends on the change. \"Set to 5\" repeats safely, \"add 5\" does not."),
 ("An API returns 422. What should an automatic client do?",
  ["Retry after one second", "Retry with a longer timeout", "Stop and report the problem", "Get a new token"], 2,
  "The content breaks a rule, and the same content will break it again."),
 ("Why does the lab API add its delay after the work?",
  ["It is easier to write", "A client that gives up then leaves a finished refund behind", "To make the tests faster", "Because HTTP requires it"], 1,
  "This reproduces the dangerous case: the work is done and the client believes it failed."),
 ("Three rows are deleted near the top of a list while you read page 1 by offset. What happens on page 2?",
  ["Three rows are read twice", "Three rows are skipped", "The server returns 409", "Nothing changes"], 1,
  "Everything moves up by three. The same offset now starts three rows too late."),
 ("Why does the cursor hold `id` as well as `created_at`?",
  ["To hide the date", "To make it harder to guess", "Several orders can share one created_at", "SQLite needs a number"], 2,
  "Without a unique tie-break, a page that ends inside a group of equal times loses the rest of that group."),
 ("When should a client stop following pages?",
  ["When a page is shorter than limit", "When next_cursor is null", "After 10 pages", "When a page is empty"], 1,
  "Some APIs send short or even empty pages in the middle. Only the cursor tells you that nothing is left."),
 ("Which change is safe inside /v1?",
  ["Rename amount to total", "Return amount in paise", "Add an optional field", "Return amount as text"], 2,
  "Existing clients ignore a field they do not know. The other three break them, and the change to paise does it without any error."),
 ("Two agents read the same order. Both send PATCH with the same If-Match tag. What is the correct result?",
  ["Both succeed and the last one wins", "The first succeeds, the second gets 412", "Both get 409", "The first is rolled back"], 1,
  "The first write changes the tag. The second is based on an old version and must read again."),
 ("A caller sends ?customer_id=cust_001. What has the caller proved?",
  ["That they are cust_001", "That they may see cust_001", "Nothing. It is only a filter", "That cust_001 exists"], 2,
  "Anyone can type a parameter. Permission has to come from a verified identity, checked by your code."),
]

MD_DIAGRAMS = {
"retry": '''```mermaid
sequenceDiagram
  participant C as Client
  participant S as Orders API
  participant D as Database
  C->>S: POST refund 500
  S->>D: save refund 1
  S--xC: 201 is lost, client times out
  Note over C: Believes: unknown
  C->>S: POST refund 500 again
  alt no idempotency key
    S->>D: save refund 2
    S-->>C: 201, total refunded is 1000
  else same key as before
    S->>D: find the saved result
    S-->>C: 201, total refunded is still 500
  end
```

Total refunded for every combination (the second attempt always gets through):

| Action | What fails | Give up | Always retry | Retry only if safe |
|---|---|---|---|---|
| `POST`, no key | Request lost | ₹0, client unsure | ₹500 | ₹0, client unsure |
| `POST`, no key | `503` before the work | ₹0, client sees `503` | ₹500 | ₹0, client sees `503` |
| `POST`, no key | Reply lost after the work | ₹500, client unsure | **₹1,000, paid twice** | ₹500, client unsure |
| `POST` with a key | Request lost | ₹0, client unsure | ₹500 | ₹500 |
| `POST` with a key | `503` before the work | ₹0, client sees `503` | ₹500 | ₹500 |
| `POST` with a key | Reply lost after the work | ₹500, client unsure | ₹500 | ₹500 |
| `GET` | Any of the three | No data | Order read | Order read |

"Request lost" and "reply lost" look identical to the client. Always retrying is right in one and pays twice in the other.''',
"pages": '''Ten orders, numbered 10 (newest) to 1. Both readers have already read page 1: orders 10, 9 and 8.

| Between the pages | Offset reads next | Cursor reads next | Result with offset |
|---|---|---|---|
| Nothing changes | 7, 6, 5 | 7, 6, 5 | Correct |
| Order 11 arrives | **8**, 7, 6 | 7, 6, 5 | Order 8 is read twice |
| Order 9 is deleted | 6, 5, 4 | 7, 6, 5 | **Order 7 is never read** |

Offset asks for "rows 4 to 6 of whatever the list is now". The cursor asks for "the three after order 8". The cursor does not see order 11 either, because 11 sorts above the place it has already passed.''',
}

TURNS = [
 ("Agent A", "reads order ord_0004 and gets <code>open</code> with ETag <code>\"d2ae\"</code>"),
 ("Agent B", "reads the same order and gets the same ETag"),
 ("Agent A", "sends <code>PATCH</code> to <code>shipped</code> with <code>If-Match: \"d2ae\"</code> and gets <code>200</code> with a new ETag <code>\"78f4\"</code>"),
 ("Agent B", "sends <code>PATCH</code> to <code>cancelled</code> with <code>If-Match: \"d2ae\"</code> and gets <code>412</code>: read it again"),
]
