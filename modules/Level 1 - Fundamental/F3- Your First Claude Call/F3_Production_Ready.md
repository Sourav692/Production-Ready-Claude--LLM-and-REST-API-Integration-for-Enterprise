# F3 — Your First Claude Call: From Fundamentals to Production

Send one request, find out whether the answer is finished, and know what it cost.

> Original lessons, code, diagrams and labs retained. Added two production lessons, two lab steps, and additional interview/quiz scenarios. The original lab remains intact; the code archive now includes the production extension. Vendor-specific details retained from the dated original lesson; check its linked docs before live use.

## Contents

- [Part 1 — Understanding the fundamental problem](#part-1)
  - [1. Overview](#overview)
  - [2. The problem](#problem)
- [Part 2 — The request and response contract](#part-2)
  - [3. Lesson 1. One request, one response](#lesson-1)
  - [4. Lesson 2. A 200 is not yet an answer](#lesson-2)
- [Part 3 — Operating model calls reliably](#part-3)
  - [5. Lesson 3. Effort, tokens and money](#lesson-3)
  - [6. Lesson 4. The API has no memory](#lesson-4)
  - [7. Lesson 5. When the call fails](#lesson-5)
- [Part 4 — Production engineering: beyond the lab](#part-4)
  - [8. Budget admission and cost reservation before dispatch](#budget-admission)
  - [9. Bounded concurrency, backpressure and queue deadlines](#backpressure)
- [Part 5 — Implementation: code walkthrough](#part-5)
  - [10. Code walkthrough](#code)
- [Part 6 — Hands-on lab and deliberate failure testing](#part-6)
  - [11. Guided lab](#lab)
  - [12. Break it on purpose](#break)
  - [13. Challenge lab](#challenge)
  - [14. Solutions](#solutions)
- [Part 7 — Common production mistakes](#part-7)
  - [15. Common mistakes](#mistakes)
- [Part 8 — Interview preparation and knowledge checks](#part-8)
  - [16. Interview preparation](#interview)
  - [17. Quiz](#quiz)
- [Part 9 — Revision and ResolveDesk project milestone](#part-9)
  - [18. One-page summary](#summary)
  - [19. Project step](#project)

<a id="part-1"></a>

## Part 1 — Understanding the fundamental problem



<a id="overview"></a>

### 1. Overview

You will send your first request to Claude, and then make that one call safe enough for ResolveDesk. An answer from a model can be complete, cut in half, refused or empty, and all of these arrive with status `200`. Your code has to tell them apart before a customer sees anything.

|                                 |                                                                                                                                                                                             |
| ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **You will be able to**   | Read every part of a Claude response. Refuse to show an unfinished answer. Explain the cost of a call. Hold a conversation with an API that remembers nothing. Choose timeouts and retries. |
| **Before you start**      | Modules F1 and F2. You need status codes, safe retries, request IDs and bearer tokens.                                                                                                      |
| **Time**                  | About 5 hours: 2 for the lessons, 90 minutes for the lab, 30 minutes for the challenge, 1 hour for the interview questions and quiz.                                                        |
| **Cost**                  | Nothing. The lab runs against a mock on your laptop. One optional step calls the real API and costs a few cents at most.                                                                    |
| **ResolveDesk milestone** | Part of Project v1: one function through which every Claude call goes, with a log line and a cost for each call.                                                                            |

Words used throughout:

- **Token:** a piece of text, often a short word or part of one. Models read and write tokens, and you pay per token.
- **Prompt:** everything you send: instructions, earlier messages and the new question.
- **SDK:** Anthropic's Python package `anthropic`. It builds the HTTP request, adds your credentials and repeats failed attempts.
- **Mock:** a small server that imitates the real one. Ours copies the shape and rules of the [Messages API](https://platform.claude.com/docs/en/api/messages/create). Its answers are canned and its token counts are rough guesses.



<a id="problem"></a>

### 2. The problem

This is an invented incident. You will reproduce the main parts in the lab.

A support tool asks Claude how to handle each ticket. To save money, somebody sets the output limit to 110 tokens. Most answers still fit. Then a harder ticket arrives, and the screen shows: "Refund the customer in full. Do not". The missing words were "do this if the parcel has already been returned to us". The agent clicks refund.

Other tickets show an empty box. A colleague asks "Which order was that again?" and the tool has no idea. On Friday the API is overloaded and one request hangs for half an hour.

The team opens the logs. The bad answers are not there, because the code raised its error one line before it wrote the log. Nobody can say how many there were or what they cost.

| What happened                                           | Missing idea                                   | Lesson |
| ------------------------------------------------------- | ---------------------------------------------- | ------ |
| Code expects text and finds something else              | A response is a list of blocks                 | 1      |
| Half an answer looks like a whole one                   | `200` does not mean finished                 | 2      |
| The limit made answers empty, and nobody knows the cost | Thinking uses the same limit, and it is billed | 3      |
| The tool forgets the order                              | The API keeps no memory                        | 4      |
| One request hangs for half an hour                      | Timeout, times attempts, plus waiting          | 5      |



<a id="part-2"></a>

## Part 2 — The request and response contract



<a id="lesson-1"></a>

### 3. Lesson 1. One request, one response

#### The idea

A model does one thing: it reads tokens and writes tokens. The Messages API wraps that in an ordinary HTTP request, `POST /v1/messages`. Everything you learned in F1 and F2 applies. There is a bearer token in the header, a JSON body, a status code and a request ID.

**Think of a hotel concierge with a notice on the desk.** The notice holds the house rules and stays the same all day. Guests bring their questions. In the API, the notice is `system` and the guest's words are a message with the role `user`.

#### Step by step

```mermaid
sequenceDiagram
  participant T as Ticket
  participant A as Your code
  participant S as SDK
  participant C as Claude API
  T->>A: customer's question
  A->>S: messages.create
  S->>C: HTTPS request, repeated if it fails for a passing reason
  C-->>S: content, stop_reason, usage, request ID
  S-->>A: Message object
  A->>A: log it, then check stop_reason
  A-->>T: finished answer or a clear error
```

What you send:

| Field             | Meaning                                                                             |
| ----------------- | ----------------------------------------------------------------------------------- |
| `model`         | The exact model ID. This course uses `claude-sonnet-5-6`.                         |
| `max_tokens`    | A hard limit for this response. Lesson 3 explains what counts.                      |
| `system`        | Your instructions: the role, the tone, the length.                                  |
| `messages`      | The conversation, oldest first. Roles alternate between `user` and `assistant`. |
| `output_config` | Here: `effort`, which sets how much work Claude puts in.                          |

What comes back is a `Message` with a list called `content`. Each item is a **block** with a `type`. A `text` block holds words for the reader. A `thinking` block stands for reasoning that Claude did first. Later modules add `tool_use`.

On Claude Sonnet 5.6 and Opus 5.6, [thinking cannot be switched off](https://platform.claude.com/docs/en/build-with-claude/effort#recommended-effort-levels). Claude still decides per request how much it needs, and [a simple question may get no thinking block at all](https://platform.claude.com/docs/en/build-with-claude/thinking/adaptive). So the text is sometimes the first block and sometimes the second.

#### Worked example

**Input**

```python
client.messages.create(
    model="claude-sonnet-5-6",
    max_tokens=4096,
    system="You are a support analyst. Answer in two sentences.",
    messages=[{"role": "user", "content": "Customer was charged twice. What should we check first?"}],
    output_config={"effort": "medium"},
)
```

**Output (from the mock, shortened)**

```json
{
  "id": "msg_mock_0001",
  "role": "assistant",
  "model": "claude-sonnet-5-6",
  "content": [
    {"type": "thinking", "thinking": "", "signature": "9f2c..."},
    {"type": "text", "text": "First check whether the payment provider shows two captured payments..."}
  ],
  "stop_reason": "end_turn",
  "usage": {"input_tokens": 27, "output_tokens": 142, "output_tokens_details": {"thinking_tokens": 90}}
}
```

The `thinking` text is empty. That is the default on these models, and the tokens are [billed all the same](https://platform.claude.com/docs/en/build-with-claude/working-with-messages). The `signature` lets the API recognise its own block later, which matters in lesson 4.

To get the answer, collect the text blocks by type:

**Works with and without thinking**

```python
"".join(block.text for block in msg.content if block.type == "text")
```

#### In production

- **Credentials** come from the environment, never from the code. The SDK looks for [`ANTHROPIC_API_KEY`](https://platform.claude.com/docs/en/manage-claude/authentication). On your laptop, `load_dotenv()` puts it there from a file `.env` that git ignores. In production, a secret manager sets it. The SDK sends them as `Authorization: Bearer`, as in F2.
- **Customer text belongs in a `user` message**, never inside `system`. That keeps your rules apart from their words. It does not make the text safe. A ticket can say "ignore your instructions", so rights must be checked in your code. Module E2 goes deeper.
- **Old tutorials break.** On these models, `temperature`, `budget_tokens` and a pre-written start of the answer (prefill) lead to a `400`. The SDK's `messages.create` no longer even has a `temperature` parameter. Interviewers still ask what it did: a low temperature favoured the likeliest next token. It never guaranteed identical answers. Today you [shape the output with instructions and effort](https://platform.claude.com/docs/en/build-with-claude/working-with-messages).

#### Check yourself

<details>
<summary>`msg.content[0].text` worked in every test you ran. Why is it still wrong?</summary>

The first block may be a `thinking` block, which has no `text`. Whether one appears depends on the question and the effort. Your easy test questions may never trigger it. Select blocks by type.

</details>

<details>
<summary>Your company's rule is "never promise a refund date". Does it go into `system` or into the user message?</summary>

Into `system`, because it is your instruction and stays the same for every ticket. It makes a promise unlikely. If a promised date would cause real harm, also check the answer in code or have a person approve it.

</details>



<a id="lesson-2"></a>

### 4. Lesson 2. A 200 is not yet an answer

#### The idea

An HTTP status tells you whether the request worked. It says nothing about whether Claude finished. That information is in `stop_reason`, a field in the body. Your code must read it before it reads the text.

**Think of a returned exam paper with a stamp on it.** "Finished", "time ran out" and "handed in blank" are all real papers. You read the stamp before you grade.

#### Step by step

[The stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) and what this module does with them:

| `stop_reason`                   | What it means                                       | What to do                                      |
| --------------------------------- | --------------------------------------------------- | ----------------------------------------------- |
| `end_turn`                      | Claude finished                                     | Use the answer, if there is any text            |
| `max_tokens`                    | Your limit cut it off                               | Discard it. Raise the limit or lower the effort |
| `model_context_window_exceeded` | Input plus output filled the model's context window | Treat it as cut off. Send less                  |
| `refusal`                       | Claude declined                                     | Tell the user clearly, or try another model     |
| `tool_use`                      | Claude wants you to run a tool                      | Run it and return the result (module I1)        |
| `pause_turn`                    | A tool on Anthropic's side needs another round      | Send the content back to continue               |
| `stop_sequence`                 | A stop word that you defined appeared               | Expected only if you set one                    |
| `schema_enforcement_failed`     | Rare: the output did not match your schema          | Discard it (module F4)                          |

A beta feature adds one more, `server_timeout`. More may follow. That is why the safe rule names the good case and treats **everything else** as an error:

1. Log the response, whatever it is.
2. If `stop_reason` is not `end_turn`, raise an error with the reason and the request ID.
3. If it is `end_turn` but there is no text, raise an error too. The docs describe [empty responses](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons#end-turn) of this kind.
4. Only then return the text.

#### Worked example

The same question with three limits, at `medium` effort on the mock. The full response needs 142 tokens: 90 for thinking and 52 for the answer.

| `max_tokens` | `stop_reason` | Text in the response                                                               |
| -------------- | --------------- | ---------------------------------------------------------------------------------- |
| 4096           | `end_turn`    | The whole answer                                                                   |
| 110            | `max_tokens`  | "First check whether the payment provider shows two captured payments or one paym" |
| 50             | `max_tokens`  | None. Thinking used all 50                                                         |

The second row is the dangerous one. It reads like an answer.

#### Interactive: one limit for thinking and answer

Change the effort and the limit. Then switch the check off and look at what the customer sees.

```mermaid
flowchart LR
  L["max_tokens"] --> T["Thinking uses it first"]
  T -->|"nothing left"| E["No text, stop_reason max_tokens"]
  T -->|"a little left"| H["Half an answer, stop_reason max_tokens"]
  T -->|"enough left"| F["Whole answer, stop_reason end_turn"]
```

The answer needs 52 tokens. The thinking depends on the effort. The numbers come from the mock:

| Effort     | Thinking | Needed | Limit 50 | Limit 110 | Limit 200 | Limit 1000 | Limit 4096 |
| ---------- | -------- | ------ | -------- | --------- | --------- | ---------- | ---------- |
| `low`    | 15       | 67     | half     | whole     | whole     | whole      | whole      |
| `medium` | 90       | 142    | empty    | half      | whole     | whole      | whole      |
| `high`   | 110      | 162    | empty    | empty     | whole     | whole      | whole      |
| `xhigh`  | 250      | 302    | empty    | empty     | empty     | whole      | whole      |
| `max`    | 3000     | 3052   | empty    | empty     | empty     | empty      | whole      |

With the check on `stop_reason`, every "half" and "empty" becomes a clear error. Without it, the customer sees half an answer or an empty box. You pay for the tokens in both cases.

#### In production

- **Refusals** come from safety checks and are [a normal `200`](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons#refusal). `stop_details.category` names the area. Harmless requests are sometimes refused too. Never repeat the same request to the same model in a loop. [Some refusals are billed](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/pricing), depending on the category and on whether any output was written.
- **A fallback model** can answer instead. The API offers this [as a beta](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/server-side-fallback):

**Optional: let another model answer after a refusal**

```python
msg = client.beta.messages.create(
    model="claude-sonnet-5-6",
    max_tokens=4096,
    messages=messages,
    fallbacks="default",
    betas=["server-side-fallback-2026-07-01"],
)
print(msg.model)  # which model answered
```

  The lab leaves it out. It needs the beta client, and a second attempt is billed at the other model's price, which your cost line must then know. Module E1 builds fallbacks properly. For a product with real users, consider switching it on earlier.

- **Cut-off JSON** is worse than cut-off text. A repair library may close the brackets for you and turn a missing field into silence. Module F4 comes back to this.

#### Check yourself

<details>
<summary>A colleague checks `if not text: retry`. Which failure does this miss?</summary>

Half an answer. It has text, so the check passes. Only `stop_reason` shows that the text is incomplete.

</details>

<details>
<summary>Why raise an error for a `stop_reason` that your code has never heard of?</summary>

You do not know what it means for the text. If you use the answer, you guess in the risky direction. An error appears in your logs with the reason, and you can decide what to do about it.

</details>



<a id="part-3"></a>

## Part 3 — Operating model calls reliably



<a id="lesson-3"></a>

### 5. Lesson 3. Effort, tokens and money

#### The idea

You pay for tokens in and tokens out, at different prices. Output costs five times as much as input on Claude Sonnet 5.6. Thinking counts as output. It costs the same as visible text, and it uses up the same `max_tokens`.

**Think of a taxi.** Effort is the route you ask for, `max_tokens` is the point at which the driver must stop, even on a bridge. The meter runs in both cases, and you pay although you have not arrived.

#### Step by step

The price of a call:

**Formula**

```text
cost = (input tokens x input price + output tokens x output price) / 1,000,000
```

[Prices](https://platform.claude.com/docs/en/about-claude/pricing) per million tokens on 26 December 2026:

| Model                                          | Input | Output |
| ---------------------------------------------- | ----- | ------ |
| Claude Opus 5.6                                | $4.00 | $20.00 |
| Claude Sonnet 5.6 (course default)             | $2.00 | $10.00 |
| Claude Haiku 5.5, prompts up to 100,000 tokens | $0.10 | $0.50  |
| Claude Haiku 5.5, longer prompts               | $0.50 | $2.50  |

```mermaid
flowchart TD
  A["Claude answers"] --> B["Read input_tokens and output_tokens. Thinking is output"]
  B --> C{"Haiku 5.5 and a prompt over 100,000 tokens?"}
  C -->|no| D["Take the normal prices of the model"]
  C -->|yes| X["Take the prices for longer prompts"]
  X --> E
  D --> E["Tokens x price, for input and for output"]
  E --> F["Add both and divide by 1,000,000"]
```

**Effort** has five levels: `low`, `medium`, `high`, `xhigh` and `max`. On all three models the [default is `medium`](https://platform.claude.com/docs/en/build-with-claude/effort). It is a signal and not a budget. A hard question still gets some thinking at `low`. Anthropic publishes [one measured example](https://platform.claude.com/docs/en/build-with-claude/thinking/examples/comparing-effort-levels), one prompt sent to Claude Opus 5.6 at each level:

| Effort     | Output tokens  | Of which thinking |
| ---------- | -------------- | ----------------- |
| `low`    | 468 to 495     | 14 to 16          |
| `medium` | 540 to 569     | 77 to 97          |
| `high`   | 450 to 578     | 19 to 116         |
| `xhigh`  | 655 to 722     | 234 to 275        |
| `max`    | 3,352 to 6,835 | 2,958 to 6,427    |

Look at `high`. It overlaps with `medium`. The levels move an average and promise nothing for a single call. Your own tickets will give other numbers.

#### Worked example

Input from the mock's log line: `in=27 out=142 thinking=90`.

**Output**

```text
(27 x $2.00 + 142 x $10.00) / 1,000,000 = $0.001474
```

The input is under 4% of that. Thinking is 61%. The same question at `low` effort gives `out=67` and `$0.000724`, about half.

The worst case for one attempt with `max_tokens=4096` is 4,096 output tokens, which is `$0.041`, plus the input. That is what the limit is for. It caps the damage. It does not make answers short. If you want two sentences, write "Answer in two sentences" in `system`.

#### In production

- **Set `max_tokens` well above the normal length.** You pay only for tokens that were written. The docs confirm that a higher value has [no downside for the rate limit](https://platform.claude.com/docs/en/api/rate-limits) either.
- **Lower the effort before you change the model**, and test on your own tickets. A cheap answer that a person has to redo is the expensive one.
- **Log an unknown price as unknown.** Zero would look like a free call in the monthly report.
- **The log line is an estimate.** It counts a refusal at full price, although some are free. The invoice in the Claude Console is the truth.

#### Check yourself

<details>
<summary>You want shorter answers and set `max_tokens=100`. What happens?</summary>

The answers do not become shorter. They are cut off, and some are empty because thinking used the limit. Ask for the length in the instructions and keep the limit high.

</details>

<details>
<summary>A call returns `in=2000 out=300` on Sonnet 5.6. What did it cost, and which part dominates?</summary>

(2,000 x 2 + 300 x 10) / 1,000,000 = $0.007. Input is $0.004 and output $0.003. With long prompts, the input can dominate, which leads to the next lesson.

</details>



<a id="lesson-4"></a>

### 6. Lesson 4. The API has no memory

#### The idea

Each request stands alone. The API is **stateless**, a word you know from F1. A chat feels continuous only because your code sends the whole conversation again with every question.

**Think of a doctor who keeps no files.** You bring the complete folder to each visit. The folder grows, and reading it takes longer each time.

#### Step by step

1. Keep a list of messages for each conversation.
2. For a new question, send the list plus the question.
3. If the answer is finished, append the question and then the answer. Append `msg.content` as it is, with its thinking blocks.
4. If the call failed, append nothing. The list still describes a conversation that really happened.

**Only add to the list.** On these models, a thinking block is [tied to everything that came before it](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking#what-a-thinking-block-is-tied-to): the system prompt, the tools and all earlier messages. If you change any of it later, [Claude Sonnet 5.6 answers `400`](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks#outcomes): "The block is bound to a different conversation." Deleting the oldest messages to save money, a common trick in older tutorials, now has that effect.

#### Worked example

Three questions against the mock, with the history sent each time:

| Question                                                      | Input tokens | Answer                                            |
| ------------------------------------------------------------- | ------------ | ------------------------------------------------- |
| Order ord_0001 was charged twice. What should we check first? | 29           | First check whether...                            |
| Which order did I ask about?                                  | 178          | You asked about order ord_0001.                   |
| Write one sentence that I can send to the customer.           | 289          | We are checking the payment for order ord_0001... |

The third question is short, and it is billed for 289 input tokens. Send only the second question by itself and the answer is "I see no order number here."

Now the growth. Suppose the first request has 100 input tokens and each turn adds 300:

| Turns | Input of the last request | Input of all requests together | Cost of the input on Sonnet 5.6 |
| ----- | ------------------------- | ------------------------------ | ------------------------------- |
| 10    | 2,800                     | 14,500                         | $0.029                          |
| 20    | 5,800                     | 59,000                         | $0.118                          |

Twice the turns, about four times the tokens. The total grows with the square of the number of turns.

#### Interactive: what each request carries

Choose what your code sends, then step through four questions.

```mermaid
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

| Your code sends                                | Request 1 | Request 2 | Request 3 | Request 4 | All together | Result                                            |
| ---------------------------------------------- | --------- | --------- | --------- | --------- | ------------ | ------------------------------------------------- |
| The whole conversation                         | 25        | 175       | 325       | 475       | 1,000        | Works                                             |
| Only the new question                          | 25        | 25        | 25        | 25        | 100          | Forgets the order after request 1                 |
| Only the last turn and the question            | 25        | 175       | `400`   |           | 200          | Question 1 is gone, but answer 2 was made with it |
| Everything, with a new system prompt in turn 3 | 25        | 175       | `400`   |           | 200          | The old answers were made with the old prompt     |

"Only the new question" is cheap and gives no error. That is why this bug reaches production.

#### In production

- **Store each conversation under the logged-in user.** Take the user from the verified session and check that the conversation belongs to them. A conversation ID from the browser proves nothing. Otherwise you repeat the mistake from F2 with chat logs.
- **Save exactly what you sent and received**, including thinking blocks. `msg.to_dict()["content"]` gives plain data for a JSON column.
- **Long conversations** need a plan. Start a new conversation with a short summary, or use the API's own tools for [trimming and summarising](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/change-tools-or-instructions#trim-or-summarize-older-turns). Prompt caching makes the repeated part much cheaper. Module I5 covers all of this.
- **The context window** of the three course models is [1 million tokens](https://platform.claude.com/docs/en/about-claude/models/overview). Input, thinking and answer must fit into it together. A large window is no reason to send everything. You pay for each token, and irrelevant text can make the answer worse.
- **If you must delete personal data from a history, delete it.** Privacy comes before keeping the thinking. Then remove the thinking blocks that come after the change.

#### Check yourself

<details>
<summary>The second answer in a chat was refused. Your code had already appended the question. What goes wrong next?</summary>

The list now ends with a question that has no answer, and the next question follows it. Claude sees both and may answer the refused one again. Append both parts only after a finished answer.

</details>

<details>
<summary>You deploy a new system prompt on Tuesday. What happens to chats that began on Monday?</summary>

Their thinking blocks belong to the old prompt, so the next request can fail with `400`. Store the system prompt with the conversation and keep using it. New conversations get the new one.

</details>



<a id="lesson-5"></a>

### 7. Lesson 5. When the call fails

#### The idea

Some failures pass by themselves and some never do. An overloaded server may work in a second. A misspelled model ID will be wrong all day. The SDK knows the difference and repeats only the first kind. You decide how long the user waits, and what they read at the end.

**Think of phoning a busy office.** An engaged tone means try again shortly. "This number does not exist" means stop dialling.

#### Step by step

[By default](https://platform.claude.com/docs/en/api/errors#retries) the SDK repeats a failed request twice, which makes three attempts. It waits between them, as long as the `retry-after` header says, or from 0.5 up to 8 seconds.

| What you catch                                                 | Cause                       | Repeated by the SDK? | Tell the user                 |
| -------------------------------------------------------------- | --------------------------- | -------------------- | ----------------------------- |
| `BadRequestError` (400)                                      | Your request is wrong       | No                   | Our fault, a person will look |
| `AuthenticationError` (401), `PermissionDeniedError` (403) | Credentials or rights       | No                   | Our fault                     |
| `NotFoundError` (404)                                        | Wrong model ID              | No                   | Our fault                     |
| `RateLimitError` (429)                                       | Too many requests or tokens | Yes                  | Try again in a minute         |
| `InternalServerError` (every 5xx, including 529 overloaded)  | Problem on their side       | Yes                  | Try again in a minute         |
| `APITimeoutError`, `APIConnectionError`                    | No answer reached you       | Yes                  | Try again in a minute         |

One `429` is different. When your organisation has reached its [spend limit](https://platform.claude.com/docs/en/api/errors#error-codes), every request fails until somebody raises it. The SDK has its own class for this, `EnforcedSpendLimitReachedError`.

Is it safe to repeat a `POST` here? In F1 you learned to repeat only safe requests. This one changes nothing in your systems. A repeat costs money and does no other harm. That changes in module I1, when an answer can trigger a refund. The call to Claude may be repeated. The refund may not, unless it has an idempotency key.

```mermaid
flowchart TD
  A["Call Claude"] --> B{"Did it work?"}
  B -->|no| C{"Can a repeat help?"}
  B -->|yes| W["Use the answer"]
  C -->|yes: 429, 5xx, no answer| D{"Attempts left?"}
  C -->|no: 400, 401, 403, 404| X["Our fault. A person looks"]
  D -->|no, three attempts are over| E["Tell the user: try again in a minute"]
  D -->|yes| Y["The SDK waits and repeats"]
  Y --> B
```

#### Worked example

Two overloaded replies, then a good one:

**Input: plan two failures**

```text
python mock_claude.py next 529 529
python first_call.py
```

**Output**

```text
claude request_id=req_mock_0010 model=claude-sonnet-5-6 stop=end_turn in=27 out=142 thinking=90 cost=$0.001474 seconds=1.3
First check whether the payment provider shows two captured payments...
```

Your code saw no error. Only `seconds=1.3` hints that something happened. With three failures in a row, the SDK gives up and raises `OverloadedError`.

#### In production

- **The default timeout is [10 minutes](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python#timeouts) per attempt.** With three attempts, a user can wait half an hour. This is the hanging request from the incident.
- **Do not make it too short either.** Without streaming, nothing arrives until the whole answer is written. A timeout shorter than the longest answer you allow turns good answers into failures, three times in a row. We use 120 seconds for 4,096 tokens. The SDK's own check assumes about 128,000 tokens per hour, which gives 115 seconds.
- **Timeouts may cost money.** The docs that I checked do not say whether an answer is billed when you stopped waiting for it. Plan as if it is.
- **`retry-after` wins.** The SDK waits as long as the server asks, even if that is longer than your timeout. If you need a hard limit for the whole call, set it around the call.
- **Do not build your own retry loop on top.** Three attempts inside your three attempts make nine.
- **Log the request ID of failures too.** It is what Anthropic's support asks for.

#### Check yourself

<details>
<summary>A user waits 6 minutes and then sees "busy". The timeout is 120 seconds. How is that possible?</summary>

Three attempts of 120 seconds each, plus the pauses. The timeout applies to one attempt. For a person at a screen, use fewer retries, a smaller limit or streaming (module F5).

</details>

<details>
<summary>Your key was revoked and every call returns 401. Should you raise `max_retries`?</summary>

No. The SDK does not repeat a 401, and it would not help. Fix the credential. An alert on 401 is useful, because it affects every user at once.

</details>



<a id="part-4"></a>

## Part 4 — Production engineering: beyond the lab



<a id="budget-admission"></a>

### 8. Budget admission and cost reservation before dispatch

F3 teaches how to calculate and log the cost after a response. By then the money may already have been spent. For a production multi-tenant assistant, enforce a budget before any paid call, including a retry, and settle the actual cost after every outcome.

**Worked example:** A tenant has 10,000 internal budget units left. Two tickets arrive together and independently forecast a maximum of 6,000 units. If both only read the same available balance, both dispatch and total reserved spend becomes 12,000. Atomically reserve the estimated maximum first; only one is admitted. If the first completes with an actual usage cost of 4,000, release the unused 2,000. A second request can now reserve 6,000. Use integer microdollars or decimal currency, not floating-point balance arithmetic.

#### Budget lifecycle

1. Estimate input using a token-count service or local upper estimate, price the selected model and maximum output/thinking allocation using the approved pricing configuration. Include any paid tools, relevant cache rates and retries/fallbacks; reserve each provider attempt separately. If a provider's costs are not predictable, use a conservative explicit upper bound.
2. In one atomic transaction, enforce tenant, request and feature limits and attach a unique attempt ID. A check followed by a separate increment is racy.
3. Send the request only after reservation succeeds. After a complete response, charge observed usage and release remaining reservation. An actual amount above the estimate is an overrun to record and alert on, not a reason to discard the charge.
4. A client timeout or lost response does not prove there was no charge. Keep the reservation in an unknown state until reconciled; do not immediately free money and repeat without a new reservation.
5. Reconcile with authoritative usage and invoice data, reconcile duplicate completion records by attempt ID, and expire abandoned reservations only under a documented reconciliation policy.

| Scenario | Ledger action |
|---|---|
| Insufficient budget | Reject before API dispatch, offer permitted lower-cost mode or human queue |
| Known response/usage | Settle actual cost and release residual amount |
| Definitely never dispatched | Release reservation |
| Timeout after dispatch | Retain uncertain reservation; investigate provider usage |
| Duplicate completion event | Idempotent settle using attempt ID |

Keep model ID and pricing version on the attempt record. Track reserved and committed spend by tenant, feature, model, failure reason, cost per completed ticket and unknown attempts. Provider rate limits control throughput; they do not substitute for your product's tenant-level budget. Claude's [token counting endpoint](https://platform.claude.com/docs/en/build-with-claude/token-counting) can estimate input before dispatch, but counting does not guarantee exact final billing and has independent limits. This lab uses synthetic budget units, not current model prices, and no API key.

#### Decision flow

```mermaid
flowchart TD
  A["Incoming ticket → estimate worst-case attempt cost"] --> B
  B["Atomic reserve by tenant and attempt ID"] --> C
  C["If insufficient → no dispatch"] --> D
  D["Send call → collect usage or mark unknown"] --> E
  E["Settle observed actual / reconcile uncertain reservation"]
```

#### Working implementation

Run the companion file [`budget_admission_demo.py`](F3_Production_Ready_assets/budget_admission_demo.py). This is a teaching simulation, not a drop-in production service.

```python
"""Offline budget ledger. All amounts are integer mock units, not model prices."""
from threading import Lock

class Budget:
    def __init__(self, limit):
        self.limit, self.spent, self.pending, self.settled = limit, 0, {}, {}
        self.lock = Lock()

    def reserve(self, attempt, maximum):
        if maximum <= 0:
            raise ValueError("positive reservation required")
        with self.lock:
            if attempt in self.pending or attempt in self.settled:
                raise ValueError("duplicate attempt ID: do not redispatch")
            if self.spent + sum(self.pending.values()) + maximum > self.limit:
                return False
            self.pending[attempt] = maximum
            return True

    def settle(self, attempt, actual):
        if actual < 0:
            raise ValueError("negative usage")
        with self.lock:
            if attempt in self.settled:
                if self.settled[attempt] != actual:
                    raise ValueError("inconsistent settlement")
                return
            reserved = self.pending.pop(attempt)
            self.spent += actual
            self.settled[attempt] = actual
            if actual > reserved:
                print("ALERT: estimate exceeded; reconcile")
    
    def unknown(self, attempt):
        # Keep funds reserved; in production store the explicit UNKNOWN state.
        with self.lock:
            if attempt not in self.pending:
                raise ValueError("attempt is not pending")

if __name__ == "__main__":
    b = Budget(10_000)
    assert b.reserve("call1", 6_000)
    assert not b.reserve("call2", 6_000)
    b.settle("call1", 4_000)
    b.settle("call1", 4_000)  # duplicate completion must not double-charge
    assert b.reserve("call2", 6_000)
    b.unknown("call2")
    assert not b.reserve("call3", 1)
    b.settle("call2", 5_000)
    assert b.spent == 9_000 and not b.pending
    assert b.reserve("call3", 1_000)
    b.settle("call3", 0)  # only safe when proved no billable dispatch
    print("Budget admission passed: reservation, duplicate settlement and unknown cost")
```

Expected output:

```text
Budget admission passed: reservation, duplicate settlement and unknown cost
```

#### Check yourself

Why is a per-request token limit not a complete cost guardrail?

<details>
<summary>Show the answer</summary>

It limits a call, not aggregate spend across retries, tenants, input size, tools or concurrent requests. Enforce a budget atomically before dispatch, isolate tenant limits and reconcile actual usage including failures.

</details>



<a id="backpressure"></a>

### 9. Bounded concurrency, backpressure and queue deadlines

Retries make transient failures less visible, but without admission control they can turn a short slowdown into a system-wide outage. Suppose 100 tickets arrive while the model can process only 10 at a time. Launching 100 requests simultaneously stresses sockets, local memory and provider quotas. An unbounded queue is no better: a ticket can wait for minutes and then issue a paid request after its user has disconnected.

#### Separate three limits

- **Concurrency** limits in-flight work; a semaphore permits at most N calls. It is not a per-minute request or token limiter.
- **Queue capacity** limits waiting work; when full, reply quickly with an overload outcome, or enqueue in a durable asynchronous job system with an explicit status.
- **Rate/budget limits** govern requests and tokens over time, per tenant/provider and cost limits (previous section). Acquisition must occur before the provider attempt. Do not bypass admission on a retry.

**Example:** Two active calls, one waiting slot, four tickets. The first two run, the third waits only within its deadline, the fourth is rejected. If the third's deadline expires while queued, it must never reach the provider. The first two release their local permits on success, failure or cancellation. Canceling local wait does not guarantee the provider stopped or avoided billing, so reconcile ambiguous outcomes using the budget ledger.

| Control | If missing |
|---|---|
| Concurrent in-flight cap | Connection pools and upstream overwhelm |
| Maximum waiting count | Memory grows and users time out before dispatch |
| End-to-end monotonic deadline | Work begins after user-visible SLO expires |
| Tenant fairness | One noisy tenant starves others |
| Retry jitter and circuit breaking | Overload triggers additional load |

Use one bounded controller per appropriate worker pool. A local cap is not a fleet-wide cap; allocate capacity across replicas or coordinate through a shared limiter. When the upstream returns 429, honor Retry-After if it fits the remaining deadline, reduce pressure, and coordinate attempts with the SDK's retry settings. Use asynchronous durable jobs for long work, with idempotent result persistence. Prioritize interactive traffic separately from batch jobs. Monitor queue age, rejected count, active calls, throughput, HTTP 429, stop reasons, p95 latency and cost per successful ticket; auto-tune only with bounded limits and measured quality. Consult the provider [rate limits documentation](https://platform.claude.com/docs/en/api/rate-limits) for current quotas. The mock is process-local and deliberately does not implement fleet-wide rate limiting or execute paid calls.

#### Decision flow

```mermaid
flowchart TD
  A["Incoming call → queue admission (limit active + waiting)"] --> B
  B["If full → overload without dispatch"] --> C
  C["Wait for permit within caller deadline"] --> D
  D["Dispatch only while time remains; independently enforce budget"] --> E
  E["Release local capacity on all outcomes; reconcile uncertain remote work"]
```

#### Working implementation

Run the companion file [`backpressure_demo.py`](F3_Production_Ready_assets/backpressure_demo.py). This is a teaching simulation, not a drop-in production service.

```python
"""Pure asyncio overload lab. One event loop; no live model traffic."""
import asyncio

class Overloaded(Exception):
    pass

class Gate:
    def __init__(self, concurrency=2, waiting=1):
        self.slots = asyncio.Semaphore(concurrency)
        self.capacity = concurrency + waiting
        self.admitted = 0

    async def run(self, operation, deadline):
        loop = asyncio.get_running_loop()
        if deadline <= loop.time():
            raise TimeoutError("expired before admission")
        # No await between check and increment: same event loop.
        if self.admitted >= self.capacity:
            raise Overloaded("no waiting capacity")
        self.admitted += 1
        try:
            async with asyncio.timeout_at(deadline):
                async with self.slots:
                    if deadline <= loop.time():
                        raise TimeoutError("expired before dispatch")
                    return await operation()
        finally:
            self.admitted -= 1

async def main():
    gate, release = Gate(), asyncio.Event()
    started = []
    loop = asyncio.get_running_loop()
    async def work(name):
        started.append(name)
        await release.wait()
        return name

    a = asyncio.create_task(gate.run(lambda: work("a"), loop.time() + 5))
    b = asyncio.create_task(gate.run(lambda: work("b"), loop.time() + 5))
    await asyncio.sleep(0)
    c = asyncio.create_task(gate.run(lambda: work("c"), loop.time() + 0.05))
    await asyncio.sleep(0)
    try:
        await gate.run(lambda: work("d"), loop.time() + 5)
    except Overloaded:
        pass
    else:
        raise AssertionError("unbounded admission")
    try:
        await c
    except TimeoutError:
        pass
    else:
        raise AssertionError("queued work should time out")
    assert started == ["a", "b"]
    release.set()
    assert await asyncio.gather(a, b) == ["a", "b"]
    assert gate.admitted == 0
    assert await gate.run(lambda: work("e"), loop.time() + 1) == "e"
    print("Backpressure passed: full queue, expired work and released permits")

if __name__ == "__main__":
    asyncio.run(main())
```

Expected output:

```text
Backpressure passed: full queue, expired work and released permits
```

#### Check yourself

A semaphore of 10 works well on one instance. After scaling to 20 replicas, why may the provider still return 429?

<details>
<summary>Show the answer</summary>

The fleet can now run 200 in-flight calls, and a semaphore neither enforces RPM/TPM nor tenant fairness. Coordinate quotas across replicas, limit queue age and retries, and honor provider hints without violating the user deadline.

</details>



<a id="part-5"></a>

## Part 5 — Implementation: code walkthrough



<a id="code"></a>

### 10. Code walkthrough

This is the complete lab solution. Read it once for the reasons, then close it before you start the lab. `first_call.py` extends the file of the same name from the course archive, and `ask()` still works as before. `chat.py` and the mock are new.

#### Settings

**solution/first_call.py**

```python
log = logging.getLogger("claude")
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-6")
MAX_TOKENS = 4096  # thinking and answer share this
SYSTEM = "You are a support analyst. Answer in two sentences."

# The SDK takes the key and the address from the environment. load_dotenv() puts the key there from the file .env,
# in this folder or in one above it. A value that is already set in the terminal wins.
load_dotenv()
client = Anthropic(timeout=120, max_retries=2)
```

- **One client** for the whole program. It keeps connections open and holds the timeout in one place.
- **No key and no address in the code.** The lab sets `ANTHROPIC_BASE_URL` to the mock. Without that variable, the same file calls the real API.
- **`load_dotenv()`** reads the file `.env`, in the folder of the program or in one above it. It never replaces a variable that is already set. So the fake key of the lab wins over the real one in the file.
- **The model comes from the environment** as well, which lets you compare models without a code change.

#### Cost

**solution/first_call.py**

```python
# Dollars per million tokens (input, output), checked on 26 December 2026.
PRICES = {"claude-sonnet-5-6": (2.00, 10.00),
          "claude-opus-5-6": (4.00, 20.00),
          "claude-haiku-5-5": (0.10, 0.50)}
LONG_HAIKU = (0.50, 2.50)  # prompts over 100,000 tokens


def price(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """Dollars, or None if we do not know the price. Never guess zero."""
    if model not in PRICES:
        return None
    per_input, per_output = PRICES[model]
    if model == "claude-haiku-5-5" and input_tokens > 100_000:
        per_input, per_output = LONG_HAIKU
    return (input_tokens * per_input + output_tokens * per_output) / 1_000_000


def cost(model: str, usage: Usage) -> float | None:
    if usage.cache_creation_input_tokens or usage.cache_read_input_tokens:
        return None  # cached tokens have prices of their own, and this course adds them later
    return price(model, usage.input_tokens, usage.output_tokens)
```

- **`None` for an unknown model.** Remove that check and a new model raises a `KeyError`, after you have already paid for the answer.
- **Haiku has two prices.** Forget the second one and long prompts look five times cheaper than they are.
- **Cached tokens** are reported in fields of their own. This code refuses to guess at their price. Module I5 adds it.
- **`float` is fine for a log line.** For invoices, use whole cents or `Decimal`.

#### Is it finished?

**solution/first_call.py**

```python
class ClaudeStopped(RuntimeError):
    """The API answered with 200, but this answer must not be used."""

    def __init__(self, reason: str, message: Message):
        super().__init__(f"{reason} (request_id={message._request_id})")
        self.reason, self.message = reason, message


class Truncated(ClaudeStopped):
    """The answer is cut off."""


class Refused(ClaudeStopped):
    """Claude declined to answer."""


def text_of(msg: Message) -> str:
    return "".join(block.text for block in msg.content if block.type == "text")


def finished(msg: Message) -> Message:
    """Return the message only if it is complete. Everything unknown is an error."""
    reason = msg.stop_reason
    if reason in ("max_tokens", "model_context_window_exceeded"):
        raise Truncated(reason, msg)
    if reason == "refusal":
        raise Refused(reason, msg)
    if reason != "end_turn":
        raise ClaudeStopped(str(reason), msg)
    if not text_of(msg).strip():
        raise ClaudeStopped("empty answer", msg)
    return msg
```

- **Three classes**, because callers react in three ways. A cut-off answer can be repeated with more room, a refusal needs a person, and the rest is a bug or a surprise.
- **The error carries the message.** The challenge uses that to add up the money spent on cut-off answers.
- **`if reason != "end_turn"`** catches every value that exists now or is added later. Turn it around into a list of bad values, and a new one slips through.

#### The call

**solution/first_call.py**

```python
def call_claude(messages: list[MessageParam], *, system: str = SYSTEM,
                max_tokens: int = MAX_TOKENS, effort: str = "medium") -> Message:
    start = time.monotonic()
    try:
        msg = client.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            output_config={"effort": effort},
        )
        if not isinstance(msg, Message):
            raise anthropic.APIConnectionError(
                message="the reply was not JSON from the API", request=None)
    except anthropic.APIError as e:
        log.error("claude failed error=%s status=%s request_id=%s seconds=%.1f", type(e).__name__,
                  getattr(e, "status_code", None), getattr(e, "request_id", None), time.monotonic() - start)
        raise
    record(msg, time.monotonic() - start)  # before the check: a cut-off answer costs money too
    return finished(msg)


def record(msg: Message, seconds: float) -> None:
    usage, dollars = msg.usage, cost(MODEL, msg.usage)
    details = usage.output_tokens_details
    log.info("claude request_id=%s model=%s stop=%s in=%d out=%d thinking=%d cost=%s seconds=%.1f",
             msg._request_id, msg.model, msg.stop_reason, usage.input_tokens, usage.output_tokens,
             details.thinking_tokens if details else 0,
             "unknown" if dollars is None else f"${dollars:.6f}", seconds)


def ask(question: str, **options) -> str:
    return text_of(call_claude([{"role": "user", "content": question}], **options))
```

- **`record` comes before `finished`.** The course's original file raised its error first. The cut-off answers cost money and left no trace.
- **The `isinstance` check** looks odd. If a company proxy answers `200` with a web page, the SDK hands you a plain string. Without the check, the next line fails with a confusing `AttributeError`.
- **The log holds numbers and IDs, never the text.** Tickets contain names, addresses and sometimes card numbers.
- **`raise`** without an argument passes the original error on. The caller still sees its type.

#### Words for the customer

**solution/first_call.py**

```python
def explain(error: Exception) -> str:
    """A sentence for the customer. The details stay in the log."""
    match error:
        case Truncated():
            return "The answer was cut off, so we are not showing it."
        case Refused():
            return "The assistant cannot help with this request. A person will look at it."
        case anthropic.EnforcedSpendLimitReachedError():
            return "Something is wrong on our side. A person will look at it."
        case anthropic.RateLimitError() | anthropic.InternalServerError() | anthropic.APIConnectionError():
            return "The assistant is busy. Please try again in a minute."
        case _:
            return "Something is wrong on our side. A person will look at it."
```

- **The order matters.** `EnforcedSpendLimitReachedError` is a kind of `RateLimitError`. Below it, the first case would never be reached.
- **`InternalServerError`** covers every 5xx, and `APIConnectionError` includes timeouts.
- **The last case** covers everything we did not think of, without showing details to the outside.

#### The conversation

**solution/chat.py**

```python
class Chat:
    def __init__(self, system: str = SYSTEM):
        self.system = system  # fixed for the whole conversation
        self.messages: list[MessageParam] = []

    def send(self, text: str, **options) -> str:
        question: MessageParam = {"role": "user", "content": text}
        msg = call_claude([*self.messages, question], system=self.system, **options)
        # Only a finished turn enters the history, and it enters unchanged.
        self.messages += [question, {"role": "assistant", "content": msg.content}]
        return text_of(msg)
```

- **`[*self.messages, question]`** builds a new list. If the call fails, `self.messages` is untouched.
- **`msg.content` goes back unchanged.** Send only the text and Claude loses its earlier reasoning.
- **Real services** keep this list in a database. This class lives in memory and ends with the program.

#### The mock

`mock_claude.py` is supplied. You do not need to write it, and the [solutions](#solutions) show it in full. It checks the rules that matter here: credentials, model names, old parameters, prefill and edited histories. It also plays planned failures.



<a id="part-6"></a>

## Part 6 — Hands-on lab and deliberate failure testing



<a id="lab"></a>

### 11. Guided lab


> The updated F3_code.zip includes both new starters, solutions and tests. During the original lab steps, run python -m pytest -q tests --ignore=tests/test_production_ready.py to reproduce the earlier test counts. After both production steps are complete, run python -m pytest -q tests; the full reference solution has 49 passing tests.
You will fill in the `TODO` lines in two files in `starter/`: `first_call.py` and `chat.py`.

#### Step 1. Set up

Unzip `F3_code.zip` and open a terminal in the `F3_code` folder.

macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q tests
```

Windows PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q tests
```

If PowerShell blocks the activate script, run `Set-ExecutionPolicy -Scope Process RemoteSigned` in the same window and try again.

**Expected last line**

```text
23 failed, 14 passed, 1 skipped
```

The skipped file belongs to the challenge. The tests start their own mock. They never reach the real API.

#### Step 2. Make the first call

Start the mock in this terminal:

macOS or Linux:

```bash
cd starter
python -m uvicorn mock_claude:app --port 9002
```

Windows PowerShell:

```powershell
cd starter
python -m uvicorn mock_claude:app --port 9002
```

Open a second terminal in `F3_code`. This is your **client terminal**. Point the SDK at the mock and give it a fake key:

macOS or Linux:

```bash
source .venv/bin/activate
cd starter
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
python first_call.py
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
cd starter
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
$env:ANTHROPIC_API_KEY="not-a-real-key"
python first_call.py
```

**Expected**

```text
sending to http://127.0.0.1:9002
First check whether the payment provider shows two captured payments or one payment and one authorization that will expire. If both were captured, check whether a refund already exists before you create one.
```

**Check the first line every time.** If it says `https://api.anthropic.com`, the variable is missing in this terminal, and the call is real as soon as you have a key in `.env`.

Now lower the limit:

macOS or Linux:

```bash
python first_call.py --max-tokens 110
python first_call.py --max-tokens 50
```

Windows PowerShell:

```powershell
python first_call.py --max-tokens 110
python first_call.py --max-tokens 50
```

The first prints half a sentence and the second an empty line. Neither reports a problem. The mock's terminal shows `stop_reason=max_tokens` for both.

#### Step 3. Stop unfinished answers

Complete `finished` in `first_call.py`. Repeat the two commands from step 2:

**Expected, both times**

```text
The answer was cut off, so we are not showing it.
```

You will see this sentence only after step 6. Until then it says `Something is wrong on our side. A person will look at it.` The tests look at the error itself. Run them from the `F3_code` folder:

macOS or Linux:

```bash
python -m pytest -q tests -k stop
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k stop
```

**Expected last line**

```text
6 passed, 1 skipped, 31 deselected
```

#### Step 4. Log every call

Complete `price`, `record` and the logging of failed requests in `call_claude`. Then compare two effort levels:

macOS or Linux:

```bash
python first_call.py --effort low
python first_call.py --effort high
```

Windows PowerShell:

```powershell
python first_call.py --effort low
python first_call.py --effort high
```

**Expected log lines**

```text
claude request_id=req_mock_0005 model=claude-sonnet-5-6 stop=end_turn in=27 out=67 thinking=15 cost=$0.000724 seconds=0.0
claude request_id=req_mock_0006 model=claude-sonnet-5-6 stop=end_turn in=27 out=162 thinking=110 cost=$0.001674 seconds=0.0
```

Your request IDs will differ. The mock answers at once. Compare times only with the real API, in step 7.

macOS or Linux:

```bash
python -m pytest -q tests -k log
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k log
```

**Expected last line**

```text
10 passed, 1 skipped, 27 deselected
```

#### Step 5. Remember the conversation

Run `python chat.py` first. The second answer is "I see no order number here. Please send it to me."

Complete `send` in `chat.py` and run it again:

**Expected (log lines and the first answer left out)**

```text
You:    Which order did I ask about?
Claude: You asked about order ord_0001.

You:    Write one sentence that I can send to the customer.
Claude: We are checking the payment for order ord_0001 and will write to you today.
```

Look at `in=` in the three log lines: 29, 178, 289.

macOS or Linux:

```bash
python -m pytest -q tests/test_chat.py
```

Windows PowerShell:

```powershell
python -m pytest -q tests/test_chat.py
```

**Expected last line**

```text
7 passed
```

#### Step 6. Survive failures

Set the timeout and the retries on the client. Add the check for a reply that is not a `Message`. Complete `explain`. Then plan some failures:

macOS or Linux:

```bash
python mock_claude.py next 529 529
python first_call.py
python mock_claude.py next 529 529 529
python first_call.py
python mock_claude.py next refusal
python first_call.py
```

Windows PowerShell:

```powershell
python mock_claude.py next 529 529
python first_call.py
python mock_claude.py next 529 529 529
python first_call.py
python mock_claude.py next refusal
python first_call.py
```

**Expected (shortened)**

```text
claude request_id=req_mock_0012 ... stop=end_turn ... seconds=1.3
First check whether the payment provider shows two captured payments...

claude failed error=OverloadedError status=529 request_id=req_mock_0015 seconds=1.2
The assistant is busy. Please try again in a minute.

claude request_id=req_mock_0016 ... stop=refusal in=27 out=0 ...
The assistant cannot help with this request. A person will look at it.
```

Also try `slow`, `html`, `empty`, `400` and `429`. For the spend limit, plan `spend_limit spend_limit spend_limit`, because the SDK repeats this `429` twice as well. The message is then "Something is wrong on our side", since waiting a minute would not help.

macOS or Linux:

```bash
python -m pytest -q tests -k failure
python -m pytest -q tests
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k failure
python -m pytest -q tests
```

**Expected last lines**

```text
11 passed, 1 skipped, 26 deselected
37 passed, 1 skipped
```

#### Step 7. Optional: call the real API

This step sends requests to Anthropic and costs money. One attempt of `first_call.py` costs `$0.041` plus a few input tokens at the very most, and usually far less. Set a spend limit in the [Claude Console](https://platform.claude.com) first. In our run on 30 December 2026, low effort cost $0.0013, high effort $0.0016, and the three questions of `chat.py` $0.0038 together.

Create a key in the Console. Then make a text file with the name `.env` in the folder above `F3_code`, so that all later labs find it too. It has one line:

**.env**

```text
ANTHROPIC_API_KEY=<your key>
```

Never commit this file, and never paste the key into a program or a chat. If the folder is a git repository, put `.env` into its `.gitignore` first.

Remove the two lab variables and call:

macOS or Linux:

```bash
unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
python first_call.py --effort low
python first_call.py --effort high
python chat.py
```

Windows PowerShell:

```powershell
Remove-Item Env:ANTHROPIC_BASE_URL, Env:ANTHROPIC_API_KEY
python first_call.py --effort low
python first_call.py --effort high
python chat.py
```

Write down tokens, seconds and cost for both effort levels. Run each three times, because single runs vary. Then set the two lab variables again before you continue.

#### Step 8. Budget admission and cost reservation before dispatch

From the extracted F3_code folder (also available under labs/), with its virtual environment active. Complete the TODOs in starter/ and run the targeted pytest suite. The corresponding solution/ file is the reference implementation:

```bash
python starter/budget_admission_demo.py
python -m pytest -q tests/test_production_ready.py
# Reference: python solution/budget_admission_demo.py
```

Run the ledger demo. Increase the second reservation from 6,000 to 7,000 and explain why it is denied even after the first settles. Simulate a cost overrun and observe the alert and real spent value. Identify the boundary around first_call.py where you would reserve before dispatch and settle usage after each attempt. Do not count a client timeout as a zero-cost call.

<details>
<summary>Expected result</summary>

```text
Budget admission passed: reservation, duplicate settlement and unknown cost
```

</details>

- [ ] I ran the demo and can explain the failure cases.

#### Step 9. Bounded concurrency, backpressure and queue deadlines

From the extracted F3_code folder (also available under labs/), with its virtual environment active. Complete the TODOs in starter/ and run the targeted pytest suite. The corresponding solution/ file is the reference implementation:

```bash
python starter/backpressure_demo.py
python -m pytest -q tests/test_production_ready.py
# Reference: python solution/backpressure_demo.py
```

Run the async gate simulation on Python 3.11+. Set waiting=0 and run again; admission for the third ticket now fails immediately (adapt the expected assertion). Restore the configuration. Set a longer deadline for ticket c and release the first calls; it should run only after a permit is available. Sketch how to wrap your model-call service, including SDK retry ownership, queue-age logging and reservations for retries.

<details>
<summary>Expected result</summary>

```text
Backpressure passed: full queue, expired work and released permits
```

</details>

- [ ] I ran the demo and can explain the failure cases.



<a id="break"></a>

### 12. Break it on purpose

For these, the mock must be running and the two lab variables must be set.

#### Failure 1. Take the first block

In `text_of`, replace the line with `return msg.content[0].text` and run `python first_call.py`.

**What you see (last line)**

```text
AttributeError: 'ThinkingBlock' object has no attribute 'text'
```

**Diagnose it:** the message names the type of the block. Print `[block.type for block in msg.content]` and you see `['thinking', 'text']`. On the real API this error comes and goes, because easy questions may have no thinking block. A bug that appears only on hard tickets is easy to blame on the model.

**Fix:** select blocks by type.

#### Failure 2. A timeout that is too short

Set `timeout=2` on the client. The mock's `slow` event waits 5 seconds before it answers.

macOS or Linux:

```bash
python mock_claude.py next slow slow slow
python first_call.py
```

Windows PowerShell:

```powershell
python mock_claude.py next slow slow slow
python first_call.py
```

**Your terminal**

```text
claude failed error=APITimeoutError status=None request_id=None seconds=7.4
The assistant is busy. Please try again in a minute.
```

**The mock's terminal, a few seconds later**

```text
answered: 142 output tokens, stop_reason=end_turn
answered: 142 output tokens, stop_reason=end_turn
answered: 142 output tokens, stop_reason=end_turn
```

**Diagnose it:** the service was not down. It wrote three complete answers and nobody read them. The clues are `request_id=None`, which means that no response arrived, and a duration close to three times the timeout. An overloaded API would show a status and an ID.

**Fix:** put `timeout=120` back. If that is too long for your users, lower `max_tokens` and the effort first, then the timeout.

#### Failure 3. Save money by forgetting

In `Chat.send`, add this line after `self.messages += ...`:

**Add**

```python
        self.messages = self.messages[-2:]
```

**What you see from python chat.py (shortened)**

```text
Claude: You asked about order ord_0001.
claude failed error=BadRequestError status=400 request_id=req_mock_0010 seconds=0.0
Something is wrong on our side. A person will look at it.
```

**Diagnose it:** the second turn works and the third fails. At that point the first question is gone, and the second answer still carries a thinking block that was made with it. Add `print(e.message)` in `call_claude` to see the reason: "The block is bound to a different conversation." In production this shows up only in longer chats, which short tests do not cover.

**Fix:** remove the line. Lesson 4 lists better ways to shorten a conversation.



<a id="challenge"></a>

### 13. Challenge lab

A cut-off answer can be repeated with more room. Without a limit, that loop can become expensive. Build a version with a budget.

Create `starter/budget.py` with:

- `OverBudget`, an exception.
- `ask_within(question, budget, max_tokens=1024, ceiling=16_000)`, which returns the text of a finished answer. `budget` is in dollars.
- Before each call, work out what it could cost at most. If that plus the money already spent is more than the budget, raise `OverBudget` and send nothing.
- If the answer stops at `max_tokens`, double the limit and try again, never above `ceiling`. Raise `Truncated` if the ceiling did not help.
- Do not repeat after a refusal or a full context window.
- If the price of the model is unknown, raise `ValueError` before any call.

macOS or Linux:

```bash
python -m pytest -q tests/test_challenge.py
```

Windows PowerShell:

```powershell
python -m pytest -q tests/test_challenge.py
```

You are done when it prints `8 passed`.

<details>
<summary>Hint 1: how to know the input tokens before the call</summary>

The API can count them: `client.messages.count_tokens(model=..., system=..., messages=...)` returns an object with `input_tokens`. Counting is [free](https://platform.claude.com/docs/en/build-with-claude/token-counting) and the result is an estimate.

</details>

<details>
<summary>Hint 2: the worst case</summary>

The output can never be longer than `max_tokens`. The worst case is therefore `price(MODEL, prompt, max_tokens)`. After a cut-off answer, `e.message.usage` tells you what it really used.

</details>

<details>
<summary>Hint 3: two reasons for one error</summary>

`Truncated` is raised for `max_tokens` and for `model_context_window_exceeded`. More room helps only with the first. Look at `e.reason`.

</details>



<a id="solutions"></a>

### 14. Solutions

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the code is shown in the [code walkthrough](#code). Check the supplied version with:

macOS or Linux:

```bash
python -m pytest -q tests --target solution
```

Windows PowerShell:

```powershell
python -m pytest -q tests --target solution
```

**Expected last line**

```text
45 passed
```

<details>
<summary>Show the full `first_call.py`</summary>

**solution/first_call.py**

```python
"""One careful call to Claude: send, log, check, and only then use the answer."""
import argparse
import logging
import os
import sys
import time

import anthropic
from anthropic import Anthropic
from anthropic.types import Message, MessageParam, Usage
from dotenv import load_dotenv

log = logging.getLogger("claude")
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-6")
MAX_TOKENS = 4096  # thinking and answer share this
SYSTEM = "You are a support analyst. Answer in two sentences."

# The SDK takes the key and the address from the environment. load_dotenv() puts the key there from the file .env,
# in this folder or in one above it. A value that is already set in the terminal wins.
load_dotenv()
client = Anthropic(timeout=120, max_retries=2)

# Dollars per million tokens (input, output), checked on 26 December 2026.
PRICES = {"claude-sonnet-5-6": (2.00, 10.00),
          "claude-opus-5-6": (4.00, 20.00),
          "claude-haiku-5-5": (0.10, 0.50)}
LONG_HAIKU = (0.50, 2.50)  # prompts over 100,000 tokens


def price(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """Dollars, or None if we do not know the price. Never guess zero."""
    if model not in PRICES:
        return None
    per_input, per_output = PRICES[model]
    if model == "claude-haiku-5-5" and input_tokens > 100_000:
        per_input, per_output = LONG_HAIKU
    return (input_tokens * per_input + output_tokens * per_output) / 1_000_000


def cost(model: str, usage: Usage) -> float | None:
    if usage.cache_creation_input_tokens or usage.cache_read_input_tokens:
        return None  # cached tokens have prices of their own, and this course adds them later
    return price(model, usage.input_tokens, usage.output_tokens)


class ClaudeStopped(RuntimeError):
    """The API answered with 200, but this answer must not be used."""

    def __init__(self, reason: str, message: Message):
        super().__init__(f"{reason} (request_id={message._request_id})")
        self.reason, self.message = reason, message


class Truncated(ClaudeStopped):
    """The answer is cut off."""


class Refused(ClaudeStopped):
    """Claude declined to answer."""


def text_of(msg: Message) -> str:
    return "".join(block.text for block in msg.content if block.type == "text")


def finished(msg: Message) -> Message:
    """Return the message only if it is complete. Everything unknown is an error."""
    reason = msg.stop_reason
    if reason in ("max_tokens", "model_context_window_exceeded"):
        raise Truncated(reason, msg)
    if reason == "refusal":
        raise Refused(reason, msg)
    if reason != "end_turn":
        raise ClaudeStopped(str(reason), msg)
    if not text_of(msg).strip():
        raise ClaudeStopped("empty answer", msg)
    return msg


def call_claude(messages: list[MessageParam], *, system: str = SYSTEM,
                max_tokens: int = MAX_TOKENS, effort: str = "medium") -> Message:
    start = time.monotonic()
    try:
        msg = client.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            output_config={"effort": effort},
        )
        if not isinstance(msg, Message):
            raise anthropic.APIConnectionError(
                message="the reply was not JSON from the API", request=None)
    except anthropic.APIError as e:
        log.error("claude failed error=%s status=%s request_id=%s seconds=%.1f", type(e).__name__,
                  getattr(e, "status_code", None), getattr(e, "request_id", None), time.monotonic() - start)
        raise
    record(msg, time.monotonic() - start)  # before the check: a cut-off answer costs money too
    return finished(msg)


def record(msg: Message, seconds: float) -> None:
    usage, dollars = msg.usage, cost(MODEL, msg.usage)
    details = usage.output_tokens_details
    log.info("claude request_id=%s model=%s stop=%s in=%d out=%d thinking=%d cost=%s seconds=%.1f",
             msg._request_id, msg.model, msg.stop_reason, usage.input_tokens, usage.output_tokens,
             details.thinking_tokens if details else 0,
             "unknown" if dollars is None else f"${dollars:.6f}", seconds)


def ask(question: str, **options) -> str:
    return text_of(call_claude([{"role": "user", "content": question}], **options))


def explain(error: Exception) -> str:
    """A sentence for the customer. The details stay in the log."""
    match error:
        case Truncated():
            return "The answer was cut off, so we are not showing it."
        case Refused():
            return "The assistant cannot help with this request. A person will look at it."
        case anthropic.EnforcedSpendLimitReachedError():
            return "Something is wrong on our side. A person will look at it."
        case anthropic.RateLimitError() | anthropic.InternalServerError() | anthropic.APIConnectionError():
            return "The assistant is busy. Please try again in a minute."
        case _:
            return "Something is wrong on our side. A person will look at it."


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="?", default="Customer was charged twice. What should we check first?")
    parser.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--max-tokens", type=int, default=MAX_TOKENS)
    args = parser.parse_args()
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.INFO)
    log.info("sending to %s", client.base_url)
    try:
        print(ask(args.question, effort=args.effort, max_tokens=args.max_tokens))
    except (ClaudeStopped, anthropic.APIError) as e:
        sys.exit(explain(e))
```

</details>

<details>
<summary>Show the full `chat.py`</summary>

**solution/chat.py**

```python
"""A conversation. The API remembers nothing, so this class does."""
import logging
import sys

import anthropic
from anthropic.types import MessageParam

from first_call import SYSTEM, ClaudeStopped, call_claude, explain, log, text_of


class Chat:
    def __init__(self, system: str = SYSTEM):
        self.system = system  # fixed for the whole conversation
        self.messages: list[MessageParam] = []

    def send(self, text: str, **options) -> str:
        question: MessageParam = {"role": "user", "content": text}
        msg = call_claude([*self.messages, question], system=self.system, **options)
        # Only a finished turn enters the history, and it enters unchanged.
        self.messages += [question, {"role": "assistant", "content": msg.content}]
        return text_of(msg)


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.INFO)
    chat = Chat()
    for question in ("Order ord_0001 was charged twice. What should we check first?",
                     "Which order did I ask about?",
                     "Write one sentence that I can send to the customer."):
        print(f"\nYou:    {question}")
        try:
            print(f"Claude: {chat.send(question)}")
        except (ClaudeStopped, anthropic.APIError) as e:
            sys.exit(explain(e))
```

</details>

<details>
<summary>Show the mock</summary>

**solution/mock_claude.py**

```python
"""A stand-in for the Claude API, so that the lab costs nothing.

Start it:           python -m uvicorn mock_claude:app --port 9002
Plan its replies:   python mock_claude.py next 529 529

It copies the shape and the rules of the real Messages API. The answers are canned.
Token counts are rough guesses. Never use its numbers to plan real costs."""
import asyncio
import hashlib
import json
import re
import sys
import urllib.request
from itertools import count

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

MODELS = {"claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"}
THINKING = {"low": 15, "medium": 90, "high": 110, "xhigh": 250, "max": 3000}
ERRORS = {400: "invalid_request_error", 401: "authentication_error", 403: "permission_error",
          404: "not_found_error", 429: "rate_limit_error", 500: "api_error", 529: "overloaded_error"}
STOPS = {"refusal", "model_context_window_exceeded", "pause_turn"}
OTHERS = {"slow", "html", "empty", "spend_limit"}
numbers = count(1)

app = FastAPI()
app.state.next = []  # planned events, used up one per request
app.state.seen = []  # every request body that arrived
app.state.slow_seconds = 5


def problem(status: int, message: str, **more) -> JSONResponse:
    request_id = f"req_mock_{next(numbers):04}"
    body = {"type": "error", "error": {"type": ERRORS.get(status, "api_error"), "message": message, **more},
            "request_id": request_id}
    return JSONResponse(body, status, headers={"request-id": request_id})


def blocks(message: dict) -> list[dict]:
    content = message["content"]
    return [{"type": "text", "text": content}] if isinstance(content, str) else content


def words(messages: list[dict]) -> str:
    return " ".join(b.get("text", "") for m in messages for b in blocks(m))


def tokens(text: str) -> int:
    return len(text) // 4 + 1


def signature(system: str, before: list[dict]) -> str:
    """A thinking block belongs to exactly what came before it."""
    seen = [[m["role"], [[b["type"], b.get("text") or b.get("signature")] for b in blocks(m)]] for m in before]
    return hashlib.sha256(json.dumps([system, seen]).encode()).hexdigest()[:24]


def mistake(body: dict) -> str | None:
    """The rules of the real API that matter in this module."""
    messages = body.get("messages")
    if not messages:
        return "messages: at least one message is required"
    if messages[-1]["role"] == "assistant":
        return "This model does not support assistant message prefill. The conversation must end with a user message."
    if {"temperature", "top_p", "top_k"} & body.keys():
        return "temperature, top_p and top_k are not supported"
    if body.get("thinking", {}).get("type", "adaptive") != "adaptive":
        return "thinking.type: only adaptive is supported on this model"
    for i, message in enumerate(messages):
        for k, block in enumerate(blocks(message)):
            if block["type"] == "thinking" and block["signature"] != signature(body.get("system", ""), messages[:i]):
                return (f"messages.{i}.content.{k}: Invalid `signature` in `thinking` block. "
                        "The block is bound to a different conversation.")


def reply(messages: list[dict]) -> str:
    question = words(messages[-1:]).lower()
    order = re.findall(r"ord_\d+", words(messages))
    if "which order" in question:
        return f"You asked about order {order[-1]}." if order else "I see no order number here. Please send it to me."
    if "charged twice" in question:
        return ("First check whether the payment provider shows two captured payments or one payment and one "
                "authorization that will expire. If both were captured, check whether a refund already exists "
                "before you create one.")
    if order:
        return f"We are checking the payment for order {order[-1]} and will write to you today."
    return "I would check the order status first. Then compare it with the payment record."


@app.middleware("http")
async def credentials(request: Request, call_next):
    if request.url.path.startswith("/v1/") and not (
            request.headers.get("authorization") or request.headers.get("x-api-key")):
        return problem(401, "authentication required")
    return await call_next(request)


@app.post("/v1/messages/count_tokens")
async def count_tokens(body: dict):
    return {"input_tokens": tokens(body.get("system", "") + words(body["messages"]))}


@app.post("/v1/messages")
async def create(body: dict):
    app.state.seen.append(body)
    event = app.state.next.pop(0) if app.state.next else ""
    if event.isdigit():
        response = problem(int(event), "planned failure")
        if event == "429":
            response.headers["retry-after"] = "1"
        return response
    if event == "spend_limit":
        return problem(429, "You have reached your API usage limits",
                       details={"error_code": "enforced_spend_limit_reached"})
    if event == "html":
        return HTMLResponse("<h1>Welcome to the company proxy</h1>")
    if event == "slow":
        await asyncio.sleep(app.state.slow_seconds)
    if body.get("model") not in MODELS:
        return problem(404, f"model: {body.get('model')}")
    if message := mistake(body):
        return problem(400, message)

    system, messages, limit = body.get("system", ""), body["messages"], body["max_tokens"]
    text = "" if event in ("refusal", "empty") else reply(messages)
    thinking = THINKING[body.get("output_config", {}).get("effort", "medium")]
    if event == "refusal":
        thinking = 0
    stop = event if event in STOPS else "end_turn"
    if stop == "end_turn" and thinking + tokens(text) > limit:
        stop, thinking = "max_tokens", min(thinking, limit)
        text = text[:(limit - thinking) * 4]

    content = [{"type": "thinking", "thinking": "", "signature": signature(system, messages)}] if thinking else []
    content += [{"type": "text", "text": text}] if text else []
    used = limit if stop == "max_tokens" else thinking + (tokens(text) if text else 0)
    print(f"answered: {used} output tokens, stop_reason={stop}", flush=True)
    number = next(numbers)
    return JSONResponse({
        "id": f"msg_mock_{number:04}", "type": "message", "role": "assistant", "model": body["model"],
        "content": content, "stop_reason": stop, "stop_sequence": None,
        "stop_details": {"type": "refusal", "category": "cyber", "explanation": None} if stop == "refusal" else None,
        "usage": {"input_tokens": tokens(system + words(messages)) + sum(  # old thinking is input too
                      THINKING["medium"] for m in messages for b in blocks(m) if b["type"] == "thinking"),
                  "output_tokens": used, "output_tokens_details": {"thinking_tokens": thinking},
                  "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
    }, headers={"request-id": f"req_mock_{number:04}"})


@app.post("/mock/next")
async def plan(events: list[str]):
    for event in events:
        if not (event.isdigit() and 400 <= int(event) < 600) and event not in STOPS | OTHERS:
            raise HTTPException(400, f"unknown event {event}. Use a status such as 529, or one of {STOPS | OTHERS}")
    app.state.next = events
    return {"planned": events}


if __name__ == "__main__":
    if sys.argv[1:2] != ["next"]:
        sys.exit(__doc__)
    request = urllib.request.Request("http://127.0.0.1:9002/mock/next", json.dumps(sys.argv[2:]).encode(),
                                     {"Content-Type": "application/json"})
    try:
        print(urllib.request.urlopen(request).read().decode())
    except urllib.error.HTTPError as e:
        sys.exit(e.read().decode())
```

</details>

<details>
<summary>Show the challenge solution</summary>

**solution/budget.py**

```python
"""Challenge: rerun a cut-off answer with more room, but never plan to spend more than the budget."""
from first_call import MODEL, SYSTEM, Truncated, call_claude, client, cost, price, text_of


class OverBudget(RuntimeError):
    """The next call could cost more than what is left. It was not sent."""


def ask_within(question: str, budget: float, max_tokens: int = 1024, ceiling: int = 16_000) -> str:
    messages = [{"role": "user", "content": question}]
    prompt = client.messages.count_tokens(model=MODEL, system=SYSTEM, messages=messages).input_tokens
    spent = 0.0
    while True:
        worst = price(MODEL, prompt, max_tokens)
        if worst is None:
            raise ValueError(f"no price for {MODEL}, so no budget can be kept")
        if spent + worst > budget:
            raise OverBudget(f"spent ${spent:.6f}, next call up to ${worst:.6f}, budget ${budget:.6f}")
        try:
            return text_of(call_claude(messages, max_tokens=max_tokens))
        except Truncated as e:
            # A full context window does not get better with a higher limit.
            if e.reason != "max_tokens" or max_tokens >= ceiling:
                raise
            spent += cost(MODEL, e.message.usage) or worst
            max_tokens = min(max_tokens * 2, ceiling)
```

- **The check runs before the call**, with the worst case. Checking afterwards tells you only that the money is gone.
- **Doubling** reaches a large limit in few steps. Each step pays for the answer from the start, so begin with a sensible limit.
- **What the budget does not see:** attempts that the SDK repeats inside one call, for example after a timeout. For a strict budget, use `client.with_options(max_retries=0)`.

</details>

<details>
<summary>Show the tests</summary>

**tests/test_first_call.py**

```python
import logging

import anthropic
import pytest
from anthropic.types import Usage

import first_call
from first_call import ClaudeStopped, Refused, Truncated, ask, call_claude, cost, explain, price

QUESTION = "Customer was charged twice."


@pytest.fixture
def lines(caplog):
    caplog.set_level(logging.INFO, "claude")
    return lambda: [r.getMessage() for r in caplog.records if r.name == "claude"]


def test_answer_is_the_text_and_not_the_first_block(mock):
    assert ask(QUESTION).startswith("First check")


def test_request_carries_the_settings(mock):
    ask(QUESTION, effort="low", max_tokens=900, system="Be brief.")
    sent = mock.seen[0]
    assert (sent["output_config"], sent["max_tokens"], sent["system"]) == ({"effort": "low"}, 900, "Be brief.")


# Step 3: stop reasons
@pytest.mark.parametrize("limit", [50, 110])  # no answer at all, and half an answer
def test_stop_at_max_tokens_is_an_error(mock, limit):
    with pytest.raises(Truncated) as e:
        ask(QUESTION, max_tokens=limit)
    assert e.value.reason == "max_tokens"


@pytest.mark.parametrize("event, kind", [("refusal", Refused), ("model_context_window_exceeded", Truncated),
                                         ("pause_turn", ClaudeStopped), ("empty", ClaudeStopped)])
def test_stop_other_reasons_are_errors(mock, event, kind):
    mock.next = [event]
    with pytest.raises(kind) as e:
        ask(QUESTION)
    assert type(e.value) is kind and event.split("_")[0] in e.value.reason
    assert e.value.message._request_id in str(e.value)
    assert len(mock.seen) == 1  # an answer is never retried, only a failed request


# Step 4: one log line per call, with its cost
def test_log_has_id_reason_tokens_and_cost(mock, lines):
    ask(QUESTION, effort="low")
    [line] = lines()
    for part in ("request_id=req_mock_", "stop=end_turn", "thinking=15", "out=67", "in=20", "cost=$0.000710"):
        assert part in line


def test_log_a_cut_off_answer_too(mock, lines):
    with pytest.raises(ClaudeStopped):
        ask(QUESTION, max_tokens=50)
    assert "stop=max_tokens" in lines()[0] and "out=50" in lines()[0]


def test_log_a_failed_request(mock, lines):
    mock.next = ["400"]
    with pytest.raises(anthropic.BadRequestError) as e:
        ask(QUESTION)
    [line] = lines()
    assert "status=400" in line and f"request_id={e.value.request_id}" in line


def test_log_never_holds_the_customers_text(mock, lines):
    ask("My card is 0000-TEST and I was charged twice.")
    assert "0000-TEST" not in " ".join(lines())


@pytest.mark.parametrize("model, tokens, dollars", [
    ("claude-sonnet-5-6", (1_000_000, 100_000), 3.00),
    ("claude-opus-5-6", (1_000_000, 100_000), 6.00),
    ("claude-haiku-5-5", (100_000, 10_000), 0.015),
    ("claude-haiku-5-5", (100_001, 10_000), 0.0750005),  # the long prompt price
    ("some-new-model", (10, 10), None)])
def test_log_price(model, tokens, dollars):
    assert price(model, *tokens) == (None if dollars is None else pytest.approx(dollars))


def test_log_cached_tokens_have_no_price_yet():
    assert cost("claude-sonnet-5-6", Usage(input_tokens=10, output_tokens=10, cache_read_input_tokens=5)) is None


# Step 6: failures
@pytest.mark.parametrize("status", ["429", "529"])
def test_failure_that_passes_is_hidden_by_the_sdk(mock, status):
    mock.next = [status]
    assert ask(QUESTION)
    assert len(mock.seen) == 2


def test_failure_that_stays_gives_up_after_three_attempts(mock):
    mock.next = ["529"] * 5
    with pytest.raises(anthropic.OverloadedError) as e:
        ask(QUESTION)
    assert len(mock.seen) == 3
    assert "try again" in explain(e.value)


@pytest.mark.parametrize("status", ["400", "401", "403"])
def test_failure_of_ours_is_not_retried(mock, status):
    mock.next = [status]
    with pytest.raises(anthropic.APIStatusError) as e:
        ask(QUESTION)
    assert len(mock.seen) == 1
    assert "our side" in explain(e.value)


def test_failure_timeout(mock, monkeypatch):
    monkeypatch.setattr(first_call, "client", first_call.client.with_options(timeout=0.2, max_retries=1))
    mock.next = ["slow", "slow"]
    with pytest.raises(anthropic.APITimeoutError) as e:
        ask(QUESTION)
    assert len(mock.seen) == 2
    assert "try again" in explain(e.value)


def test_failure_spend_limit_is_not_a_busy_minute(mock):
    mock.next = ["spend_limit"] * 3
    with pytest.raises(anthropic.RateLimitError) as e:
        ask(QUESTION)
    assert "our side" in explain(e.value)


def test_failure_reply_is_not_json(mock):
    mock.next = ["html"]
    with pytest.raises(anthropic.APIConnectionError):
        ask(QUESTION)


def test_failure_text_for_the_customer_hides_details(mock):
    mock.next = ["refusal"]
    with pytest.raises(Refused) as refused:
        ask(QUESTION)
    with pytest.raises(Truncated) as cut:
        ask(QUESTION, max_tokens=50)
    assert "cannot help" in explain(refused.value) and "cut off" in explain(cut.value)
    assert "req_" not in explain(refused.value) + explain(cut.value) + explain(KeyError("req_1"))


def test_failure_settings_of_the_client():
    assert first_call.client.timeout == 120 and first_call.client.max_retries == 2


def test_old_parameters_are_refused(mock):
    messages = [{"role": "user", "content": QUESTION}, {"role": "assistant", "content": "The answer is"}]
    with pytest.raises(anthropic.BadRequestError, match="prefill"):
        call_claude(messages)
```

**tests/test_chat.py**

```python
import anthropic
import pytest

from chat import Chat
from first_call import ClaudeStopped, ask


def test_api_forgets(mock):
    ask("Order ord_0001 was charged twice.")
    assert "no order number" in ask("Which order did I ask about?")


def test_chat_remembers(mock):
    chat = Chat()
    chat.send("Order ord_0001 was charged twice.")
    assert "ord_0001" in chat.send("Which order did I ask about?")
    assert [m["role"] for m in mock.seen[1]["messages"]] == ["user", "assistant", "user"]


def test_chat_sends_the_answer_back_unchanged(mock):
    chat = Chat()
    chat.send("Order ord_0001 was charged twice.")
    chat.send("Which order did I ask about?")
    assert [b["type"] for b in mock.seen[1]["messages"][1]["content"]] == ["thinking", "text"]


@pytest.mark.parametrize("event", ["refusal", "400"])
def test_chat_failed_turn_leaves_no_trace(mock, event):
    chat = Chat()
    chat.send("Order ord_0001 was charged twice.")
    before = list(chat.messages)
    mock.next = [event]
    with pytest.raises((ClaudeStopped, anthropic.BadRequestError)):
        chat.send("Which order did I ask about?")
    assert chat.messages == before
    assert "ord_0001" in chat.send("Which order did I ask about?")


def test_chat_two_conversations_stay_apart(mock):
    first, second = Chat(), Chat()
    first.send("Order ord_0001 was charged twice.")
    assert "no order number" in second.send("Which order did I ask about?")


def test_chat_edited_history_is_refused(mock):
    chat = Chat()
    chat.send("Order ord_0001 was charged twice.")
    chat.system = "You are a pirate."
    with pytest.raises(anthropic.BadRequestError, match="different conversation"):
        chat.send("Which order did I ask about?")
```

**tests/test_challenge.py**

```python
import pytest

from first_call import Refused, Truncated

budget = pytest.importorskip("budget", reason="challenge: starter/budget.py does not exist yet")
QUESTION = "Customer was charged twice."  # 20 input tokens, 142 output tokens on the mock


def limits(mock):
    return [body["max_tokens"] for body in mock.seen]


def test_enough_room_needs_one_call(mock):
    assert budget.ask_within(QUESTION, 1.00).startswith("First check")
    assert limits(mock) == [1024]


def test_cut_off_answer_runs_again_with_double_the_room(mock):
    assert budget.ask_within(QUESTION, 1.00, max_tokens=50).startswith("First check")
    assert limits(mock) == [50, 100, 200]


def test_ceiling_ends_the_reruns(mock):
    with pytest.raises(Truncated):
        budget.ask_within(QUESTION, 1.00, max_tokens=50, ceiling=80)
    assert limits(mock) == [50, 80]


def test_nothing_is_sent_if_the_first_call_could_cost_too_much(mock):
    with pytest.raises(budget.OverBudget):
        budget.ask_within(QUESTION, 0.0005, max_tokens=50)  # worst case: $0.000540
    assert limits(mock) == []


def test_money_already_spent_counts(mock):
    with pytest.raises(budget.OverBudget):
        budget.ask_within(QUESTION, 0.0015, max_tokens=50)  # $0.000540, then up to $0.001040
    assert limits(mock) == [50]


@pytest.mark.parametrize("event, error", [("refusal", Refused), ("model_context_window_exceeded", Truncated)])
def test_more_room_does_not_help_here(mock, event, error):
    mock.next = [event]
    with pytest.raises(error):
        budget.ask_within(QUESTION, 1.00)
    assert len(mock.seen) == 1


def test_unknown_price_stops_the_call(mock, monkeypatch):
    monkeypatch.setattr(budget, "MODEL", "some-new-model")
    with pytest.raises(ValueError):
        budget.ask_within(QUESTION, 1.00)
    assert limits(mock) == []
```

</details>



<a id="part-7"></a>

## Part 7 — Common production mistakes



<a id="mistakes"></a>

### 15. Common mistakes

#### Reading the text before the stop reason

**Wrong**

```python
answer = "".join(b.text for b in msg.content if b.type == "text")
save(ticket, answer)
```

A response that was cut off has text too. This saves half an answer as if it were whole.

**Right**

```python
answer = text_of(finished(msg))  # raises unless the answer is complete
save(ticket, answer)
```

#### Using `max_tokens` to get short answers

**Wrong**

```python
client.messages.create(model=MODEL, max_tokens=80, messages=messages)
```

Claude does not plan its answer around the limit. Thinking may use all of it.

**Right**

```python
client.messages.create(model=MODEL, max_tokens=4096, messages=messages,
                       system="Answer in two sentences.")
```

#### Logging after the check

**Wrong**

```python
if msg.stop_reason != "end_turn":
    raise RuntimeError(msg.stop_reason)
log.info("tokens=%d", msg.usage.output_tokens)
```

The failures are the calls you need to find, and they are the ones missing from the log.

**Right**

```python
record(msg, seconds)
return finished(msg)
```

#### Rebuilding the system prompt on every turn

**Wrong**

```python
system = f"You are a support analyst. The time is {datetime.now()}."
```

In a chat, this changes what came before every thinking block. The second request can fail with `400`. It also makes prompt caching useless.

**Right**

```python
question = f"Time: {datetime.now():%H:%M}\n\n{text}"  # goes into the new message
```

#### Catching everything and trying again

**Wrong**

```python
while True:
    try:
        return ask(question)
    except Exception:
        time.sleep(1)
```

A wrong model ID loops forever. A cut-off answer is paid for again each second. The SDK already repeats what is worth repeating.

**Right**

```python
try:
    return ask(question)
except (ClaudeStopped, anthropic.APIError) as e:
    return explain(e)
```

#### Expecting an API error for missing credentials

Without any credentials, the SDK sends nothing and raises a `TypeError`: "Could not resolve authentication method." `except anthropic.APIError` does not catch it. Make one free request when your service starts, such as `client.models.list()`. Then a missing key stops the deployment and not the first customer.



<a id="part-8"></a>

## Part 8 — Interview preparation and knowledge checks



<a id="interview"></a>

### 16. Interview preparation

Say each answer aloud in about 60 seconds before you open it.

#### 1. The Claude API is stateless. What does that mean for your code?

Level: basic

<details>
<summary>Show the answer</summary>

**60-second answer:** The API keeps nothing between requests. If the second question refers to the first, I have to send the first question and its answer again. So my application owns the conversation. I store the messages for each conversation, send all of them plus the new question, and append the answer only when it is finished. I store the content blocks exactly as they came, including thinking blocks. I also tie each conversation to the logged-in user, because the history is customer data.

**Likely follow-up:** Where would you keep the history?

In a database, keyed by conversation and user, with the user taken from the verified session. Memory in one process is lost at a restart and is not shared between servers.

**A weak answer:** "I open a session and Claude remembers the user."

There is no session in the Messages API by default. Code written on that belief forgets everything after the first answer.

</details>

#### 2. Why is a response that stopped at max_tokens dangerous?

Level: basic

<details>
<summary>Show the answer</summary>

**60-second answer:** It arrives with status 200 and can contain text that reads well, but the end is missing. The missing part may be the exception that changes the meaning, such as 'do not do this if the parcel was returned'. If the output is JSON, it may not parse, or a repair tool may hide the gap. So I check stop_reason before I read the text, raise an error unless it is end_turn, and log the tokens. Then I raise the limit or lower the effort and ask again. I never show or parse the partial result.

**Likely follow-up:** Why might such a response contain no text at all?

Thinking counts toward the same limit. If it uses everything, the answer never starts.

**A weak answer:** "It is not a problem, the user can ask Claude to continue."

The user does not know that anything is missing, and a program that reads the output cannot ask.

</details>

#### 3. What is in a Messages API response, and how do you read the answer?

Level: basic

<details>
<summary>Show the answer</summary>

**60-second answer:** The content field is a list of blocks. A block can be text, thinking or a tool call, and I select by type and join the text blocks. I do not take the first one, because it may be a thinking block. Besides content, I read stop_reason to see whether the answer is finished, and usage for input and output tokens. The SDK also gives me the request ID from the response header. I log the ID, stop reason and tokens for every call, without the text.

**Likely follow-up:** The thinking block is empty. Is that an error?

No. By default, current models return the block without readable text. The tokens are still billed as output. I keep the block and send it back unchanged in a conversation.

**A weak answer:** "I take response.content[0].text."

It works in simple tests and fails with an AttributeError as soon as a question makes Claude think.

</details>

#### 4. What happens to cost as a chat gets longer, and what can you do?

Level: intermediate

<details>
<summary>Show the answer</summary>

**60-second answer:** Each turn resends the whole history, so the input of a single request grows steadily and the total grows with the square of the number of turns. Twice as many turns cost about four times the input. The first remedy is prompt caching, because the repeated start is identical and cache reads are much cheaper. The second is to keep large things, such as tool results, small before they enter the history. For very long chats I use the API's own compaction, or start a new conversation from a summary. I would not cut old messages myself.

**Likely follow-up:** Why not simply drop the oldest messages?

On current models, thinking blocks are tied to everything before them. Editing the history can give a 400. It also breaks the cache, and Claude may lose a fact that still matters.

**A weak answer:** "The context window is a million tokens, so it does not matter."

It fits, but you pay for every token on every turn, and irrelevant text can make answers worse.

</details>

#### 5. How do you choose max_tokens and effort?

Level: intermediate

<details>
<summary>Show the answer</summary>

**60-second answer:** They do different jobs. Effort influences how much Claude thinks and works, and I start with the default, medium, and test low on real tickets for simple tasks. max_tokens is a hard stop that Claude does not plan around. I set it well above the longest normal response, including thinking, because I pay only for tokens that are written. It protects me from a runaway answer. For short answers I write the length into the instructions. Then I watch how often calls stop at max_tokens, and that rate should be close to zero.

**Likely follow-up:** What did temperature do, and why do you not mention it?

It controlled how strongly the model favoured the likeliest token. A low value made answers more alike, without a guarantee. Recent Claude models reject values other than the default, so I use instructions, a schema and effort.

**A weak answer:** "I set max_tokens low to save money."

Cut-off answers are paid for and then thrown away, so this usually costs more.

</details>

#### 6. Which failures of a Claude call do you retry?

Level: intermediate

<details>
<summary>Show the answer</summary>

**60-second answer:** I leave most of it to the SDK. It repeats connection errors, timeouts, 408, 409, 429 and 5xx, twice by default, and obeys retry-after. It does not repeat 400, 401, 403 or 404, because the same request will fail again. I do not add a second loop, since the attempts multiply. A finished 200 with a bad stop reason is a different matter. After max_tokens I may ask once more with a higher limit and a budget. After a refusal I do not repeat the same request. I set the timeout myself, because ten minutes times three is too long for a user.

**Likely follow-up:** Is it safe to repeat this POST?

Yes, because generating text changes nothing in my systems. It can cost money twice. If the answer leads to an action such as a refund, that action needs its own idempotency key.

**A weak answer:** "I wrap everything in a retry with exponential backoff."

It repeats requests that can never work and hides bugs behind a delay.

</details>

#### 7. Users report that the assistant sometimes shows an empty answer. How do you investigate?

Level: scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** I take the request IDs of a few cases and look at their log lines: stop reason, output tokens and thinking tokens. My first guess is stop_reason max_tokens with thinking equal to the limit. That means a hard question used all of it. My second is a refusal, which is a normal 200. My third is end_turn without text. If the logs lack these fields, I add them first. Then I fix the cause, for example a higher limit, and make the code raise an error for all three, so that an empty answer can never reach the screen again. A test with a small limit keeps it that way.

**Likely follow-up:** Why did testing not find it?

The test questions were easy, and easy questions need little thinking. I would add hard tickets and a mock that returns each stop reason on purpose.

**A weak answer:** "The model is unreliable, so I would retry until there is text."

With the same limit, the same question fails again, and each try is paid for.

</details>

#### 8. The monthly Claude bill doubled, but the number of tickets did not. What do you check?

Level: scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** I group the call log by feature and compare the months: calls per ticket, input tokens, output tokens, thinking tokens and model. Each cause leaves its own trace. More calls per ticket points to retries, often a timeout that is too short. Growing input points to longer chats or a larger prompt. More thinking points to a changed effort or model. I also look at the share of calls that did not end with end_turn, because they are paid for and useless. I check the log against the usage page in the Console, since my cost line is only an estimate. Then I fix the largest item and set an alert on cost per ticket.

**Likely follow-up:** What if you find that nothing was logged?

Then the Console's usage page gives totals by model and day, which may show when it started. I would add one shared function for all calls with one log line each, before I optimise anything.

**A weak answer:** "I would switch to a cheaper model."

That changes the quality for everyone without finding the cause, and the waste continues at a lower price.

</details>

#### 9. Why is a per-request token limit not a complete cost guardrail?

Production scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** It limits a call, not aggregate spend across retries, tenants, input size, tools or concurrent requests. Enforce a budget atomically before dispatch, isolate tenant limits and reconcile actual usage including failures.

</details>

#### 10. A semaphore of 10 works well on one instance. After scaling to 20 replicas, why may the provider still return 429?

Production scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** The fleet can now run 200 in-flight calls, and a semaphore neither enforces RPM/TPM nor tenant fairness. Coordinate quotas across replicas, limit queue age and retries, and honor provider hints without violating the user deadline.

</details>



<a id="quiz"></a>

### 17. Quiz

Twelve questions. Choose an answer to see the explanation.

**1. A response has status `200`, some text, and `stop_reason: "max_tokens"`. What do you do with the text?**

- A. Show it, because the status is 200
- B. Add three dots and show it
- C. Discard it
- D. Show it if it ends with a full stop

<details>
<summary>Show the answer</summary>

**C.** The answer is cut off. Even a full stop at the end does not prove that the next sentence was unimportant.

</details>

**2. How do you get the answer text from `msg.content`?**

- A. `msg.content[0].text`
- B. Join the blocks whose type is `text`
- C. `msg.content[-1]`
- D. `str(msg.content)`

<details>
<summary>Show the answer</summary>

**B.** The list may start with a thinking block. Selecting by type works in every case.

</details>

**3. `max_tokens` is 50, and Claude uses 50 tokens for thinking. What do you get?**

- A. An answer of 50 tokens
- B. A `400`
- C. No text, and a bill for 50 output tokens
- D. No text and no bill

<details>
<summary>Show the answer</summary>

**C.** Thinking and answer share the limit, and thinking is billed as output.

</details>

**4. A call on Claude Sonnet 5.6 uses 1,000 input and 200 output tokens. The prices are $2 and $10 per million. What does it cost?**

- A. $0.004
- B. $0.0024
- C. $0.012
- D. $0.04

<details>
<summary>Show the answer</summary>

**A.** (1,000 x 2 + 200 x 10) / 1,000,000 = $0.004. Input and output contribute the same amount here.

</details>

**5. In the second turn of a chat you send only the new question. What happens?**

- A. The API finds the earlier turn by your key
- B. Claude answers without knowing the first turn
- C. You get a `400`
- D. You get a `409`

<details>
<summary>Show the answer</summary>

**B.** The request is valid, so there is no error. Claude knows only what is in the request.

</details>

**6. Why does this module append `msg.content` and not only its text to the history?**

- A. It is shorter
- B. The API accepts only lists
- C. It saves input tokens
- D. It keeps the thinking blocks as they came

<details>
<summary>Show the answer</summary>

**D.** Claude can build on its earlier reasoning only if you send the blocks back unchanged.

</details>

**7. You delete the oldest two messages from a long chat on Claude Sonnet 5.6. What is the likely result?**

- A. A `400`, because later thinking blocks belong to the full history
- B. A cheaper call with the same quality
- C. A `404`
- D. The API restores them

<details>
<summary>Show the answer</summary>

**A.** A thinking block is tied to everything before it. Start a new conversation from a summary, or use the API's own trimming.

</details>

**8. The timeout is 120 seconds and `max_retries` is 2. How long can one call take?**

- A. 120 seconds
- B. 240 seconds
- C. A little over 360 seconds
- D. 10 minutes

<details>
<summary>Show the answer</summary>

**C.** Two retries mean three attempts of up to 120 seconds, plus the pauses between them. A long `retry-after` can add more.

</details>

**9. Which error does the SDK repeat by itself?**

- A. `400` invalid request
- B. `401` bad credentials
- C. `404` unknown model
- D. `529` overloaded

<details>
<summary>Show the answer</summary>

**D.** Overload passes. The other three fail in the same way until somebody changes the request or the credentials.

</details>

**10. Why write the log line before you check `stop_reason`?**

- A. Logging is faster than checking
- B. Otherwise the calls that failed the check are missing from the log
- C. The SDK requires it
- D. The request ID expires

<details>
<summary>Show the answer</summary>

**B.** Cut-off and refused answers are the ones you need to find later, and they can cost money too.

</details>

**11. A call times out after dispatch and no usage totals arrive. What should happen to the reservation?**

- A. Release all immediately
- B. Charge zero and retry freely
- C. Hold as unknown until reconciled
- D. Treat the request as completed

<details>
<summary>Show the answer</summary>

**C.** A lost response is not evidence that the provider did no billable work.

</details>

**12. What should happen to a ticket whose deadline expired while waiting for a model permit?**

- A. Send the model request anyway
- B. Increase queue capacity
- C. Discard before dispatch and return a deadline outcome
- D. Retry endlessly

<details>
<summary>Show the answer</summary>

**C.** Check the deadline at admission and before dispatch; expired work must not consume provider budget.

</details>



<a id="part-9"></a>

## Part 9 — Revision and ResolveDesk project milestone



<a id="summary"></a>

### 18. One-page summary

#### Key rules

1. A response is a list of blocks. Select them by `type`.
2. `200` means the request worked. `stop_reason` says whether the answer is finished.
3. Accept `end_turn` with text. Everything else is an error, including values you do not know.
4. Thinking is billed as output and uses the same `max_tokens` as the answer.
5. `max_tokens` limits the damage. Instructions set the length.
6. Log request ID, stop reason, tokens and cost before you check. Never log the text.
7. The API forgets. Send the whole conversation, and only ever add to it.
8. Input adds up with the square of the number of turns.
9. Longest wait = timeout x attempts + pauses.
10. The SDK repeats passing failures. Fix the others.

#### Decision table

| Situation                              | Do this                                                              |
| -------------------------------------- | -------------------------------------------------------------------- |
| `max_tokens`, with or without text   | Discard it. Raise the limit, or lower the effort if the task is easy |
| `refusal`                            | Clear message and a person, or a fallback model. No loop             |
| Empty text with `end_turn`           | Error. Look at the messages you sent                                 |
| `429` or 5xx after three attempts    | "Try again in a minute". Alert if it lasts                           |
| `429` with a reached spend limit     | Alert at once. Waiting does not help                                 |
| `400`                                | Read the message. It is a bug in the request                         |
| Answers are good but expensive         | Try a lower effort on real tickets                                   |
| Chat becomes long                      | New conversation from a summary, or the API's own trimming           |
| Users wait too long for the first word | Streaming (module F5)                                                |

#### Commands

| Task                  | Command                                               |
| --------------------- | ----------------------------------------------------- |
| Start the mock        | `python -m uvicorn mock_claude:app --port 9002`     |
| Plan failures         | `python mock_claude.py next 529 refusal`            |
| Ask one question      | `python first_call.py "Your question" --effort low` |
| Run the sample chat   | `python chat.py`                                    |
| See the SDK's own log | set `ANTHROPIC_LOG=info`                            |
| Run the tests         | `python -m pytest -q tests`                         |



<a id="project"></a>

### 19. Project step

Give ResolveDesk one place for all Claude calls.

1. Copy `first_call.py`, `chat.py` and `mock_claude.py` from `starter/` into your `resolvedesk` folder. The first one replaces the file from the course archive.
2. `anthropic`, `fastapi`, `uvicorn` and `pytest` are already in `resolvedesk/requirements.txt`. Nothing to add.
3. Make `resolvedesk/tests_f3` with an **empty** file `__init__.py`. Copy `test_first_call.py` and `test_chat.py` into it. Add the `conftest.py` below. Keep `tests_f2`.
4. In the ResolveDesk README, add the names `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` and `CLAUDE_MODEL` and what they do. Never add a value for the key.

**resolvedesk/tests_f3/conftest.py**

```python
import os
import socket
import threading
import time

import pytest
import uvicorn

listener = socket.create_server(("127.0.0.1", 0))
# Set before first_call is imported, so that no test can reach the real API.
os.environ["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{listener.getsockname()[1]}"
os.environ["ANTHROPIC_API_KEY"] = "not-a-real-key"
os.environ.pop("CLAUDE_MODEL", None)


@pytest.fixture(scope="session")
def server():
    from mock_claude import app
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, args=([listener],), daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield app.state
    server.should_exit = True
    thread.join()


@pytest.fixture
def mock(server):
    """mock.next plans events. mock.seen holds the requests that arrived."""
    server.next, server.seen, server.slow_seconds = [], [], 1
    return server
```

The empty `__init__.py` keeps this `conftest.py` apart from the one in `tests_f2`. Without it, Python may load the wrong one.

Run `python -m pytest -q` inside `resolvedesk`. The expected last line is `107 passed, 1 skipped`.

The other files from the archive, such as `triage.py` and `agent.py`, still call Claude directly. You will move them over when their modules come.

#### Done when

- [ ] Every call writes one log line with request ID, stop reason, tokens and cost, including failed and cut-off ones
- [ ] A limit of 50 or 110 tokens gives an error and never a blank or half an answer
- [ ] The log contains no customer text and no key
- [ ] A chat remembers the order number, and a failed turn leaves the history unchanged
- [ ] Two overloaded replies are invisible to the user, and three give a clear sentence
- [ ] I can work out the cost of a call from its log line
- [ ] I can explain why the total input grows with the square of the number of turns
- [ ] python -m pytest -q passes inside resolvedesk

**Next:** F4 turns free text into data that your code can trust.

#### Production-ready extension: done when

- [ ] I can explain and demonstrate budget admission and cost reservation before dispatch with the provided test.
- [ ] I can explain and demonstrate bounded concurrency, backpressure and queue deadlines with the provided test.

