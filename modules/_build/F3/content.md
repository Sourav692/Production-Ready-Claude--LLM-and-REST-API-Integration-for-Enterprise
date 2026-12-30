## Overview {#overview}

You will send your first request to Claude, and then make that one call safe enough for ResolveDesk. An answer from a model can be complete, cut in half, refused or empty, and all of these arrive with status `200`. Your code has to tell them apart before a customer sees anything.

| | |
|---|---|
| **You will be able to** | Read every part of a Claude response. Refuse to show an unfinished answer. Explain the cost of a call. Hold a conversation with an API that remembers nothing. Choose timeouts and retries. |
| **Before you start** | Modules F1 and F2. You need status codes, safe retries, request IDs and bearer tokens. |
| **Time** | About 5 hours: 2 for the lessons, 90 minutes for the lab, 30 minutes for the challenge, 1 hour for the interview questions and quiz. |
| **Cost** | Nothing. The lab runs against a mock on your laptop. One optional step calls the real API and costs a few cents at most. |
| **ResolveDesk milestone** | Part of Project v1: one function through which every Claude call goes, with a log line and a cost for each call. |

Words used throughout:

- **Token:** a piece of text, often a short word or part of one. Models read and write tokens, and you pay per token.
- **Prompt:** everything you send: instructions, earlier messages and the new question.
- **SDK:** Anthropic's Python package `anthropic`. It builds the HTTP request, adds your credentials and repeats failed attempts.
- **Mock:** a small server that imitates the real one. Ours copies the shape and rules of the [Messages API](https://platform.claude.com/docs/en/api/messages/create). Its answers are canned and its token counts are rough guesses.

## The problem {#problem}

This is an invented incident. You will reproduce the main parts in the lab.

A support tool asks Claude how to handle each ticket. To save money, somebody sets the output limit to 110 tokens. Most answers still fit. Then a harder ticket arrives, and the screen shows: "Refund the customer in full. Do not". The missing words were "do this if the parcel has already been returned to us". The agent clicks refund.

Other tickets show an empty box. A colleague asks "Which order was that again?" and the tool has no idea. On Friday the API is overloaded and one request hangs for half an hour.

The team opens the logs. The bad answers are not there, because the code raised its error one line before it wrote the log. Nobody can say how many there were or what they cost.

| What happened | Missing idea | Lesson |
|---|---|---|
| Code expects text and finds something else | A response is a list of blocks | 1 |
| Half an answer looks like a whole one | `200` does not mean finished | 2 |
| The limit made answers empty, and nobody knows the cost | Thinking uses the same limit, and it is billed | 3 |
| The tool forgets the order | The API keeps no memory | 4 |
| One request hangs for half an hour | Timeout, times attempts, plus waiting | 5 |

## Lesson 1. One request, one response {#lesson-1}

### The idea

A model does one thing: it reads tokens and writes tokens. The Messages API wraps that in an ordinary HTTP request, `POST /v1/messages`. Everything you learned in F1 and F2 applies. There is a bearer token in the header, a JSON body, a status code and a request ID.

**Think of a hotel concierge with a notice on the desk.** The notice holds the house rules and stays the same all day. Guests bring their questions. In the API, the notice is `system` and the guest's words are a message with the role `user`.

### Step by step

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

| Field | Meaning |
|---|---|
| `model` | The exact model ID. This course uses `claude-sonnet-5-6`. |
| `max_tokens` | A hard limit for this response. Lesson 3 explains what counts. |
| `system` | Your instructions: the role, the tone, the length. |
| `messages` | The conversation, oldest first. Roles alternate between `user` and `assistant`. |
| `output_config` | Here: `effort`, which sets how much work Claude puts in. |

What comes back is a `Message` with a list called `content`. Each item is a **block** with a `type`. A `text` block holds words for the reader. A `thinking` block stands for reasoning that Claude did first. Later modules add `tool_use`.

On Claude Sonnet 5.6 and Opus 5.6, [thinking cannot be switched off](https://platform.claude.com/docs/en/build-with-claude/effort#recommended-effort-levels). Claude still decides per request how much it needs, and [a simple question may get no thinking block at all](https://platform.claude.com/docs/en/build-with-claude/thinking/adaptive). So the text is sometimes the first block and sometimes the second.

### Worked example

```python title="Input"
client.messages.create(
    model="claude-sonnet-5-6",
    max_tokens=4096,
    system="You are a support analyst. Answer in two sentences.",
    messages=[{"role": "user", "content": "Customer was charged twice. What should we check first?"}],
    output_config={"effort": "medium"},
)
```

```json title="Output (from the mock, shortened)"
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

```python title="Works with and without thinking"
"".join(block.text for block in msg.content if block.type == "text")
```

### In production

- **Credentials** come from the environment, never from the code. The SDK looks for [`ANTHROPIC_API_KEY`](https://platform.claude.com/docs/en/manage-claude/authentication). On your laptop, `load_dotenv()` puts it there from a file `.env` that git ignores. In production, a secret manager sets it. The SDK sends them as `Authorization: Bearer`, as in F2.
- **Customer text belongs in a `user` message**, never inside `system`. That keeps your rules apart from their words. It does not make the text safe. A ticket can say "ignore your instructions", so rights must be checked in your code. Module E2 goes deeper.
- **Old tutorials break.** On these models, `temperature`, `budget_tokens` and a pre-written start of the answer (prefill) lead to a `400`. The SDK's `messages.create` no longer even has a `temperature` parameter. Interviewers still ask what it did: a low temperature favoured the likeliest next token. It never guaranteed identical answers. Today you [shape the output with instructions and effort](https://platform.claude.com/docs/en/build-with-claude/working-with-messages).

### Check yourself

@@hide `msg.content[0].text` worked in every test you ran. Why is it still wrong?
The first block may be a `thinking` block, which has no `text`. Whether one appears depends on the question and the effort. Your easy test questions may never trigger it. Select blocks by type.
@@end

@@hide Your company's rule is "never promise a refund date". Does it go into `system` or into the user message?
Into `system`, because it is your instruction and stays the same for every ticket. It makes a promise unlikely. If a promised date would cause real harm, also check the answer in code or have a person approve it.
@@end

## Lesson 2. A 200 is not yet an answer {#lesson-2}

### The idea

An HTTP status tells you whether the request worked. It says nothing about whether Claude finished. That information is in `stop_reason`, a field in the body. Your code must read it before it reads the text.

**Think of a returned exam paper with a stamp on it.** "Finished", "time ran out" and "handed in blank" are all real papers. You read the stamp before you grade.

### Step by step

[The stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) and what this module does with them:

| `stop_reason` | What it means | What to do |
|---|---|---|
| `end_turn` | Claude finished | Use the answer, if there is any text |
| `max_tokens` | Your limit cut it off | Discard it. Raise the limit or lower the effort |
| `model_context_window_exceeded` | Input plus output filled the model's context window | Treat it as cut off. Send less |
| `refusal` | Claude declined | Tell the user clearly, or try another model |
| `tool_use` | Claude wants you to run a tool | Run it and return the result (module I1) |
| `pause_turn` | A tool on Anthropic's side needs another round | Send the content back to continue |
| `stop_sequence` | A stop word that you defined appeared | Expected only if you set one |
| `schema_enforcement_failed` | Rare: the output did not match your schema | Discard it (module F4) |

A beta feature adds one more, `server_timeout`. More may follow. That is why the safe rule names the good case and treats **everything else** as an error:

1. Log the response, whatever it is.
2. If `stop_reason` is not `end_turn`, raise an error with the reason and the request ID.
3. If it is `end_turn` but there is no text, raise an error too. The docs describe [empty responses](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons#end-turn) of this kind.
4. Only then return the text.

### Worked example

The same question with three limits, at `medium` effort on the mock. The full response needs 142 tokens: 90 for thinking and 52 for the answer.

| `max_tokens` | `stop_reason` | Text in the response |
|---|---|---|
| 4096 | `end_turn` | The whole answer |
| 110 | `max_tokens` | "First check whether the payment provider shows two captured payments or one paym" |
| 50 | `max_tokens` | None. Thinking used all 50 |

The second row is the dangerous one. It reads like an answer.

### Interactive: one limit for thinking and answer

Change the effort and the limit. Then switch the check off and look at what the customer sees.

@@diagram limit

### In production

- **Refusals** come from safety checks and are [a normal `200`](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons#refusal). `stop_details.category` names the area. Harmless requests are sometimes refused too. Never repeat the same request to the same model in a loop. [Some refusals are billed](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/pricing), depending on the category and on whether any output was written.
- **A fallback model** can answer instead. The API offers this [as a beta](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/server-side-fallback):

```python title="Optional: let another model answer after a refusal"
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

### Check yourself

@@hide A colleague checks `if not text: retry`. Which failure does this miss?
Half an answer. It has text, so the check passes. Only `stop_reason` shows that the text is incomplete.
@@end

@@hide Why raise an error for a `stop_reason` that your code has never heard of?
You do not know what it means for the text. If you use the answer, you guess in the risky direction. An error appears in your logs with the reason, and you can decide what to do about it.
@@end

## Lesson 3. Effort, tokens and money {#lesson-3}

### The idea

You pay for tokens in and tokens out, at different prices. Output costs five times as much as input on Claude Sonnet 5.6. Thinking counts as output. It costs the same as visible text, and it uses up the same `max_tokens`.

**Think of a taxi.** Effort is the route you ask for, `max_tokens` is the point at which the driver must stop, even on a bridge. The meter runs in both cases, and you pay although you have not arrived.

### Step by step

The price of a call:

```text title="Formula"
cost = (input tokens x input price + output tokens x output price) / 1,000,000
```

[Prices](https://platform.claude.com/docs/en/about-claude/pricing) per million tokens on 26 December 2026:

| Model | Input | Output |
|---|---|---|
| Claude Opus 5.6 | $4.00 | $20.00 |
| Claude Sonnet 5.6 (course default) | $2.00 | $10.00 |
| Claude Haiku 5.5, prompts up to 100,000 tokens | $0.10 | $0.50 |
| Claude Haiku 5.5, longer prompts | $0.50 | $2.50 |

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

| Effort | Output tokens | Of which thinking |
|---|---|---|
| `low` | 468 to 495 | 14 to 16 |
| `medium` | 540 to 569 | 77 to 97 |
| `high` | 450 to 578 | 19 to 116 |
| `xhigh` | 655 to 722 | 234 to 275 |
| `max` | 3,352 to 6,835 | 2,958 to 6,427 |

Look at `high`. It overlaps with `medium`. The levels move an average and promise nothing for a single call. Your own tickets will give other numbers.

### Worked example

Input from the mock's log line: `in=27 out=142 thinking=90`.

```text title="Output"
(27 x $2.00 + 142 x $10.00) / 1,000,000 = $0.001474
```

The input is under 4% of that. Thinking is 61%. The same question at `low` effort gives `out=67` and `$0.000724`, about half.

The worst case for one attempt with `max_tokens=4096` is 4,096 output tokens, which is `$0.041`, plus the input. That is what the limit is for. It caps the damage. It does not make answers short. If you want two sentences, write "Answer in two sentences" in `system`.

### In production

- **Set `max_tokens` well above the normal length.** You pay only for tokens that were written. The docs confirm that a higher value has [no downside for the rate limit](https://platform.claude.com/docs/en/api/rate-limits) either.
- **Lower the effort before you change the model**, and test on your own tickets. A cheap answer that a person has to redo is the expensive one.
- **Log an unknown price as unknown.** Zero would look like a free call in the monthly report.
- **The log line is an estimate.** It counts a refusal at full price, although some are free. The invoice in the Claude Console is the truth.

### Check yourself

@@hide You want shorter answers and set `max_tokens=100`. What happens?
The answers do not become shorter. They are cut off, and some are empty because thinking used the limit. Ask for the length in the instructions and keep the limit high.
@@end

@@hide A call returns `in=2000 out=300` on Sonnet 5.6. What did it cost, and which part dominates?
(2,000 x 2 + 300 x 10) / 1,000,000 = $0.007. Input is $0.004 and output $0.003. With long prompts, the input can dominate, which leads to the next lesson.
@@end

## Lesson 4. The API has no memory {#lesson-4}

### The idea

Each request stands alone. The API is **stateless**, a word you know from F1. A chat feels continuous only because your code sends the whole conversation again with every question.

**Think of a doctor who keeps no files.** You bring the complete folder to each visit. The folder grows, and reading it takes longer each time.

### Step by step

1. Keep a list of messages for each conversation.
2. For a new question, send the list plus the question.
3. If the answer is finished, append the question and then the answer. Append `msg.content` as it is, with its thinking blocks.
4. If the call failed, append nothing. The list still describes a conversation that really happened.

**Only add to the list.** On these models, a thinking block is [tied to everything that came before it](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking#what-a-thinking-block-is-tied-to): the system prompt, the tools and all earlier messages. If you change any of it later, [Claude Sonnet 5.6 answers `400`](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks#outcomes): "The block is bound to a different conversation." Deleting the oldest messages to save money, a common trick in older tutorials, now has that effect.

### Worked example

Three questions against the mock, with the history sent each time:

| Question | Input tokens | Answer |
|---|---|---|
| Order ord_0001 was charged twice. What should we check first? | 29 | First check whether... |
| Which order did I ask about? | 178 | You asked about order ord_0001. |
| Write one sentence that I can send to the customer. | 289 | We are checking the payment for order ord_0001... |

The third question is short, and it is billed for 289 input tokens. Send only the second question by itself and the answer is "I see no order number here."

Now the growth. Suppose the first request has 100 input tokens and each turn adds 300:

| Turns | Input of the last request | Input of all requests together | Cost of the input on Sonnet 5.6 |
|---|---|---|---|
| 10 | 2,800 | 14,500 | $0.029 |
| 20 | 5,800 | 59,000 | $0.118 |

Twice the turns, about four times the tokens. The total grows with the square of the number of turns.

### Interactive: what each request carries

Choose what your code sends, then step through four questions.

@@diagram history

### In production

- **Store each conversation under the logged-in user.** Take the user from the verified session and check that the conversation belongs to them. A conversation ID from the browser proves nothing. Otherwise you repeat the mistake from F2 with chat logs.
- **Save exactly what you sent and received**, including thinking blocks. `msg.to_dict()["content"]` gives plain data for a JSON column.
- **Long conversations** need a plan. Start a new conversation with a short summary, or use the API's own tools for [trimming and summarising](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/change-tools-or-instructions#trim-or-summarize-older-turns). Prompt caching makes the repeated part much cheaper. Module I5 covers all of this.
- **The context window** of the three course models is [1 million tokens](https://platform.claude.com/docs/en/about-claude/models/overview). Input, thinking and answer must fit into it together. A large window is no reason to send everything. You pay for each token, and irrelevant text can make the answer worse.
- **If you must delete personal data from a history, delete it.** Privacy comes before keeping the thinking. Then remove the thinking blocks that come after the change.

### Check yourself

@@hide The second answer in a chat was refused. Your code had already appended the question. What goes wrong next?
The list now ends with a question that has no answer, and the next question follows it. Claude sees both and may answer the refused one again. Append both parts only after a finished answer.
@@end

@@hide You deploy a new system prompt on Tuesday. What happens to chats that began on Monday?
Their thinking blocks belong to the old prompt, so the next request can fail with `400`. Store the system prompt with the conversation and keep using it. New conversations get the new one.
@@end

## Lesson 5. When the call fails {#lesson-5}

### The idea

Some failures pass by themselves and some never do. An overloaded server may work in a second. A misspelled model ID will be wrong all day. The SDK knows the difference and repeats only the first kind. You decide how long the user waits, and what they read at the end.

**Think of phoning a busy office.** An engaged tone means try again shortly. "This number does not exist" means stop dialling.

### Step by step

[By default](https://platform.claude.com/docs/en/api/errors#retries) the SDK repeats a failed request twice, which makes three attempts. It waits between them, as long as the `retry-after` header says, or from 0.5 up to 8 seconds.

| What you catch | Cause | Repeated by the SDK? | Tell the user |
|---|---|---|---|
| `BadRequestError` (400) | Your request is wrong | No | Our fault, a person will look |
| `AuthenticationError` (401), `PermissionDeniedError` (403) | Credentials or rights | No | Our fault |
| `NotFoundError` (404) | Wrong model ID | No | Our fault |
| `RateLimitError` (429) | Too many requests or tokens | Yes | Try again in a minute |
| `InternalServerError` (every 5xx, including 529 overloaded) | Problem on their side | Yes | Try again in a minute |
| `APITimeoutError`, `APIConnectionError` | No answer reached you | Yes | Try again in a minute |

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

### Worked example

Two overloaded replies, then a good one:

```text title="Input: plan two failures"
python mock_claude.py next 529 529
python first_call.py
```

```text title="Output"
claude request_id=req_mock_0010 model=claude-sonnet-5-6 stop=end_turn in=27 out=142 thinking=90 cost=$0.001474 seconds=1.3
First check whether the payment provider shows two captured payments...
```

Your code saw no error. Only `seconds=1.3` hints that something happened. With three failures in a row, the SDK gives up and raises `OverloadedError`.

### In production

- **The default timeout is [10 minutes](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python#timeouts) per attempt.** With three attempts, a user can wait half an hour. This is the hanging request from the incident.
- **Do not make it too short either.** Without streaming, nothing arrives until the whole answer is written. A timeout shorter than the longest answer you allow turns good answers into failures, three times in a row. We use 120 seconds for 4,096 tokens. The SDK's own check assumes about 128,000 tokens per hour, which gives 115 seconds.
- **Timeouts may cost money.** The docs that I checked do not say whether an answer is billed when you stopped waiting for it. Plan as if it is.
- **`retry-after` wins.** The SDK waits as long as the server asks, even if that is longer than your timeout. If you need a hard limit for the whole call, set it around the call.
- **Do not build your own retry loop on top.** Three attempts inside your three attempts make nine.
- **Log the request ID of failures too.** It is what Anthropic's support asks for.

### Check yourself

@@hide A user waits 6 minutes and then sees "busy". The timeout is 120 seconds. How is that possible?
Three attempts of 120 seconds each, plus the pauses. The timeout applies to one attempt. For a person at a screen, use fewer retries, a smaller limit or streaming (module F5).
@@end

@@hide Your key was revoked and every call returns 401. Should you raise `max_retries`?
No. The SDK does not repeat a 401, and it would not help. Fix the credential. An alert on 401 is useful, because it affects every user at once.
@@end

## Code walkthrough {#code}

This is the complete lab solution. Read it once for the reasons, then close it before you start the lab. `first_call.py` extends the file of the same name from the course archive, and `ask()` still works as before. `chat.py` and the mock are new.

### Settings

@@code solution/first_call.py#setup

- **One client** for the whole program. It keeps connections open and holds the timeout in one place.
- **No key and no address in the code.** The lab sets `ANTHROPIC_BASE_URL` to the mock. Without that variable, the same file calls the real API.
- **`load_dotenv()`** reads the file `.env`, in the folder of the program or in one above it. It never replaces a variable that is already set. So the fake key of the lab wins over the real one in the file.
- **The model comes from the environment** as well, which lets you compare models without a code change.

### Cost

@@code solution/first_call.py#cost

- **`None` for an unknown model.** Remove that check and a new model raises a `KeyError`, after you have already paid for the answer.
- **Haiku has two prices.** Forget the second one and long prompts look five times cheaper than they are.
- **Cached tokens** are reported in fields of their own. This code refuses to guess at their price. Module I5 adds it.
- **`float` is fine for a log line.** For invoices, use whole cents or `Decimal`.

### Is it finished?

@@code solution/first_call.py#stops

- **Three classes**, because callers react in three ways. A cut-off answer can be repeated with more room, a refusal needs a person, and the rest is a bug or a surprise.
- **The error carries the message.** The challenge uses that to add up the money spent on cut-off answers.
- **`if reason != "end_turn"`** catches every value that exists now or is added later. Turn it around into a list of bad values, and a new one slips through.

### The call

@@code solution/first_call.py#call

- **`record` comes before `finished`.** The course's original file raised its error first. The cut-off answers cost money and left no trace.
- **The `isinstance` check** looks odd. If a company proxy answers `200` with a web page, the SDK hands you a plain string. Without the check, the next line fails with a confusing `AttributeError`.
- **The log holds numbers and IDs, never the text.** Tickets contain names, addresses and sometimes card numbers.
- **`raise`** without an argument passes the original error on. The caller still sees its type.

### Words for the customer

@@code solution/first_call.py#explain

- **The order matters.** `EnforcedSpendLimitReachedError` is a kind of `RateLimitError`. Below it, the first case would never be reached.
- **`InternalServerError`** covers every 5xx, and `APIConnectionError` includes timeouts.
- **The last case** covers everything we did not think of, without showing details to the outside.

### The conversation

@@code solution/chat.py#chat

- **`[*self.messages, question]`** builds a new list. If the call fails, `self.messages` is untouched.
- **`msg.content` goes back unchanged.** Send only the text and Claude loses its earlier reasoning.
- **Real services** keep this list in a database. This class lives in memory and ends with the program.

### The mock

`mock_claude.py` is supplied. You do not need to write it, and the [solutions](#solutions) show it in full. It checks the rules that matter here: credentials, model names, old parameters, prefill and edited histories. It also plays planned failures.

## Guided lab {#lab}

You will fill in the `TODO` lines in two files in `starter/`: `first_call.py` and `chat.py`.

### Step 1. Set up

Unzip `F3_code.zip` and open a terminal in the `F3_code` folder.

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
23 failed, 14 passed, 1 skipped
```

The skipped file belongs to the challenge. The tests start their own mock. They never reach the real API.

### Step 2. Make the first call

Start the mock in this terminal:

@@shell
cd starter
python -m uvicorn mock_claude:app --port 9002
@@windows
cd starter
python -m uvicorn mock_claude:app --port 9002
@@end

Open a second terminal in `F3_code`. This is your **client terminal**. Point the SDK at the mock and give it a fake key:

@@shell
source .venv/bin/activate
cd starter
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
python first_call.py
@@windows
.venv\Scripts\Activate.ps1
cd starter
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
$env:ANTHROPIC_API_KEY="not-a-real-key"
python first_call.py
@@end

```text title="Expected"
sending to http://127.0.0.1:9002
First check whether the payment provider shows two captured payments or one payment and one authorization that will expire. If both were captured, check whether a refund already exists before you create one.
```

**Check the first line every time.** If it says `https://api.anthropic.com`, the variable is missing in this terminal, and the call is real as soon as you have a key in `.env`.

Now lower the limit:

@@shell
python first_call.py --max-tokens 110
python first_call.py --max-tokens 50
@@windows
python first_call.py --max-tokens 110
python first_call.py --max-tokens 50
@@end

The first prints half a sentence and the second an empty line. Neither reports a problem. The mock's terminal shows `stop_reason=max_tokens` for both.

### Step 3. Stop unfinished answers

Complete `finished` in `first_call.py`. Repeat the two commands from step 2:

```text title="Expected, both times"
The answer was cut off, so we are not showing it.
```

You will see this sentence only after step 6. Until then it says `Something is wrong on our side. A person will look at it.` The tests look at the error itself. Run them from the `F3_code` folder:

@@shell
python -m pytest -q tests -k stop
@@windows
python -m pytest -q tests -k stop
@@end

```text title="Expected last line"
6 passed, 1 skipped, 31 deselected
```

### Step 4. Log every call

Complete `price`, `record` and the logging of failed requests in `call_claude`. Then compare two effort levels:

@@shell
python first_call.py --effort low
python first_call.py --effort high
@@windows
python first_call.py --effort low
python first_call.py --effort high
@@end

```text title="Expected log lines"
claude request_id=req_mock_0005 model=claude-sonnet-5-6 stop=end_turn in=27 out=67 thinking=15 cost=$0.000724 seconds=0.0
claude request_id=req_mock_0006 model=claude-sonnet-5-6 stop=end_turn in=27 out=162 thinking=110 cost=$0.001674 seconds=0.0
```

Your request IDs will differ. The mock answers at once. Compare times only with the real API, in step 7.

@@shell
python -m pytest -q tests -k log
@@windows
python -m pytest -q tests -k log
@@end

```text title="Expected last line"
10 passed, 1 skipped, 27 deselected
```

### Step 5. Remember the conversation

Run `python chat.py` first. The second answer is "I see no order number here. Please send it to me."

Complete `send` in `chat.py` and run it again:

```text title="Expected (log lines and the first answer left out)"
You:    Which order did I ask about?
Claude: You asked about order ord_0001.

You:    Write one sentence that I can send to the customer.
Claude: We are checking the payment for order ord_0001 and will write to you today.
```

Look at `in=` in the three log lines: 29, 178, 289.

@@shell
python -m pytest -q tests/test_chat.py
@@windows
python -m pytest -q tests/test_chat.py
@@end

```text title="Expected last line"
7 passed
```

### Step 6. Survive failures

Set the timeout and the retries on the client. Add the check for a reply that is not a `Message`. Complete `explain`. Then plan some failures:

@@shell
python mock_claude.py next 529 529
python first_call.py
python mock_claude.py next 529 529 529
python first_call.py
python mock_claude.py next refusal
python first_call.py
@@windows
python mock_claude.py next 529 529
python first_call.py
python mock_claude.py next 529 529 529
python first_call.py
python mock_claude.py next refusal
python first_call.py
@@end

```text title="Expected (shortened)"
claude request_id=req_mock_0012 ... stop=end_turn ... seconds=1.3
First check whether the payment provider shows two captured payments...

claude failed error=OverloadedError status=529 request_id=req_mock_0015 seconds=1.2
The assistant is busy. Please try again in a minute.

claude request_id=req_mock_0016 ... stop=refusal in=27 out=0 ...
The assistant cannot help with this request. A person will look at it.
```

Also try `slow`, `html`, `empty`, `400` and `429`. For the spend limit, plan `spend_limit spend_limit spend_limit`, because the SDK repeats this `429` twice as well. The message is then "Something is wrong on our side", since waiting a minute would not help.

@@shell
python -m pytest -q tests -k failure
python -m pytest -q tests
@@windows
python -m pytest -q tests -k failure
python -m pytest -q tests
@@end

```text title="Expected last lines"
11 passed, 1 skipped, 26 deselected
37 passed, 1 skipped
```

### Step 7. Optional: call the real API

This step sends requests to Anthropic and costs money. One attempt of `first_call.py` costs `$0.041` plus a few input tokens at the very most, and usually far less. Set a spend limit in the [Claude Console](https://platform.claude.com) first. In our run on 30 December 2026, low effort cost $0.0013, high effort $0.0016, and the three questions of `chat.py` $0.0038 together.

Create a key in the Console. Then make a text file with the name `.env` in the folder above `F3_code`, so that all later labs find it too. It has one line:

```text title=".env"
ANTHROPIC_API_KEY=<your key>
```

Never commit this file, and never paste the key into a program or a chat. If the folder is a git repository, put `.env` into its `.gitignore` first.

Remove the two lab variables and call:

@@shell
unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
python first_call.py --effort low
python first_call.py --effort high
python chat.py
@@windows
Remove-Item Env:ANTHROPIC_BASE_URL, Env:ANTHROPIC_API_KEY
python first_call.py --effort low
python first_call.py --effort high
python chat.py
@@end

Write down tokens, seconds and cost for both effort levels. Run each three times, because single runs vary. Then set the two lab variables again before you continue.

## Break it on purpose {#break}

For these, the mock must be running and the two lab variables must be set.

### Failure 1. Take the first block

In `text_of`, replace the line with `return msg.content[0].text` and run `python first_call.py`.

```text title="What you see (last line)"
AttributeError: 'ThinkingBlock' object has no attribute 'text'
```

**Diagnose it:** the message names the type of the block. Print `[block.type for block in msg.content]` and you see `['thinking', 'text']`. On the real API this error comes and goes, because easy questions may have no thinking block. A bug that appears only on hard tickets is easy to blame on the model.

**Fix:** select blocks by type.

### Failure 2. A timeout that is too short

Set `timeout=2` on the client. The mock's `slow` event waits 5 seconds before it answers.

@@shell
python mock_claude.py next slow slow slow
python first_call.py
@@windows
python mock_claude.py next slow slow slow
python first_call.py
@@end

```text title="Your terminal"
claude failed error=APITimeoutError status=None request_id=None seconds=7.4
The assistant is busy. Please try again in a minute.
```

```text title="The mock's terminal, a few seconds later"
answered: 142 output tokens, stop_reason=end_turn
answered: 142 output tokens, stop_reason=end_turn
answered: 142 output tokens, stop_reason=end_turn
```

**Diagnose it:** the service was not down. It wrote three complete answers and nobody read them. The clues are `request_id=None`, which means that no response arrived, and a duration close to three times the timeout. An overloaded API would show a status and an ID.

**Fix:** put `timeout=120` back. If that is too long for your users, lower `max_tokens` and the effort first, then the timeout.

### Failure 3. Save money by forgetting

In `Chat.send`, add this line after `self.messages += ...`:

```python title="Add"
        self.messages = self.messages[-2:]
```

```text title="What you see from python chat.py (shortened)"
Claude: You asked about order ord_0001.
claude failed error=BadRequestError status=400 request_id=req_mock_0010 seconds=0.0
Something is wrong on our side. A person will look at it.
```

**Diagnose it:** the second turn works and the third fails. At that point the first question is gone, and the second answer still carries a thinking block that was made with it. Add `print(e.message)` in `call_claude` to see the reason: "The block is bound to a different conversation." In production this shows up only in longer chats, which short tests do not cover.

**Fix:** remove the line. Lesson 4 lists better ways to shorten a conversation.

## Challenge lab {#challenge}

A cut-off answer can be repeated with more room. Without a limit, that loop can become expensive. Build a version with a budget.

Create `starter/budget.py` with:

- `OverBudget`, an exception.
- `ask_within(question, budget, max_tokens=1024, ceiling=16_000)`, which returns the text of a finished answer. `budget` is in dollars.
- Before each call, work out what it could cost at most. If that plus the money already spent is more than the budget, raise `OverBudget` and send nothing.
- If the answer stops at `max_tokens`, double the limit and try again, never above `ceiling`. Raise `Truncated` if the ceiling did not help.
- Do not repeat after a refusal or a full context window.
- If the price of the model is unknown, raise `ValueError` before any call.

@@shell
python -m pytest -q tests/test_challenge.py
@@windows
python -m pytest -q tests/test_challenge.py
@@end

You are done when it prints `8 passed`.

@@hide Hint 1: how to know the input tokens before the call
The API can count them: `client.messages.count_tokens(model=..., system=..., messages=...)` returns an object with `input_tokens`. Counting is [free](https://platform.claude.com/docs/en/build-with-claude/token-counting) and the result is an estimate.
@@end

@@hide Hint 2: the worst case
The output can never be longer than `max_tokens`. The worst case is therefore `price(MODEL, prompt, max_tokens)`. After a cut-off answer, `e.message.usage` tells you what it really used.
@@end

@@hide Hint 3: two reasons for one error
`Truncated` is raised for `max_tokens` and for `model_context_window_exceeded`. More room helps only with the first. Look at `e.reason`.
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
45 passed
```

@@hide Show the full `first_call.py`
@@code solution/first_call.py
@@end

@@hide Show the full `chat.py`
@@code solution/chat.py
@@end

@@hide Show the mock
@@code solution/mock_claude.py
@@end

@@hide Show the challenge solution
@@code solution/budget.py

- **The check runs before the call**, with the worst case. Checking afterwards tells you only that the money is gone.
- **Doubling** reaches a large limit in few steps. Each step pays for the answer from the start, so begin with a sensible limit.
- **What the budget does not see:** attempts that the SDK repeats inside one call, for example after a timeout. For a strict budget, use `client.with_options(max_retries=0)`.
@@end

@@hide Show the tests
@@code tests/test_first_call.py
@@code tests/test_chat.py
@@code tests/test_challenge.py
@@end

## Common mistakes {#mistakes}

### Reading the text before the stop reason

```python title="Wrong"
answer = "".join(b.text for b in msg.content if b.type == "text")
save(ticket, answer)
```

A response that was cut off has text too. This saves half an answer as if it were whole.

```python title="Right"
answer = text_of(finished(msg))  # raises unless the answer is complete
save(ticket, answer)
```

### Using `max_tokens` to get short answers

```python title="Wrong"
client.messages.create(model=MODEL, max_tokens=80, messages=messages)
```

Claude does not plan its answer around the limit. Thinking may use all of it.

```python title="Right"
client.messages.create(model=MODEL, max_tokens=4096, messages=messages,
                       system="Answer in two sentences.")
```

### Logging after the check

```python title="Wrong"
if msg.stop_reason != "end_turn":
    raise RuntimeError(msg.stop_reason)
log.info("tokens=%d", msg.usage.output_tokens)
```

The failures are the calls you need to find, and they are the ones missing from the log.

```python title="Right"
record(msg, seconds)
return finished(msg)
```

### Rebuilding the system prompt on every turn

```python title="Wrong"
system = f"You are a support analyst. The time is {datetime.now()}."
```

In a chat, this changes what came before every thinking block. The second request can fail with `400`. It also makes prompt caching useless.

```python title="Right"
question = f"Time: {datetime.now():%H:%M}\n\n{text}"  # goes into the new message
```

### Catching everything and trying again

```python title="Wrong"
while True:
    try:
        return ask(question)
    except Exception:
        time.sleep(1)
```

A wrong model ID loops forever. A cut-off answer is paid for again each second. The SDK already repeats what is worth repeating.

```python title="Right"
try:
    return ask(question)
except (ClaudeStopped, anthropic.APIError) as e:
    return explain(e)
```

### Expecting an API error for missing credentials

Without any credentials, the SDK sends nothing and raises a `TypeError`: "Could not resolve authentication method." `except anthropic.APIError` does not catch it. Make one free request when your service starts, such as `client.models.list()`. Then a missing key stops the deployment and not the first customer.

## Interview preparation {#interview}

Say each answer aloud in about 60 seconds before you open it.

@@interview

## Quiz {#quiz}

Ten questions. Choose an answer to see the explanation.

@@quiz

## One-page summary {#summary}

### Key rules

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

### Decision table

| Situation | Do this |
|---|---|
| `max_tokens`, with or without text | Discard it. Raise the limit, or lower the effort if the task is easy |
| `refusal` | Clear message and a person, or a fallback model. No loop |
| Empty text with `end_turn` | Error. Look at the messages you sent |
| `429` or 5xx after three attempts | "Try again in a minute". Alert if it lasts |
| `429` with a reached spend limit | Alert at once. Waiting does not help |
| `400` | Read the message. It is a bug in the request |
| Answers are good but expensive | Try a lower effort on real tickets |
| Chat becomes long | New conversation from a summary, or the API's own trimming |
| Users wait too long for the first word | Streaming (module F5) |

### Commands

| Task | Command |
|---|---|
| Start the mock | `python -m uvicorn mock_claude:app --port 9002` |
| Plan failures | `python mock_claude.py next 529 refusal` |
| Ask one question | `python first_call.py "Your question" --effort low` |
| Run the sample chat | `python chat.py` |
| See the SDK's own log | set `ANTHROPIC_LOG=info` |
| Run the tests | `python -m pytest -q tests` |

## Project step {#project}

Give ResolveDesk one place for all Claude calls.

1. Copy `first_call.py`, `chat.py` and `mock_claude.py` from `starter/` into your `resolvedesk` folder. The first one replaces the file from the course archive.
2. `anthropic`, `fastapi`, `uvicorn` and `pytest` are already in `resolvedesk/requirements.txt`. Nothing to add.
3. Make `resolvedesk/tests_f3` with an **empty** file `__init__.py`. Copy `test_first_call.py` and `test_chat.py` into it. Add the `conftest.py` below. Keep `tests_f2`.
4. In the ResolveDesk README, add the names `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` and `CLAUDE_MODEL` and what they do. Never add a value for the key.

```python title="resolvedesk/tests_f3/conftest.py"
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

### Done when

@@checklist
Every call writes one log line with request ID, stop reason, tokens and cost, including failed and cut-off ones
A limit of 50 or 110 tokens gives an error and never a blank or half an answer
The log contains no customer text and no key
A chat remembers the order number, and a failed turn leaves the history unchanged
Two overloaded replies are invisible to the user, and three give a clear sentence
I can work out the cost of a call from its log line
I can explain why the total input grows with the square of the number of turns
python -m pytest -q passes inside resolvedesk
@@end

**Next:** F4 turns free text into data that your code can trust.
