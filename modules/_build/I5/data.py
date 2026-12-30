"""Interview questions, quiz and Markdown version of the diagram for module I5."""
TITLE = "Context and prompt caching"
LEAD = "Pay once for the part of a request that repeats, keep the part that grows below a limit, and see in the log whether it works."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "What does prompt caching do, and what does it not do?",
  "It keeps the work that the model has done for the beginning of a prompt. If the next request starts with exactly the same tools, system prompt and messages, up to a point that I mark, this part is read from the cache and not processed again. For Claude Sonnet 5.6, a read costs 5 percent of the normal input price, and the answer starts sooner. Writing the entry costs 25 percent extra for a lifetime of 5 minutes. It is not a cache of answers. The model still reads my question, writes a new answer, and I pay the full price for the output. It also does not make the context smaller. The cached tokens still take up space in the window.",
  "When would you not use it?", "For a prompt that is used once, for calls that are usually more than the lifetime apart, and for a prefix below the minimum, which is 512 tokens for this model. The first two would cost 25 percent more, and the third would do nothing.",
  "\"If a user asks the same question again, we get the answer for free.\"", "That describes a store for answers, which the application would have to build. The prompt cache saves input only."),
 ("Basic", "How do you find out whether the cache works?",
  "I look at three fields in the usage of each answer. `cache_read_input_tokens` is the part that was found, `cache_creation_input_tokens` is the part that was written, and `input_tokens` is only the rest. The size of the prompt is the sum. On the first call, I expect a write. From the second call on, I expect a read of the same size and almost no write. I log all three for each call, and my report shows the share of input that was read. I also have a test: two different questions, and the second one must read. It fails when somebody adds a timestamp to the system prompt.",
  "You see a write on every call and never a read. What does that mean?", "The entry is stored under something that never comes again. Either a value before the mark changes, or the mark is on the block with the question, or the calls start at the same moment.",
  "\"I compare the invoices of two months.\"", "Traffic changes too, and a month is a long time to pay 25 percent extra. The answer to each call tells you at once."),
 ("Basic", "Why does the cost of a long chat grow so quickly?",
  "The API keeps no state, and each request sends the whole conversation again. If every turn adds the same number of tokens, turn n sends n times that amount, and all turns together grow with the square of n. Twice as many turns cost about four times as much. In my lab, the last request of a chat with 30 turns had about 6,300 tokens, and all requests together had 138,000. There are two answers. The cache makes the old part cheap: the same chat cost 6 cents and not 31. And above some length, I replace the history with a summary, mainly to keep the context clear.",
  "Does a tool loop have the same problem?", "Yes, and a bigger one, since tool results are long. A result from turn 2 is sent again in every later turn. So I return only the fields that the model needs.",
  "\"Long answers are expensive.\"", "Output is a part of the bill, but it is paid once. The history is paid again in each turn."),
 ("Intermediate", "The cache hit rate suddenly drops to zero. Where do you look?",
  "At what has changed in the prefix, in the order in which the API reads it: model, tools, system prompt, settings, messages. If the drop came with a deployment, I compare the first request of both versions. Typical causes are a new tool, another order of the tools, a new sentence in the system prompt, or a timestamp or user ID near the start. JSON with an unstable order of the keys is another one. A changed model, output format or effort counts too. If nothing was deployed, I look at time: are the gaps longer than 5 minutes, or do many requests start together before the first entry is ready? I log a short hash for each part of the request, and then the first different hash names the cause. The API also offers cache diagnostics for this.",
  "After a deployment, is some loss normal?", "Yes. A new prompt has to be written once. After that, the reads must come back within a few calls. If they do not, something changes in every request.",
  "\"I increase the lifetime to one hour.\"", "If the prefix changes, a longer lifetime does not help, and each write now costs twice the input price."),
 ("Intermediate", "How do you design a prompt so that it caches well?",
  "I sort by how often something changes. First the tools, always the same list in the same order. Then the system prompt with the rules and documents, without a date, a name or an ID. The mark goes to its end. Behind it come the messages, and there I put today's date, the user and the question. For a conversation, I add a second mark on the last block, which moves along with each turn. Then the shared part serves all users, and the second entry serves this chat. I keep one effort for each kind of work. I check that the shared part has at least 512 tokens, and a test makes sure that the second request reads.",
  "Some users may use more tools than others. What now?", "I keep one fixed list for each role. Each list gets an entry of its own, and all users with this role share it. The permission itself is checked in the code of the tool and not by the list.",
  "\"I put `cache_control` on everything.\"", "There are at most four marks, and each entry that nobody reads costs 25 percent extra. The place matters and not the number."),
 ("Intermediate", "A conversation gets too long. What are your options?",
  "Cutting the oldest messages is the tempting one, and it is bad. It loses facts, can separate a tool call from its result, invalidates thinking blocks and breaks the cache in every turn. I use compaction. When the counted tokens pass my limit, the model writes a summary for a handover, and a new conversation starts with this summary and the latest question. Facts that must survive, such as order IDs, are copied by my code and not trusted to the summary. The full history stays in the database. The API can do this on the server as well, with compaction, and it can clear old tool results in long agent runs. I would use that for conversations near the window. I test it by asking for facts from the first turn afterwards.",
  "Does compaction save money?", "Not much in a chat with a working cache. In my lab, a very tight limit cost more than no limit, because each summary is an extra call and the new conversation is written again. I do it for quality and for the window.",
  "\"The window has a million tokens, so there is no problem.\"", "Answers get worse with a long context full of old details, and the first request after a pause longer than the lifetime pays for all of it again."),
 ("Scenario", "You switched caching on, and the bill went up by 25 percent. Explain it to your manager and fix it.",
  "I would say: we pay a small extra to store our instructions, and we get a large discount when we use them again. At the moment, we store them every time and never use them again. The number itself is the hint, because a write costs exactly 1.25 times the input price. So I look for what makes each request different. First I compare two requests from the same minute. If the system prompt differs, for example by a clock, I move that value into the user message. If both are the same, I look at where the mark is, and whether the calls start in parallel. After the fix, I expect one write and then reads at 5 percent. I show the share of cached input before and after, and I add a test, so that nobody brings the clock back.",
  "The traffic is only four calls per hour. What do you do?", "The entry has usually ended before the next call. I try the lifetime of one hour. It costs twice the input price once, and with four regular calls per hour, the reads keep it alive. For fewer calls, I switch the cache off.",
  "\"Caching does not work for our case, we should turn it off.\"", "It gives up a large saving because of one line. The numbers already say what is wrong."),
 ("Scenario", "At nine o'clock, a job sends 500 requests with the same 20,000-token manual. How do you run it?",
  "If all 500 start together, nobody finds an entry, because it can be read only after the first answer has begun. All of them would write, and we would pay 25 percent more. So I send one request first and wait for it. Then I start the others with a limited number at a time. The order of magnitude: 500 times 20,000 tokens are 10 million tokens, that is $20 at the normal price for Sonnet. With one write and 499 reads, it is about $1 for the manual. It also helps with the rate limit, because cached reads do not count towards input tokens per minute. If one request fails, the others go on, and I collect the failures. And if nobody needs the results at once, I would look at the Batch API for its lower price.",
  "What if the first request fails?", "Then there may be no entry, and the next few requests write it. That costs a little and breaks nothing. I would not stop the job for it.",
  "\"I use asyncio.gather for all 500, then it is fastest.\"", "It is the most expensive way, and 10 million uncached tokens in one minute will probably hit the rate limit."),
]

QUIZ = [
 ("What is the size of a prompt with `input_tokens: 30`, `cache_read_input_tokens: 2000` and `cache_creation_input_tokens: 500`?",
  ["30", "530", "2,030", "2,530"], 3,
  "The three fields do not overlap. Their sum is the whole prompt."),
 ("Which part of a request comes first for the cache?",
  ["The system prompt", "The tools", "The messages", "Whatever comes first in our JSON"], 1,
  "The order is tools, system prompt, messages. A changed tool makes everything behind it new."),
 ("A prefix is written with the 5-minute lifetime and read once. Compared with two normal calls, the prefix costs",
  ["less: 1.30 and not 2 times the input price", "the same", "more: 2.05 times the input price", "nothing for the second call"], 0,
  "1.25 for the write and 0.05 for the read on Sonnet 5.6. The value 2.05 belongs to the lifetime of one hour."),
 ("Every call writes 2,900 tokens and reads none. The system prompt is fixed. What is a likely cause?",
  ["The prompt is too short", "The lifetime is too long", "The mark is on the block with the question", "The answers are different"], 2,
  "The entry then ends with a question that never comes again. With a prompt that is too short, there would be no write either."),
 ("You send 100 equal prompts at the same moment, with an empty cache. How many writes do you get?",
  ["About 100", "1", "20", "None"], 0,
  "The entry can be read only after the first answer has begun. All the others have started before that."),
 ("Both cache fields are 0, although the mark is set. What do you check first?",
  ["The API key", "Whether the output was cut off", "Whether two customers share the prompt", "Whether the prefix reaches the minimum of 512 tokens"], 3,
  "Below the minimum, there is no error and no entry."),
 ("Where does today's date belong?",
  ["At the end of the system prompt", "Into the user message, behind the mark", "Into the description of a tool", "Into the name of the model"], 1,
  "At the end of the system prompt, it would still stand before the mark and would change the entry every day."),
 ("Why does `fit_context` copy the order IDs with code?",
  ["The API does not allow IDs in a summary", "It makes the summary shorter", "A generated summary can leave out or change an ID", "IDs cannot be cached"], 2,
  "Generated text is good for the story. An exact value that must survive needs an exact copy."),
 ("In a chat with a working cache, you lower the limit from 5,000 to 3,500 tokens. What happened in our lab?",
  ["Fewer tokens and a higher price", "Fewer tokens and half the price", "More tokens and a lower price", "Nothing"], 0,
  "The old tokens were read for 5 percent. Five summaries cost five extra calls and five new conversations to write."),
 ("An old tool result is very long. What is our rule?",
  ["Delete it after five turns", "Shorten it in the history before each request", "Shorten it before you send it for the first time, and never touch it afterwards", "Move it into the system prompt"], 2,
  "Later changes break the prefix and can make the API refuse the thinking blocks behind it."),
]

MD_DIAGRAMS = {
"cache": '''```mermaid
flowchart LR
  T[Tools] --> S[System prompt] --> M1((mark 1)) --> E[Earlier messages] --> Q[Question] --> M2((mark 2))
  X[A change in any part] -.-> N[Everything behind it is new]
```

The second of two requests, with tools (800 tokens), system prompt (2,200), earlier messages (500) and a question (100). The last column is the input cost of both requests together, compared with no cache:

| What is different | Mark | Read | Written | Full price | Both requests |
|---|---|---|---|---|---|
| Only the question | System prompt | 3,000 | 0 | 600 | 29% less |
| Only the question | Last message | 0 | 3,600 | 0 | **25% more** |
| Only the question | Both | 3,000 | 600 | 0 | 25% less |
| The conversation continues | System prompt | 3,000 | 0 | 800 | 28% less |
| The conversation continues | Last message, or both | 3,600 | 200 | 0 | 33% less |
| Another effort | System prompt | 3,000 | 0 | 600 | 29% less |
| Another effort | Last message | 0 | 3,600 | 0 | **25% more** |
| Another effort | Both | 3,000 | 600 | 0 | 25% less |
| The time at the start of the system prompt, one more tool, another model, 6 minutes later, or both at the same moment | System prompt | 0 | 3,000 | 600 | **21% more** |
| The same five changes | Last message, or both | 0 | 3,600 | 0 | **25% more** |
| Anything | None | 0 | 0 | all | the same |

The rows for another effort depend on the model. On some models, tools and system prompt are written again too.
'''}

TURNS = []
