TITLE = "Your first Claude call"
LEAD = "Send one request, find out whether the answer is finished, and know what it cost."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "The Claude API is stateless. What does that mean for your code?",
  "The API keeps nothing between requests. If the second question refers to the first, I have to send the first question and its answer again. So my application owns the conversation. I store the messages for each conversation, send all of them plus the new question, and append the answer only when it is finished. I store the content blocks exactly as they came, including thinking blocks. I also tie each conversation to the logged-in user, because the history is customer data.",
  "Where would you keep the history?",
  "In a database, keyed by conversation and user, with the user taken from the verified session. Memory in one process is lost at a restart and is not shared between servers.",
  "\"I open a session and Claude remembers the user.\"",
  "There is no session in the Messages API by default. Code written on that belief forgets everything after the first answer."),
 ("Basic", "Why is a response that stopped at max_tokens dangerous?",
  "It arrives with status 200 and can contain text that reads well, but the end is missing. The missing part may be the exception that changes the meaning, such as 'do not do this if the parcel was returned'. If the output is JSON, it may not parse, or a repair tool may hide the gap. So I check stop_reason before I read the text, raise an error unless it is end_turn, and log the tokens. Then I raise the limit or lower the effort and ask again. I never show or parse the partial result.",
  "Why might such a response contain no text at all?",
  "Thinking counts toward the same limit. If it uses everything, the answer never starts.",
  "\"It is not a problem, the user can ask Claude to continue.\"",
  "The user does not know that anything is missing, and a program that reads the output cannot ask."),
 ("Basic", "What is in a Messages API response, and how do you read the answer?",
  "The content field is a list of blocks. A block can be text, thinking or a tool call, and I select by type and join the text blocks. I do not take the first one, because it may be a thinking block. Besides content, I read stop_reason to see whether the answer is finished, and usage for input and output tokens. The SDK also gives me the request ID from the response header. I log the ID, stop reason and tokens for every call, without the text.",
  "The thinking block is empty. Is that an error?",
  "No. By default, current models return the block without readable text. The tokens are still billed as output. I keep the block and send it back unchanged in a conversation.",
  "\"I take response.content[0].text.\"",
  "It works in simple tests and fails with an AttributeError as soon as a question makes Claude think."),
 ("Intermediate", "What happens to cost as a chat gets longer, and what can you do?",
  "Each turn resends the whole history, so the input of a single request grows steadily and the total grows with the square of the number of turns. Twice as many turns cost about four times the input. The first remedy is prompt caching, because the repeated start is identical and cache reads are much cheaper. The second is to keep large things, such as tool results, small before they enter the history. For very long chats I use the API's own compaction, or start a new conversation from a summary. I would not cut old messages myself.",
  "Why not simply drop the oldest messages?",
  "On current models, thinking blocks are tied to everything before them. Editing the history can give a 400. It also breaks the cache, and Claude may lose a fact that still matters.",
  "\"The context window is a million tokens, so it does not matter.\"",
  "It fits, but you pay for every token on every turn, and irrelevant text can make answers worse."),
 ("Intermediate", "How do you choose max_tokens and effort?",
  "They do different jobs. Effort influences how much Claude thinks and works, and I start with the default, medium, and test low on real tickets for simple tasks. max_tokens is a hard stop that Claude does not plan around. I set it well above the longest normal response, including thinking, because I pay only for tokens that are written. It protects me from a runaway answer. For short answers I write the length into the instructions. Then I watch how often calls stop at max_tokens, and that rate should be close to zero.",
  "What did temperature do, and why do you not mention it?",
  "It controlled how strongly the model favoured the likeliest token. A low value made answers more alike, without a guarantee. Recent Claude models reject values other than the default, so I use instructions, a schema and effort.",
  "\"I set max_tokens low to save money.\"",
  "Cut-off answers are paid for and then thrown away, so this usually costs more."),
 ("Intermediate", "Which failures of a Claude call do you retry?",
  "I leave most of it to the SDK. It repeats connection errors, timeouts, 408, 409, 429 and 5xx, twice by default, and obeys retry-after. It does not repeat 400, 401, 403 or 404, because the same request will fail again. I do not add a second loop, since the attempts multiply. A finished 200 with a bad stop reason is a different matter. After max_tokens I may ask once more with a higher limit and a budget. After a refusal I do not repeat the same request. I set the timeout myself, because ten minutes times three is too long for a user.",
  "Is it safe to repeat this POST?",
  "Yes, because generating text changes nothing in my systems. It can cost money twice. If the answer leads to an action such as a refund, that action needs its own idempotency key.",
  "\"I wrap everything in a retry with exponential backoff.\"",
  "It repeats requests that can never work and hides bugs behind a delay."),
 ("Scenario", "Users report that the assistant sometimes shows an empty answer. How do you investigate?",
  "I take the request IDs of a few cases and look at their log lines: stop reason, output tokens and thinking tokens. My first guess is stop_reason max_tokens with thinking equal to the limit. That means a hard question used all of it. My second is a refusal, which is a normal 200. My third is end_turn without text. If the logs lack these fields, I add them first. Then I fix the cause, for example a higher limit, and make the code raise an error for all three, so that an empty answer can never reach the screen again. A test with a small limit keeps it that way.",
  "Why did testing not find it?",
  "The test questions were easy, and easy questions need little thinking. I would add hard tickets and a mock that returns each stop reason on purpose.",
  "\"The model is unreliable, so I would retry until there is text.\"",
  "With the same limit, the same question fails again, and each try is paid for."),
 ("Scenario", "The monthly Claude bill doubled, but the number of tickets did not. What do you check?",
  "I group the call log by feature and compare the months: calls per ticket, input tokens, output tokens, thinking tokens and model. Each cause leaves its own trace. More calls per ticket points to retries, often a timeout that is too short. Growing input points to longer chats or a larger prompt. More thinking points to a changed effort or model. I also look at the share of calls that did not end with end_turn, because they are paid for and useless. I check the log against the usage page in the Console, since my cost line is only an estimate. Then I fix the largest item and set an alert on cost per ticket.",
  "What if you find that nothing was logged?",
  "Then the Console's usage page gives totals by model and day, which may show when it started. I would add one shared function for all calls with one log line each, before I optimise anything.",
  "\"I would switch to a cheaper model.\"",
  "That changes the quality for everyone without finding the cause, and the waste continues at a lower price."),
]

# question, options, index of the right one, explanation
QUIZ = [
 ("A response has status `200`, some text, and `stop_reason: \"max_tokens\"`. What do you do with the text?",
  ["Show it, because the status is 200", "Add three dots and show it", "Discard it", "Show it if it ends with a full stop"], 2,
  "The answer is cut off. Even a full stop at the end does not prove that the next sentence was unimportant."),
 ("How do you get the answer text from `msg.content`?",
  ["`msg.content[0].text`", "Join the blocks whose type is `text`", "`msg.content[-1]`", "`str(msg.content)`"], 1,
  "The list may start with a thinking block. Selecting by type works in every case."),
 ("`max_tokens` is 50, and Claude uses 50 tokens for thinking. What do you get?",
  ["An answer of 50 tokens", "A `400`", "No text, and a bill for 50 output tokens", "No text and no bill"], 2,
  "Thinking and answer share the limit, and thinking is billed as output."),
 ("A call on Claude Sonnet 5.6 uses 1,000 input and 200 output tokens. The prices are $2 and $10 per million. What does it cost?",
  ["$0.004", "$0.0024", "$0.012", "$0.04"], 0,
  "(1,000 x 2 + 200 x 10) / 1,000,000 = $0.004. Input and output contribute the same amount here."),
 ("In the second turn of a chat you send only the new question. What happens?",
  ["The API finds the earlier turn by your key", "Claude answers without knowing the first turn", "You get a `400`", "You get a `409`"], 1,
  "The request is valid, so there is no error. Claude knows only what is in the request."),
 ("Why does this module append `msg.content` and not only its text to the history?",
  ["It is shorter", "The API accepts only lists", "It saves input tokens", "It keeps the thinking blocks as they came"], 3,
  "Claude can build on its earlier reasoning only if you send the blocks back unchanged."),
 ("You delete the oldest two messages from a long chat on Claude Sonnet 5.6. What is the likely result?",
  ["A `400`, because later thinking blocks belong to the full history", "A cheaper call with the same quality", "A `404`", "The API restores them"], 0,
  "A thinking block is tied to everything before it. Start a new conversation from a summary, or use the API's own trimming."),
 ("The timeout is 120 seconds and `max_retries` is 2. How long can one call take?",
  ["120 seconds", "240 seconds", "A little over 360 seconds", "10 minutes"], 2,
  "Two retries mean three attempts of up to 120 seconds, plus the pauses between them. A long `retry-after` can add more."),
 ("Which error does the SDK repeat by itself?",
  ["`400` invalid request", "`401` bad credentials", "`404` unknown model", "`529` overloaded"], 3,
  "Overload passes. The other three fail in the same way until somebody changes the request or the credentials."),
 ("Why write the log line before you check `stop_reason`?",
  ["Logging is faster than checking", "Otherwise the calls that failed the check are missing from the log", "The SDK requires it", "The request ID expires"], 1,
  "Cut-off and refused answers are the ones you need to find later, and they can cost money too."),
]

MD_DIAGRAMS = {
"limit": '''```mermaid
flowchart LR
  L["max_tokens"] --> T["Thinking uses it first"]
  T -->|"nothing left"| E["No text, stop_reason max_tokens"]
  T -->|"a little left"| H["Half an answer, stop_reason max_tokens"]
  T -->|"enough left"| F["Whole answer, stop_reason end_turn"]
```

The answer needs 52 tokens. The thinking depends on the effort. The numbers come from the mock:

| Effort | Thinking | Needed | Limit 50 | Limit 110 | Limit 200 | Limit 1000 | Limit 4096 |
|---|---|---|---|---|---|---|---|
| `low` | 15 | 67 | half | whole | whole | whole | whole |
| `medium` | 90 | 142 | empty | half | whole | whole | whole |
| `high` | 110 | 162 | empty | empty | whole | whole | whole |
| `xhigh` | 250 | 302 | empty | empty | empty | whole | whole |
| `max` | 3000 | 3052 | empty | empty | empty | empty | whole |

With the check on `stop_reason`, every "half" and "empty" becomes a clear error. Without it, the customer sees half an answer or an empty box. You pay for the tokens in both cases.''',
"history": '''```mermaid
sequenceDiagram
  participant A as Your code
  participant C as Claude API
  A->>C: system, question 1
  C-->>A: answer 1
  A->>C: system, question 1, answer 1, question 2
  C-->>A: answer 2
  A->>C: system, question 1, answer 1, question 2, answer 2, question 3
  C-->>A: answer 3
```

Four questions, with 15 tokens for the system prompt, 10 for a question and 140 for an answer. The numbers are simplified:

| Your code sends | Request 1 | Request 2 | Request 3 | Request 4 | All together | Result |
|---|---|---|---|---|---|---|
| The whole conversation | 25 | 175 | 325 | 475 | 1,000 | Works |
| Only the new question | 25 | 25 | 25 | 25 | 100 | Forgets the order after request 1 |
| Only the last turn and the question | 25 | 175 | `400` | | 200 | Question 1 is gone, but answer 2 was made with it |
| Everything, with a new system prompt in turn 3 | 25 | 175 | `400` | | 200 | The old answers were made with the old prompt |

"Only the new question" is cheap and gives no error. That is why this bug reaches production.''',
}

TURNS = [
 ("Ticket", "holds the customer's question"),
 ("Your code", "calls messages.create in the SDK"),
 ("SDK", "adds the credentials, sends the HTTPS request, and repeats it if it fails for a passing reason"),
 ("Claude API", "returns content, stop_reason, usage and a request ID"),
 ("Your code", "writes the log line, then checks stop_reason"),
 ("Ticket", "gets a finished answer or a clear error"),
]
