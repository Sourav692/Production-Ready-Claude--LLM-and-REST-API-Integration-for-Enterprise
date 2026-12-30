## Overview {#overview}

Claude remembers nothing between two requests. Your code sends the instructions, the tools and the whole conversation again each time, and you pay for them again. In this module, you make the repeated part cheap with the prompt cache, and you keep the growing part below a limit that you choose. You also learn to read three numbers in every answer that tell you whether it works.

| | |
|---|---|
| **You will be able to** | Predict which part of a request is read from the cache. Calculate what a call costs with and without it. Find out why the cache suddenly stops working. Run a conversation of 30 turns inside a token budget without losing the order ID. |
| **Before you start** | Modules F1 to F6 and I1 to I4. You need `first_call.py` and its log (F3), the tool loop (I1), and the rate limits (I3). |
| **Time** | About 5 hours: 1.5 hours for the lessons, 2 hours for the lab, 45 minutes for the challenge, 45 minutes for the interview questions and quiz. |
| **Cost** | Nothing. The lab runs against mocks. One optional step calls the real API. |
| **ResolveDesk milestone** | Support staff can ask questions about a refund policy of 13 sections for a small part of the normal input price. Tool loops use the cache, and long chats have a limit. |

Words used throughout:

- **Token:** the piece of text that Claude reads and that you pay for. An English word has a little more than one on average.
- **Context:** everything that Claude sees in one request: tools, system prompt and messages.
- **Context window:** the most tokens that fit into one request, answer included. For Claude Sonnet 5.6, it is 1 million.
- **Prefix:** the beginning of a request, from the first character up to some point.
- **Prompt cache:** a store on Anthropic's side that keeps the work already done for a prefix.
- **Mark:** our word for `cache_control` in a request. The documentation calls the place a cache breakpoint.
- **Write and read:** a write puts a prefix into the cache. A read finds it there.
- **TTL (time to live):** how long an entry stays without being used.
- **Compaction:** a short summary takes the place of an old conversation.

## The problem {#problem}

This is an invented incident. You will reproduce its parts in the lab.

A support team gets an assistant for its refund policy. The policy has about 3,000 tokens and goes into the system prompt. A question has 20. The first bill is a surprise: more than 99 percent of the input is the same policy, paid again for each question.

A developer reads about prompt caching and switches it on. The next bill is **25 percent higher**. The system prompt begins with "Current time: 14:03:27", because somebody wanted Claude to know the date. Every request is now written to the cache, and none is ever read. There is no error and no warning.

They remove the time, and the cost drops. A week later it is high again for one hour each morning. A script sends 200 questions at the same moment at nine o'clock, and all 200 write the same entry.

Then a colleague complains about a chat with 60 turns. To save tokens, the code kept only the latest messages. Some requests failed with a `400`. After a quick repair with a summary, there were no more errors, but Claude asked for an order ID that the colleague had typed in at the beginning.

| What happened | Missing idea | Lesson |
|---|---|---|
| The same policy was paid for thousands of times | Every request carries everything | 1 |
| Caching made the bill higher | Writes cost more, only reads save | 2 |
| A clock and 200 parallel requests prevented every read | The prefix must be the same, and must be there already | 3 |
| Cutting old messages gave a `400` | A conversation only grows at its end | 4 |
| The summary lost the order ID | Facts that must survive are copied by code | 5 |

## Lesson 1. Every request carries everything {#lesson-1}

### The idea

The Messages API keeps no state for you. The second question of a chat contains the first question, the first answer and the second question. The tenth contains all nine before it.

If each turn adds 200 tokens, turn 10 sends 2,000 tokens and turn 100 sends 20,000. All turns together send about 200 × 100² / 2 = 1 million tokens. Twice as many turns cost four times as much. In front of all this, every request has the system prompt and the tools.

A tool loop works in the same way. Each turn of the agent from I1 is a full request, with all definitions and all earlier results.

**Think of a doctor who forgets everything between two visits.** You bring the complete file each time, and the doctor reads it from page one before looking at today's problem. The file grows with each visit. You cannot change the doctor's memory. You can only change how fast the old pages are read, and how thick the file is.

These are the two tools of this module. The cache makes old pages cheap to read. A budget keeps the file thin.

### Step by step

An answer tells you in `usage` how large the prompt was. With caching, the number is split into three:

| Field | Meaning |
|---|---|
| `cache_read_input_tokens` | Found in the cache |
| `cache_creation_input_tokens` | Written to the cache by this request |
| `input_tokens` | The rest, [everything after the last mark](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#tracking-cache-performance) |

The size of the prompt is the sum of all three. This is easy to get wrong: with a good cache, `input_tokens` is a very small number, and a dashboard that shows only this field tells you that the prompts have become tiny.

Before you send something, you can ask for its size. [Token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting) costs nothing and has rate limits of its own. The result is an estimate. It counts tools, system prompt, messages and files, and it does not know about the cache.

```mermaid
flowchart TD
  A["One part of the prompt"] --> B{"Was it found in the cache?"}
  B -->|no| C{"Was it written to the cache?"}
  B -->|yes| X["cache_read_input_tokens"]
  X --> E
  C -->|no, it is after the last mark| D["input_tokens"]
  C -->|yes| Y["cache_creation_input_tokens"]
  Y --> E
  D --> E["Size of the prompt: the sum of all three"]
```

### Worked example

A chat about the refund policy with 30 short questions, measured on our mock:

| Turn | Tokens sent |
|---|---|
| 1 | 2,878 |
| 10 | 3,954 |
| 20 | 5,119 |
| 30 | 6,285 |
| **All 30 together** | **137,853** |

The last request has 6,285 tokens, and we have paid for 137,853. Without a cache, this chat costs $0.3086. With one, the same requests cost $0.0618. Nobody has shortened anything for that.

### In production

- **The window is rarely the problem.** 1 million tokens is a lot. The bill and the quality come first. Anthropic writes that [accuracy goes down as the context grows](https://platform.claude.com/docs/en/build-with-claude/context-windows), and calls this context rot.
- **Send less in the first place.** The tool from I1 returns five fields of an order and not fifty. This helps more than any later cleaning, because every tool result is sent again in every following turn.
- **Cached tokens are cheaper, not smaller.** They still take up space in the window, and Claude still reads them.
- **Log all three numbers.** Our log line shows `in=` for the whole prompt, `cached=` for the part that was read, and `written=`.

### Check yourself

@@hide An answer says `input_tokens: 21`, `cache_read_input_tokens: 2857`, `cache_creation_input_tokens: 0`. How large was the prompt?
2,878 tokens. `input_tokens` is only the part after the last mark.
@@end

@@hide A tool returns 4,000 tokens in the second turn of a loop with ten turns. How often do you send them?
Eight times: in turns 3 to 10. The result is part of the history from then on. A tool that returns 400 tokens saves more than 28,000 input tokens here.
@@end

## Lesson 2. The cache keeps the beginning {#lesson-2}

### The idea

Before Claude writes the first word, it has to work through the whole prompt. If the next prompt starts with exactly the same text, this work gives exactly the same result. The [prompt cache](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) keeps that result, and the next request continues from there.

Two things follow from this. It only works for the **beginning** of a request, since each part of the work depends on everything before it. And it is **not a cache of answers**. Claude still reads your question and writes a new answer, and the output costs what it always costs. The cache [has no effect on the answer](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#cache-storage-and-sharing).

**Think of a cook who prepares dough in the morning.** Each guest gets a different pizza, but nobody makes the dough again. You prepare it a little more carefully than for one pizza, and this only pays if a second guest comes. And the dough does not keep for ever.

### Step by step

1. You put a mark at the end of the part that stays the same: `"cache_control": {"type": "ephemeral"}`.
2. The API looks for an entry that is equal to your request up to the mark. The first time, there is none. It does the work and **writes** the entry.
3. The next request with the same beginning **reads** it. The 5 minutes are counted from the start of a request, and every read starts them again for free.
4. After 5 minutes without a use, the entry is gone.

```mermaid
sequenceDiagram
  participant A as Your code
  participant C as Claude API
  participant K as Cache
  A->>C: request 1, with a mark
  C->>K: is this beginning there?
  K-->>C: no
  C->>K: write it, for 1.25 times the input price
  C-->>A: answer 1
  A->>C: request 2, same beginning
  C->>K: is this beginning there?
  K-->>C: yes, read it for 0.05 times the price
  C-->>A: answer 2
  Note over K: 5 minutes without a use, and it is gone
```

The [prices](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#pricing) are factors of the normal input price, checked on 28 December 2026:

| | Factor | Sonnet 5.6, per million tokens |
|---|---|---|
| Normal input | 1 | $2.00 |
| Write, 5 minutes | 1.25 | $2.50 |
| Write, 1 hour | 2 | $4.00 |
| Read | 0.05 (Haiku 5.5: 0.10) | $0.10 |

A read is 20 times cheaper than normal input. A write is a quarter more expensive. **A cache that is only written costs more than no cache.**

### Worked example

A prefix of 3,000 tokens and a question of 500, never more than 5 minutes apart. Input cost only:

| Calls | Without a cache | With a cache | Difference |
|---|---|---|---|
| 1 | $0.0070 | $0.0085 | 21% more |
| 20 | $0.1400 | $0.0332 | 76% less |
| 200 | $1.4000 | $0.2672 | 81% less |

For 20 calls: one write (3,000 × 1.25), 19 reads (3,000 × 0.05 each) and 20 questions (500 each) are 16,600 tokens at the full price. At $2 per million, that is $0.0332.

When does it pay? With 5 minutes, from the second call on: 1.25 + 0.05 is less than 2. With 1 hour, from the third: 2 + 0.05 is still more than 2, and 2 + 0.05 + 0.05 is less than 3.

If your calls come irregularly, count how many of them find the entry. The 5-minute cache pays when it is more than about one call in five, and the 1-hour cache when it is more than about half.

### Three ways to set the mark

| You set | The mark is at | Good for |
|---|---|---|
| `cache_control` on the last block of the system prompt | The end of the system prompt. The tools stand before it and are included | Many questions, same instructions |
| `cache_control` at the top level of the request ([automatic caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#automatic-caching)) | The last block of the request, whatever that is | One conversation that grows |
| Both | Both places | A conversation, and many users with the same instructions |

You can have up to four marks. In our code, the option is called `cache`. `"system"` is the first row, and `"conversation"` is the last.

### In production

- **Short prompts are not cached.** For Sonnet 5.6, Opus 5.6 and Haiku 5.5, the prefix needs [at least 512 tokens](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#cache-limitations). Below that, you get no error. Both cache fields are 0. The triage prompt from F4 is too short, and a mark there does nothing.
- **Reads do not count against the input limit.** For the tokens per minute from I3, [cached reads are free](https://platform.claude.com/docs/en/api/rate-limits#cache-aware-itpm). Writes count.
- **Who shares an entry?** Only requests [in the same workspace](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#cache-storage-and-sharing) of the same organization, with the same model. Other companies never read yours.
- **The first answer starts faster too,** because the prefix is not processed again. For a long document, this can matter more than the price.
- **Read the prices again before you plan a budget.** They live in one place in our code, with a date.

### Check yourself

@@hide The same customer asks exactly the same question twice within a minute. Does the second one cost nothing?
No. The prompt is read from the cache, and Claude writes a new answer. You pay a little for the input and the full price for the output. A store for finished answers would be something that you build yourself.
@@end

@@hide A report runs every 20 minutes with the same 10,000 tokens. Which TTL?
One hour. With 5 minutes, every run writes and pays 25 percent extra. With one hour, the first run pays double, and each read costs 5 percent and starts the hour again. From the third run on, it is cheaper than no cache.
@@end

## Lesson 3. One changed character, and everything after it is new {#lesson-3}

### The idea

The API compares prefixes exactly. It puts your request into a fixed order, whatever the order in your code is:

```text title="The order that counts"
model  >  tools  >  system prompt  >  settings  >  messages
```

A change makes everything **after** it new, and leaves everything before it alone. So sort by how often something changes: what never changes comes first, and what is different in each request comes last.

**Think of a tower of blocks.** You can exchange the block at the top at any time. If you exchange one at the bottom, you have to build everything above it again, even though those blocks are the same as before.

### Step by step

[What a change invalidates](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#what-invalidates-the-cache):

| You change | Still readable | Typical cause |
|---|---|---|
| The model | Nothing | A router that sends some requests to another model |
| A tool: name, text, schema, order | Nothing | Tools that depend on the user, or come out of a `set` |
| The system prompt | The tools, if a mark ends there | A time, a name, a request ID |
| `tool_choice`, images added or removed | Tools and system prompt | |
| `effort` | Tools and system prompt, but not on every model | A different effort for each turn |
| `output_config.format` | Nothing | A schema only for the last turn |
| An earlier message | Everything before it | Cutting or repairing the history |

For the effort, it depends on the model whether tools and system prompt stay readable. Set the effort once for each kind of work, and you do not need to know. Our mock keeps them.

Now to the mark. An entry is written **only where a mark is**. When the API looks for an entry, it starts at a mark and [walks back up to 20 blocks](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#how-automatic-prefix-checking-works), and it finds only entries that an earlier request has written there. This leads to the mistake that looks most innocent: a mark on a block that is different each time. Each request then writes an entry that ends with its own question. No later request contains this question, and nobody ever reads it. The policy in front of it was the same all the time, but no mark was there.

Try it. Each request has tools (800 tokens), a system prompt (2,200), earlier messages (500) and a question (100).

@@diagram cache

### Worked example

20 questions about the refund policy, three ways, measured on the mock:

| Version | Writes | Input cost | Compared with no cache |
|---|---|---|---|
| Fixed system prompt, first call alone | 1 | $0.0137 | 88% less |
| The time at the start of the system prompt | 20 | $0.1445 | 25% more |
| Fixed system prompt, all 20 at the same moment | 20 | $0.1440 | 25% more |

The third row has a perfect prompt. An entry [can be read only after the first answer has begun](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#when-a-cache-entry-is-available). Twenty requests that start together do not find anything. Send one, wait for it, and then send the others.

### Where to put what changes

- **The date** goes into the user message: `Today is 2026-12-28.`, and then the question. Even a date without a time would change the system prompt once a day, for every user at the same moment.
- **The name or ID of the user** goes into the user message too, or into a tool that knows the user (I1).
- **Rules that apply only to some requests** belong behind the common part.
- **Tools:** always send the same list in the same order. To forbid them for one request, use `tool_choice: {"type": "none"}`.
- **JSON that you build yourself:** `json.dumps` keeps the order of the dictionary. If that order comes from a database or a `set`, sort it.

### In production

- **Watch the share of cached input.** It is one number for each kind of request. `cost_report.py` prints it from the log. A sudden drop to zero after a deployment is a changed prefix.
- **Test it.** One test sends two different questions and expects a read. It fails on the day when somebody adds a clock.
- **Prepare the cache** before a wave of requests. A request with [`max_tokens: 0`](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#pre-warming-the-cache) writes the entry and gives no answer.
- **The API can explain a miss.** With [cache diagnostics](https://platform.claude.com/docs/en/build-with-claude/cache-diagnostics), you name an earlier answer, and the response says which part has changed. In the challenge, you build a small version for your own log.

### Check yourself

@@hide Which is worse for the cache: a new sentence at the end of the system prompt, or a new tool?
The tool. It stands at the very beginning, and a change makes everything after it new. For our single mark at the end of the system prompt, both have the same effect: the entry ends there, and either change makes it useless.
@@end

@@hide The share of cached input is 95 percent during the day and 10 percent at night. Is something broken?
Probably not. At night, there is often more than 5 minutes between two calls, and the entry has ended. Look at the gaps. You could use one hour, or switch the cache off when there is little traffic. Below about one read in five calls, it costs more than it saves.
@@end

## Lesson 4. A conversation only grows at its end {#lesson-4}

### The idea

A chat is the best case for a cache, as long as you do one thing: only add. The request of turn 5 begins with the complete request of turn 4. If turn 4 has a mark on its last block, turn 5 finds the entry there, reads everything old and writes only what is new.

The same is true for the tool loop. In I1, the loop appended the answer and the tool results to the list and sent it again. This was right from the start. Now we only switch the cache on.

**Think of a paper logbook on a ship.** Nobody tears out pages or corrects old lines. You write below the last line. Whoever read up to yesterday continues from there. If somebody rewrote page 3, every reader would have to begin again.

### Step by step

With `cache="conversation"`, our requests have two marks:

1. **End of the system prompt.** All customers share this entry. The first question of a new customer finds tools and rules in the cache.
2. **Top level of the request.** The API puts this mark on the last block, and it moves along with each turn. This entry belongs to one conversation.

```mermaid
sequenceDiagram
  participant A as Customer A
  participant C as Cache
  participant B as Customer B
  A->>C: turn 1 writes the system prompt and the first question
  A->>C: turn 2 reads all of it and writes only what is new
  B->>C: turn 1 reads the system prompt, shared by all
  B->>C: and writes a conversation of its own
  Note over A,B: cut or change something old, and everything after it is new
```

Three things break it:

- **You cut the beginning.** The prefix is another one.
- **You change an old message,** for example to shorten a tool result that is no longer needed.
- **You change the system prompt in the middle of a chat.**

With current models, there is a second reason not to do this. The answers contain thinking blocks, and you send them back unchanged (F3). They are tied to the conversation in which they were written. If you [change what stands before them](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/change-tools-or-instructions), the API can refuse the request with a `400`. Our mock does the same.

### Worked example

The agent from I1 answers "Which was more expensive, ord_0001 or ord_0021?". Then another customer asks something else. This is the log of the mock run, shortened:

```text title="Two customers, two turns each"
stop=tool_use in=774  cached=0   written=774 out=110 cost=$0.003035
stop=end_turn in=1027 cached=774 written=253 out=120 cost=$0.001910

stop=tool_use in=768  cached=762 written=6   out=99  cost=$0.001081
stop=end_turn in=1344 cached=768 written=576 out=122 cost=$0.002737
```

- The first turn writes 774 tokens: tools, rules and the question.
- The second turn reads them and writes the answer and the tool results.
- The second customer starts with 762 cached tokens. These are the tools and the rules.
- The last write of each run is never read, because no further turn comes. It costs a quarter more than normal input. For the first customer, the run costs $0.0049 with the cache and $0.0059 without.

### What about old tool results?

They are the largest part of a long run, and Claude often needs them only once. Here is the rule for ResolveDesk:

1. **Shorten a result before you send it for the first time.** After that, never touch it.
2. **If a conversation is too long, start a new one** with a summary (lesson 5). The old tool results stay behind. If Claude needs an order again, it calls the tool again and gets the state of today.
3. **For very long tool loops, let the API clear them.** [Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing) (beta) removes old tool results on the server and keeps the thinking blocks valid. It also breaks the cached prefix at that point. Clear a lot, rarely.

We do not use the third one, because our loops end after 8 turns at the latest.

### In production

- **Store the content of an answer as you got it,** with all blocks and the same order of the keys. If your database sorts the keys of a tool input, the prefix changes.
- **Short loops gain little.** The write of the last turn costs extra. The shared mark behind tools and rules is what saves the most with many users.
- **More than 20 new blocks in one turn** can hide the old entry, because the search goes back 20 blocks. Many parallel tool calls count as one, and so do their results.
- **New instructions in the middle of a chat** go into the next user message, not into the system prompt.

### Check yourself

@@hide Why does a conversation have two marks and not only the one at the end?
For a new conversation. Its messages are new, and the entry at the end of another customer's chat does not help. The entry at the end of the system prompt does. It also helps after a summary, when the messages start from zero.
@@end

@@hide A colleague deletes tool results older than five turns before every request, "to save tokens". What do you say?
Each deletion changes the prefix. Everything behind it is written again at 1.25 instead of read at 0.05, and the API may refuse the request because of the thinking blocks. The saving is smaller than the damage. Shorten results before the first sending.
@@end

## Lesson 5. A budget for a long conversation {#lesson-5}

### The idea

At some point, a conversation is too long, even with a cache. Not because of the window, but because Claude has to find three important facts in 40 pages, and because an entry that has ended is expensive to write again. You need a limit, and something that happens when it is reached.

What can happen is **compaction**: Claude summarises the conversation, and a new one starts with the summary. This loses information. The question is which.

**Think of a shift change in a hospital.** The night shift does not repeat every word of the day. It gets a handover: who, what was done, what is open. The name and the dose are not told from memory. They are on the chart, copied exactly. A good handover has both.

That is our design. Claude writes the summary, and **our code copies the order IDs**. A summary is generated text. It is good at "the customer is angry about a double payment" and not guaranteed to keep `ord_0001` letter by letter.

### Step by step

`fit_context` runs before each request of a chat:

1. **Is a tool call open?** Then stop with an error. A tool result must follow its call, and a new conversation would separate them. Compact only between two questions of the user.
2. **Count** the next request, with system prompt and tools. If it is not over the limit, return the messages as they are.
3. **Is the latest question alone too long?** Then no summary can help. Refuse before you pay for one.
4. **Ask for the summary.** Send the unchanged history, with one message added at the end. Everything old is read from the cache.
5. **Check the answer.** If it was cut off, refused, or is a tool call, it is not a summary.
6. **Build a new conversation** with one user message: the summary, the order IDs from the customer's own messages, and the latest question.
7. **Count again.** If the result is still too long, say so.

```mermaid
flowchart TD
  A["Before each request"] --> B{"Is a tool call open?"}
  B -->|no| C{"Is the request over the limit?"}
  B -->|yes| X["Stop with an error"]
  C -->|yes| D{"Is the latest question alone too long?"}
  C -->|no| Y["Send it as it is"]
  D -->|no| E["Ask for a summary, with the history unchanged"]
  D -->|yes| Z["Refuse before you pay"]
  E --> F{"Is it a finished summary?"}
  F -->|yes| G["New conversation: summary, order IDs, question"]
  F -->|no| W["Do not use it"]
  G --> H["Count again"]
```

The first message of the new conversation looks like this:

```text title="What Claude gets after the compaction"
<earlier_conversation>
The customer reported a problem with a payment and asked several questions about refunds
and delivery. We gave general advice. We promised an answer for today. No refund was paid.
</earlier_conversation>
Orders that the customer has named, copied by our software: ord_0001

May I approve INR 900 myself?
```

The summary stands in a **user message** and not in the system prompt. It was written from the text of a customer, and such text is data (F4).

### Worked example

The chat with 30 questions, three limits, on the mock:

| Limit | Summaries | Tokens sent | Cost | Order ID known at the end |
|---|---|---|---|---|
| None | 0 | 137,853 | $0.0618 | yes |
| 5,000 | 1 | 118,093 | $0.0615 | yes |
| 3,500 | 5 | 112,946 | $0.0676 | yes |

Look at the last row. The tightest limit sends the fewest tokens **and costs the most**. The old messages were nearly free, because they came from the cache. Each summary costs an extra call with output at the full price, and then the new conversation has to be written to the cache.

So in a chat with a working cache, you do not compact to save money. You do it to keep the context clear and to stay away from the window. Choose a generous limit. The 5,000 in the lab is so small only to let you see it happen.

### The API can do it too

| | Ours | [Compaction in the API](https://platform.claude.com/docs/en/build-with-claude/compaction) (beta) |
|---|---|---|
| Who counts | We do, before each request | The server, with a threshold, or when you ask for it |
| What is kept | The summary and the IDs that our code copies | A compaction block that you send back |
| Good when | You must guarantee certain facts, or use no beta | Long agent runs, and conversations near the window |

The documentation recommends the version in the API as the normal strategy. We build our own here to show what has to be decided, and because an order ID must survive for certain. You can combine them: let the API summarise, and add your own list of facts. **The version in the API was not tried in this course.**

### In production

- **Keep the full conversation** in your database. The shortened list is only what Claude sees.
- **A failed summary must not stop the chat.** Our limit is about cost and quality, not about safety. `LongChat` notes the failure and goes on with the full history.
- **Test with facts.** Put an ID, an amount and a promise into turn 1, and ask for them after the compaction. "The summary looks good" is not a test.
- **Decide what must survive.** For ResolveDesk, it is the order IDs. In another product, it could be an allergy or a contract number. Copy these with code.

### Check yourself

@@hide Why is the history sent unchanged when we ask for the summary?
It is the prefix that is already in the cache. We add one message at the end and pay about 5 percent of the input price for the rest. A new prompt such as "Summarise this text: ..." would be shorter to write, and would pay the full price for every token.
@@end

@@hide Our code copies IDs only from the messages of the customer. Why not from Claude's answers too?
Claude can name an order that is only an example or a mistake. After the compaction, our list would present it as a fact that the customer has given. The code copies what a person has written.
@@end

## Code walkthrough {#code}

Four files carry the module. `first_call.py` asks for the cache, knows its prices and logs it. `policy.py` has a prompt that is built for the cache. `agent.py` has one new argument. `context_budget.py` keeps a conversation short.

### Prices

@@code solution/first_call.py#cost

- The factor for reads is in the table of each model, since it is not the same for all. The factors for writes are the same everywhere.
- Haiku 5.5 has a second price above 100,000 tokens, and [cached tokens count](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#pricing) towards that limit.
- `cache_creation_input_tokens` contains both kinds of writes. The part for one hour has another price.
- Until I4, `cost()` returned `None` for cached tokens. "Unknown" was the honest answer as long as we had no price.
- **What breaks if you change it:** calculate with `input_tokens` only, and the report shows costs near zero. Everybody is happy until the invoice arrives.

### Ask for the cache

@@code solution/first_call.py#request

- Without `cache`, the request is the same as before. Old code and old tests do not notice anything.
- `cache_control` needs a block, and so the system prompt becomes a list with one text block.
- A typing error such as `cache="sytem"` raises an exception. Otherwise it would only show on the bill.
- **What breaks if you change it:** remove the mark on the system prompt and keep only the top level. Then a growing chat still works, but each new customer pays for tools and rules again.

### See it in the log

@@code solution/first_call.py#record

`in=` was `usage.input_tokens` before. It now shows the size of the whole prompt, as the reader of a log expects.

### A prompt for the cache

@@code solution/policy.py#prompt

- `SYSTEM` is built once when the program starts, and it contains nothing that depends on the day or the person.
- The text of the question is marked as data. "My colleague has already approved it" in a quote is not an approval.
- **What breaks if you change it:** put `date.today()` into the f-string, and the prompt changes each day. A server that runs for weeks would also keep the date of its start.

@@code solution/policy.py#advise

`cache="system"` and not `"conversation"`: each question is asked once. A mark behind it would write 25 tokens for nobody.

### The first one alone

@@code solution/policy.py#first_alone

- `calls[:1]` and `calls[1:]` also work for an empty list. No special case is needed.
- With `return_exceptions=True`, one failed question does not throw away the answers of the others. It stands in the result at its place, and the caller has to look.
- We wait for the complete first answer. The entry is ready as soon as the answer begins, and with streaming you could start the others a little earlier.
- **What breaks if you change it:** start all at once, and the bill is higher than without a cache.

### The tool loop

In `loop` in `agent.py`, the call has one new argument, `cache="conversation"`. Everything else was already right, because the loop only appends.

### Count and find

@@code solution/context_budget.py#size

- `tools` is part of the count. The definitions of the tools from I1 have several hundred tokens. If you forget them, the limit is reached later than you think.
- `dict.fromkeys` removes duplicates and keeps the order. A `set` would give another order each time, and that would be another prefix.
- After the second compaction, the first message contains the older list, and the same function finds it there.

### Fit

@@code solution/context_budget.py#fit

- `call_claude_async` raises an exception for a truncated or refused answer. The only other bad case is a tool call, and we check for that.
- `asked` keeps all blocks of the question. An image from F6 would stay.
- We never say `except: return messages` in here. This function reports, and its caller decides.
- **What breaks if you change it:** leave out the second `size`, and a very long question costs you a summary that nobody can use, for each attempt.

### The chat

@@code solution/context_budget.py#chat

- `self.messages` changes only at the end, after a complete answer. After a failure, the chat is as it was, and the user can ask again.
- `TooLong` is not caught. The user has to hear that the message is too long.
- A failed summary is a warning in the log. If you see many of them, your chats grow without a limit.

## Guided lab {#lab}

You will fill in the `TODO` lines in four files in `starter/`: `first_call.py`, `policy.py`, `agent.py` and `context_budget.py`. The scripts `cache_lab.py` and `long_chat.py` are complete. They measure what you have built.

The mock follows the rules of the real cache: exact prefixes, marks, 512 tokens, 20 blocks, 5 minutes. It counts one token for four characters. The real API counts in another way, and the numbers there will be different.

### Step 1. Set up and measure

Unzip `I5_code.zip` and open a terminal in the `I5_code` folder.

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
40 failed, 21 passed, 1 skipped
```

Keep this **test terminal** in `I5_code`. Open two more in `I5_code/starter`.

**The mock terminal.** Each answer takes half a second, so that parallel requests really overlap:

@@shell
cd starter
source ../.venv/bin/activate
export MOCK_DELAY=0.5
python -m uvicorn mock_claude:app --port 9002
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
$env:MOCK_DELAY="0.5"
python -m uvicorn mock_claude:app --port 9002
@@end

**The lab terminal:**

@@shell
cd starter
source ../.venv/bin/activate
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
python cache_lab.py
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
$env:ANTHROPIC_API_KEY="not-a-real-key"
python cache_lab.py
@@end

If port 9002 is taken, choose another one and change `ANTHROPIC_BASE_URL`.

```text title="Expected"
call   full price   written   read      input cost
   1         2877         0      0       $0.005754
   2         2887         0      0       $0.005774
   3         2884         0      0       $0.005768
 ...
  20         2882         0      0       $0.005764
20 calls, 0 wrote to the cache: input $0.1152, without a cache $0.1152 (+0%). 0% of the input was read from the cache.
```

The script asks for the cache already, but `request()` ignores it. You pay for the whole policy 20 times.

Before you go on, read `tests/test_mock_cache.py`. These 13 tests pass from the start. Each one shows a rule from the lessons in a few lines.

### Step 2. Ask for the cache and know its price

Complete the four `TODO step 2` places in `first_call.py`: `price`, `cost`, `all_input` and `request`. Then, in the test terminal:

@@shell
python -m pytest -q tests/test_cost.py
@@windows
python -m pytest -q tests/test_cost.py
@@end

```text title="Expected last line"
16 passed
```

Now measure again in the lab terminal with `python cache_lab.py`:

```text title="Expected"
call   full price   written   read      input cost
   1           20      2857      0       $0.007183
   2           30      2857      0       $0.007202
   3           27      2857      0       $0.007196
 ...
  20           25         0   2857       $0.000336
20 calls, 5 wrote to the cache: input $0.0409, without a cache $0.1152 (-64%). 74% of the input was read from the cache.
```

This is much better, and there is something left. The script sends five questions at a time. The first five did not find anything, and each of them has written the same policy.

Compare the first and the last row: $0.007183 and $0.000336. The first call costs more than a call without a cache.

### Step 3. The prompt, the date and the first call

Ask one question twice:

@@shell
python policy.py "Can I approve INR 1,400?"
python policy.py "Can I approve INR 1,400?"
@@windows
python policy.py "Can I approve INR 1,400?"
python policy.py "Can I approve INR 1,400?"
@@end

Both log lines show `in=2875 cached=0 written=0`. Complete the three `TODO step 3` places in `policy.py`: `question`, `advise` and `first_alone`. Test:

@@shell
python -m pytest -q tests/test_policy.py
@@windows
python -m pytest -q tests/test_policy.py
@@end

```text title="Expected last line"
8 passed
```

Empty the cache of the mock, and measure again:

@@shell
python mock_claude.py forget
python cache_lab.py
@@windows
python mock_claude.py forget
python cache_lab.py
@@end

```text title="Expected last line"
20 calls, 1 wrote to the cache: input $0.0137, without a cache $0.1154 (-88%). 94% of the input was read from the cache.
```

Now the two mistakes from the incident. Empty the cache before each run:

@@shell
python mock_claude.py forget
python cache_lab.py --clock
python mock_claude.py forget
python cache_lab.py --at-once
@@windows
python mock_claude.py forget
python cache_lab.py --clock
python mock_claude.py forget
python cache_lab.py --at-once
@@end

```text title="Expected last lines"
20 calls, 20 wrote to the cache: input $0.1445, without a cache $0.1158 (+25%). 0% of the input was read from the cache.
20 calls, 20 wrote to the cache: input $0.1440, without a cache $0.1154 (+25%). 0% of the input was read from the cache.
```

Both look the same in the numbers, and the causes are different. The first one never gets better. The second one is good again a second later: run `python cache_lab.py --at-once` once more **without** `forget`, and all 20 calls read.

Empty the cache once more and ask the question about INR 1,400 twice. The log now shows `written=2857` and then `cached=2857`.

### Step 4. The tool loop

This step needs the Orders API from F2. Open the **orders terminal** in `I5_code/starter`:

@@shell
cd starter
source ../.venv/bin/activate
python orders_auth.py add resolvedesk orders:read
export ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=0
python -m uvicorn orders_api:app --port 9001
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
python orders_auth.py add resolvedesk orders:read
$env:ORDERS_FAIL_RATE="0"
$env:ORDERS_SLOW_RATE="0"
python -m uvicorn orders_api:app --port 9001
@@end

Copy the secret into the lab terminal, and run the agent once before you change it:

@@shell
export ORDERS_CLIENT_ID=resolvedesk
export ORDERS_CLIENT_SECRET=...
python order_tools.py cust_001 "Which was more expensive, ord_0001 or ord_0021?" --log
@@windows
$env:ORDERS_CLIENT_ID="resolvedesk"
$env:ORDERS_CLIENT_SECRET="..."
python order_tools.py cust_001 "Which was more expensive, ord_0001 or ord_0021?" --log
@@end

```text title="Expected, shortened"
claude ... stop=tool_use in=774 cached=0 written=0 out=110 thinking=90 cost=$0.002648 ...
claude ... stop=end_turn in=1027 cached=0 written=0 out=120 thinking=90 cost=$0.003254 ...
agent stop=end_turn turns=2 calls=2 failed=0 unsure=0 cost=$0.005902
```

Complete `TODO step 4` in `agent.py`. It is one argument. Run `python -m pytest -q tests/test_agent_cache.py` and expect `4 passed`. Then run the agent again, and after it another customer:

@@shell
python order_tools.py cust_001 "Which was more expensive, ord_0001 or ord_0021?" --log
python order_tools.py cust_002 "Where is my last order?" --log
@@windows
python order_tools.py cust_001 "Which was more expensive, ord_0001 or ord_0021?" --log
python order_tools.py cust_002 "Where is my last order?" --log
@@end

```text title="Expected, shortened"
claude ... stop=tool_use in=774 cached=0 written=774 out=110 thinking=90 cost=$0.003035 ...
claude ... stop=end_turn in=1027 cached=774 written=253 out=120 thinking=90 cost=$0.001910 ...
agent stop=end_turn turns=2 calls=2 failed=0 unsure=0 cost=$0.004945

claude ... stop=tool_use in=768 cached=762 written=6 out=99 thinking=90 cost=$0.001081 ...
claude ... stop=end_turn in=1344 cached=768 written=576 out=122 thinking=90 cost=$0.002737 ...
agent stop=end_turn turns=2 calls=1 failed=0 unsure=0 cost=$0.003818
```

The first turn of the second customer reads 762 tokens. The customer is not part of the prompt at all, because the tools know who is logged in (I1). That decision was made for security, and now it helps the cache too.

### Step 5. A budget for a long chat

Look at the problem first. The 30 answers take about 15 seconds:

@@shell
python mock_claude.py forget
python long_chat.py --limit 5000
@@windows
python mock_claude.py forget
python long_chat.py --limit 5000
@@end

```text title="Expected last lines. The limit does nothing yet"
turn 25:  5699 tokens sent,  5587 of them read from the cache
turn 30:  6285 tokens sent,  6165 of them read from the cache
You:    Which order did I ask about at the beginning?
Claude: You asked about order ord_0001.
137,853 input tokens in 30 requests, $0.0618. Without a cache: $0.3086
```

Now complete the two `TODO step 5` places in `context_budget.py`: `order_ids` and `fit_context`. The six points in the comment are the steps from lesson 5. Test:

@@shell
python -m pytest -q tests/test_budget.py
@@windows
python -m pytest -q tests/test_budget.py
@@end

```text title="Expected last line"
20 passed
```

Empty the cache and run the chat with the limit again:

```text title="Expected, shortened"
turn 15:  4538 tokens sent,  4422 of them read from the cache
        context shortened before=5002 after=2934 limit=5000
turn 20:  3051 tokens sent,  2934 of them read from the cache
turn 25:  3631 tokens sent,  3519 of them read from the cache
turn 30:  4218 tokens sent,  4097 of them read from the cache
You:    Which order did I ask about at the beginning?
Claude: You asked about order ord_0001.
118,093 input tokens in 31 requests, $0.0615. Without a cache: $0.2705
```

Our mock always forgets the order ID when it writes a summary. We built it like this on purpose. Claude still knows the order, because your code has copied it.

Now try a tighter limit, again after `forget`:

@@shell
python mock_claude.py forget
python long_chat.py --limit 3500
@@windows
python mock_claude.py forget
python long_chat.py --limit 3500
@@end

```text title="Expected last line"
112,946 input tokens in 35 requests, $0.0676. Without a cache: $0.2656
```

Fewer tokens, five summaries, and a higher price than without any limit.

### Step 6. Time, the report, and everything together

Stop the mock with Ctrl+C. Start it again with entries that live for 2 seconds, and with no delay:

@@shell
export MOCK_DELAY=0 MOCK_CACHE_SECONDS=2
python -m uvicorn mock_claude:app --port 9002
@@windows
$env:MOCK_DELAY="0"
$env:MOCK_CACHE_SECONDS="2"
python -m uvicorn mock_claude:app --port 9002
@@end

In the lab terminal, ask six questions with one second between them, and write the log into a file. Then ask again with three seconds between them:

@@shell
python cache_lab.py --pause 1 --calls 6 --log lab.log
python cost_report.py lab.log 6
python mock_claude.py forget
python cache_lab.py --pause 3 --calls 6
@@windows
python cache_lab.py --pause 1 --calls 6 --log lab.log
python cost_report.py lab.log 6
python mock_claude.py forget
python cache_lab.py --pause 3 --calls 6
@@end

```text title="Expected last lines of the three scripts"
6 calls, 1 wrote to the cache: input $0.0089, without a cache $0.0347 (-74%). 82% of the input was read from the cache.
6 calls, $0.0158 in total, $0.00264 for each ticket, 82% of the input read from the cache
6 calls, 6 wrote to the cache: input $0.0432, without a cache $0.0347 (+25%). 0% of the input was read from the cache.
```

In the first run, the last question comes 5 seconds after the first one, and the entry lives for 2 seconds. It is still there, because each read starts its time again.

Finally, run everything in the test terminal:

@@shell
python -m pytest -q tests
@@windows
python -m pytest -q tests
@@end

```text title="Expected last line"
61 passed, 1 skipped
```

The skipped file belongs to the challenge.

### Step 7. Optional: the real API

This step costs money. The five questions cost $0.03 in our run. Set a spend limit in the [Claude Console](https://platform.claude.com) first. The program reads your key from the file `.env`, as in F3.

@@shell
unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
python cache_lab.py --calls 5
@@windows
Remove-Item Env:ANTHROPIC_BASE_URL, Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
python cache_lab.py --calls 5
@@end

```text title="From our run on 30 December 2026. Your numbers will differ"
call   full price   written   read      input cost
   1           46      3957      0       $0.009985
   2           58         0   3957       $0.000512
   3           56         0   3957       $0.000508
 ...
   5           50         0   3957       $0.000496
5 calls, 1 wrote to the cache: input $0.0120, without a cache $0.0401 (-70%). 79% of the input was read from the cache.
```

The pattern is the one of the mock: one call writes, and the others read. With `--calls 20`, the write is shared by more questions, so the saving grows. The table shows only the input. The answers cost more than that here, about $0.02. Afterwards, set the two lab variables again.

## Break it on purpose {#break}

For all three, start the mock again with the normal lifetime: set `MOCK_CACHE_SECONDS` to `300`.

### Failure 1. The customer in the system prompt

A colleague wants friendlier answers and tells Claude who the customer is. In `ask` in `order_tools.py`, change one line:

```python title="Change for a moment"
    return await run_agent(client, f"The customer is {customer_id}.\n{SYSTEM}", question, order_tools(orders, customer_id), **options)
```

Run `python order_tools.py cust_001 "Where is my last order?" --log`, and then the same for `cust_002`.

```text title="Symptom: the first log line of each customer"
claude ... stop=tool_use in=774 cached=0 written=774 out=99 thinking=90 cost=$0.002925 ...
claude ... stop=tool_use in=774 cached=0 written=774 out=99 thinking=90 cost=$0.002925 ...
```

**Diagnosis:** all answers are right, and all old tests of the tools pass. Within one run, the second turn still reads from the cache, and the share of cached input looks fine at first sight. The loss is only visible in the **first** turn: `cached=0` for every new customer. Compare the first requests of two customers, part by part, and you find the line at the start of the system prompt. The test `test_agent_shares_tools_and_rules_between_customers` catches it. Undo the change.

### Failure 2. A summary without the chart

In `fit_context`, trust the summary alone:

```python title="Change for a moment"
    if ids := []:
```

Run `python long_chat.py --limit 5000`.

```text title="Symptom"
You:    Which order did I ask about at the beginning?
Claude: I see no order number here. Please send it to me.
```

**Diagnosis:** no error, no warning, and a customer who has to repeat themselves. With the real Claude, this would happen now and then and not always, which makes it harder to find. Look for the line `context shortened` in the log before the bad answer. Then read the first message of the new conversation: is the fact in there? If not, Claude cannot know it. Undo the change.

### Failure 3. Keep only the latest messages

This one is built into the script. It cuts old messages, as many tutorials recommend:

@@shell
python long_chat.py --keep-last 5
@@windows
python long_chat.py --keep-last 5
@@end

```text title="Symptom, in turn 4"
400: messages.1.content.0: Invalid `signature` in `thinking` block. The block is bound to a different conversation.
```

**Diagnosis:** the messages are complete and in the right order. But the first question is missing, and the thinking blocks in the later answers belong to a conversation that began with it. A retry cannot help, because the same request fails again. If you removed the thinking blocks as well, the error would disappear, and two problems would stay: the order ID from turn 1 is gone, and each cut changes the prefix, which means that the messages are written to the cache again in every turn. The text of the error comes from our mock. The real one can be worded in another way.

## Challenge: why did the cache miss? {#challenge}

The share of cached input drops to zero after a deployment. You have the log, and it contains no prompts, for good reasons: they hold customer data. What could you have logged that shows the cause and no text?

Write two functions in `starter/why_miss.py`:

```python title="The interface"
def fingerprint(body: dict) -> list[tuple[str, str]]: ...
def first_change(before, after) -> str | None: ...
```

`fingerprint` gives one pair for each part of a request: a name and a short hash. `first_change` compares two of them and names the first difference, such as `system` or `tools.1`.

Rules:

1. The parts come in the order of the cache: `model`, `tools.0`, `tools.1` and so on, `system`, `settings` (effort, format and `tool_choice`), `messages.0`, `messages.1` and so on.
2. No text of the request may be in the result, and the request itself must not be changed.
3. `cache_control` is not part of the prompt. A mark that moves is no change.
4. Another order of the keys **is** a change.
5. New messages at the end are no change. A missing message is one, and so is one more tool.
6. The content of an answer can be a list of SDK objects or of dictionaries from your database. Both give the same result.

Test with `python -m pytest -q tests/test_why_miss.py`. You need `16 passed`.

@@hide Hint 1: the shape
Build a list of pairs (name, value) in the right order first. Then replace each value by the hash of its JSON. Do not use `sort_keys`, because of rule 4.
@@end

@@hide Hint 2: one more tool
With the tools A and B before and A, B and C after, the lists differ at the place where one has `tools.2` and the other has `system`. What do you want to report if a tool was removed? A small extra entry that says "the tools end here" makes both cases easy.
@@end

@@hide Hint 3: SDK objects
`json.dumps(body, default=lambda block: block.to_dict())` turns the blocks of an answer into dictionaries. `json.loads` of that gives you a copy that you can work on. The original stays as it was.
@@end

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the important parts are shown in the [code walkthrough](#code). Check the supplied version from the `I5_code` folder with:

@@shell
python -m pytest -q tests --target solution
@@windows
python -m pytest -q tests --target solution
@@end

```text title="Expected last line"
77 passed
```

@@hide Show the full `first_call.py`
@@code solution/first_call.py
@@end

@@hide Show the full `policy.py`
@@code solution/policy.py
@@end

@@hide Show the full `agent.py`
@@code solution/agent.py
@@end

@@hide Show the full `context_budget.py`
@@code solution/context_budget.py
@@end

@@hide Show the supplied scripts `cache_lab.py` and `long_chat.py`
@@code solution/cache_lab.py
@@code solution/long_chat.py
@@end

@@hide Show the challenge solution
@@code solution/why_miss.py

```text title="Two customers with failure 1: the fingerprint of the first, and the first change"
('model', '5d0415d65a92')
('tools.0', 'e350f95a3bb3')
('end of tools', '74234e98afe7')
('system', '722e56304da7')
('settings', '952522075a98')
('messages.0', '5b2612eac398')
first change: system
```

- **It names the first difference only.** Everything behind it is new for the cache anyway.
- **A short hash of a short text can be guessed.** If somebody can read your log and knows that a message is "yes" or "no", they can hash both and compare. For messages, log only the names up to `settings`, or use an HMAC with a secret (I4).
- **It says nothing about time.** If there is no change and still no read, look at the gap between the requests, at the 512 tokens, and at requests that started together.
- **The API offers the same** with [cache diagnostics](https://platform.claude.com/docs/en/build-with-claude/cache-diagnostics). You send the ID of an earlier answer and get a reason such as `system_changed`. That is less work, and it sees what the server sees. Your own version works for old log lines.
@@end

@@hide Show the tests
@@code tests/test_mock_cache.py
@@code tests/test_cost.py
@@code tests/test_policy.py
@@code tests/test_agent_cache.py
@@code tests/test_budget.py
@@code tests/test_why_miss.py
@@end

## Common mistakes {#mistakes}

### Something that changes, at the start

```python title="Wrong"
system = f"Current time: {datetime.now()}\n\n{POLICY}"
```

Every request has another prefix. Each one pays for a write, and nobody reads.

```python title="Right"
system = POLICY  # with the mark
messages = [{"role": "user", "content": f"Today is {date.today()}.\n{question}"}]
```

### Another tool list for each request

```python title="Wrong"
tools = [t for t in ALL_TOOLS if is_useful(t, question)]
```

The tools stand at the very beginning. Another list means that everything is new, the system prompt included.

```python title="Right"
tools = ALL_TOOLS  # always the same, in the same order
tool_choice = {"type": "none"}  # only if this request must not use any
```

If you have different kinds of users with different rights, that is a good reason for two lists. Each list then has a cache entry of its own.

### The mark on the block that changes

```python title="Wrong"
content = [{"type": "text", "text": POLICY + question, "cache_control": {"type": "ephemeral"}}]
```

The entry ends with the question. The next question is another text.

```python title="Right"
system = [{"type": "text", "text": POLICY, "cache_control": {"type": "ephemeral"}}]
messages = [{"role": "user", "content": question}]
```

### Everything at once, with an empty cache

```python title="Wrong"
answers = await asyncio.gather(*(advise(client, q, today) for q in questions))
```

```python title="Right"
answers = await first_alone([lambda q=q: advise(client, q, today) for q in questions])
```

Note `q=q`. Without it, all functions would use the last question.

### Cost from input_tokens alone

```python title="Wrong"
dollars = usage.input_tokens * 2.00 / 1_000_000
```

With a good cache, this field is almost zero. Reads and writes are missing in your report and not on the invoice.

```python title="Right"
dollars = cost(model, usage)  # all three fields, each with its own price
```

### Cut the old messages

```python title="Wrong"
messages = messages[-10:]
```

This loses facts, separates tool calls from their results, invalidates thinking blocks and breaks the cache. It does all of this in every turn from then on.

```python title="Right"
messages = await fit_context(client, system, messages, limit=50_000)  # rarely, with a summary and the IDs
```

## Interview questions {#interview}

Answer aloud first, in about 60 seconds. Then compare.

@@interview

## Quiz {#quiz}

@@quiz

## One-page summary {#summary}

### Key rules

1. Every request carries everything. The cost of a chat grows with the square of its turns.
2. The size of the prompt is `input_tokens` plus `cache_read_input_tokens` plus `cache_creation_input_tokens`.
3. The cache keeps a prefix, not an answer. The output always costs the full price.
4. A write costs 1.25 times the input price, a read 0.05 times. Only reads save money.
5. The order is model, tools, system prompt, settings, messages. A change makes everything after it new.
6. The mark goes to the end of the part that stays the same.
7. The date, the user and the question come after the mark.
8. For parallel requests, send the first one alone.
9. A conversation only grows at its end. Shorten a tool result before you send it for the first time.
10. Compact rarely, and to keep the context clear. In a cached chat, it does not save money.
11. What must survive a summary is copied by code.
12. Log the share of cached input, and test that a second question reads.

### Decision table

| Situation | Do this |
|---|---|
| Many questions, same long instructions | `cache="system"` |
| A chat or a tool loop | `cache="conversation"` |
| One call, or gaps of hours | No cache |
| Regular gaps between 5 and 60 minutes | A TTL of one hour, if there are at least three calls |
| Less than 512 tokens in front of the mark | No cache. The mark would do nothing |
| A wave of parallel requests | One first, then the others. Or prepare the cache with `max_tokens: 0` |
| Reads drop to zero after a deployment | Compare model, tools and system prompt with the old version |
| Reads drop to zero, nothing was deployed | Look for a time or an ID, unstable JSON, and longer gaps |
| No read and no write | The prompt is too short, or the mark is missing |
| Always a write, never a read | Something before the mark changes, or the mark is on the changing block |
| The conversation is over the limit | `fit_context`, between two questions |
| The latest message alone is over the limit | Refuse, and tell the user |
| The summary fails | Go on with the full history, and log it |
| A very long agent run | Compaction or context editing in the API (beta) |

### Commands

| Task | Command |
|---|---|
| Start the mock | `python -m uvicorn mock_claude:app --port 9002` |
| Measure 20 questions | `python cache_lab.py` |
| Without a cache | `python cache_lab.py --cache none` |
| With a clock, or all at once | add `--clock`, or `--at-once` |
| Empty the cache of the mock | `python mock_claude.py forget` |
| Ask about the policy | `python policy.py "Can I approve INR 1,400?"` |
| A chat with 30 turns | `python long_chat.py --limit 5000` |
| Cost and cached share from a log | `python cost_report.py lab.log 6` |
| Test your code | `python -m pytest -q tests` |

## Project step {#project}

1. Copy `first_call.py`, `agent.py`, `context_budget.py`, `policy.py`, `refund_policy.md`, `questions.txt`, `cache_lab.py`, `long_chat.py`, `cost_report.py` and `mock_claude.py` from `starter/` into your `resolvedesk` folder. Five of them replace existing files. `context_budget.py` replaces the version from the course starter.
2. Copy `conftest.py`, `test_mock_cache.py`, `test_cost.py`, `test_policy.py`, `test_agent_cache.py` and `test_budget.py` into `resolvedesk/tests_f3`. The new `conftest.py` replaces the old one. If you have solved the challenge, copy `why_miss.py` and `test_why_miss.py` too.
3. In `tests_f3/test_first_call.py`, delete the function `test_log_cached_tokens_have_no_price_yet`. It said that cached tokens have no price **yet**. Now they have one, and `test_cost.py` checks it.
4. Run `python -m pytest -q` inside `resolvedesk`. The expected last line is `624 passed, 1 skipped`. The challenge of I4 adds 9 passed tests, and the challenge of this module adds 16.

What changed compared with the old files:

| Old | New | Why |
|---|---|---|
| `cost()` gave `None` for cached tokens | It knows the prices for reads and both kinds of writes | A cost without them is wrong |
| `in=` in the log was `input_tokens` | It is the whole prompt, with `cached=` and `written=` | The old field is only the rest |
| Each turn of an agent paid for everything | `cache="conversation"` | The next turn sends it again |
| `fit_context` called the API directly | It uses `call_claude_async` | Every call belongs in the log, with its cost |
| `fit_context` did not count tools | It counts them | The limit was reached too late |
| It paid for a summary, even if the question alone was too long | It checks first | The summary could not help |
| It replaced a history with an open tool call | It refuses | The result would stand without its call |
| Order IDs survived if the summary kept them | Code copies them | A summary is generated text |

### Done when

@@checklist
cache_read_input_tokens is above zero from the second question on
Two questions on different days use the same system prompt
20 questions write the policy once
The first turn of a new customer reads tools and rules from the cache
The log shows the whole prompt, the cached part and the written part
The cost report shows the share of cached input
A test fails if somebody puts a clock into the system prompt
A chat with 30 turns stays below its limit and still knows the order from turn 1
A question that is too long is refused before anything is paid
A failed summary does not end the chat
I can say our rule for old tool results in one sentence
python -m pytest -q passes inside resolvedesk
@@end

**Next:** I6. ResolveDesk has more than 600 tests, and none of them tells you whether Claude's answers are good, or why one ticket took 40 seconds. You will test the system in layers and follow one ticket through all of its parts.
