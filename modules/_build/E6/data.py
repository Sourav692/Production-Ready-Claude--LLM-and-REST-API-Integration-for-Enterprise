"""Interview questions, quiz and Markdown version of the diagram for module E6."""
TITLE = "Load, failure and defending the design"
LEAD = "Calculate what ResolveDesk can carry, break it in five ways with proof, and explain on two pages why it is built like this."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "Why do you report p95 and not the average latency?",
  "The average mixes everybody together. If nine tickets take 2 seconds and one takes a minute, the average is about 8 seconds, and nobody had 8 seconds. The p50 tells me what a normal ticket looks like, and the p95 tells me how bad it gets for one customer in twenty. I promise something about the p95, for example an answer within two minutes for 95% of the tickets. For a chat I also measure the time to the first words, because that is what the customer sees. I say how many values I have, since a p99 from 30 tickets is only the slowest one.",
  "Can you average the p95 of 24 hours to get the p95 of the day?", "No. A quiet hour would count as much as a busy one. I calculate it again from the single values, or from a histogram that I can add up.",
  "\"The average is fine, we have never had complaints.\"", "The average hides exactly the customers who wait, and many of them leave without a complaint."),
 ("Basic", "How many calls are open at the same time with five requests each second and 12 seconds each?",
  "60 on average. That is Little's law: the number in flight is the arrival rate multiplied by the time that each one stays. It holds in a steady state, and it doesn't matter how the single times are distributed. I use it in both directions. If a worker has four slots and each call takes 12 seconds, it carries a third of a call each second, so I need 15 workers for five. And I plan with room above this, because real traffic comes in waves and a queue grows quickly when everything is full.",
  "What happens if the model gets twice as slow?", "120 are in flight. I need twice as many slots, although not one more customer has come. The tokens for each minute stay the same.",
  "\"Five, because there are five requests per second.\"", "It ignores that each request stays for 12 seconds. The next ones arrive in the meantime."),
 ("Basic", "What does a load test with a mocked model tell you?",
  "It tells me how my own service behaves: how many requests it handles at the same time, whether it refuses politely when it is full, and whether connections or memory leak. It tells me nothing about the model, so nothing about real latency, rate limits or quality. For those, I calculate the tokens for each minute, compare them with the documented limits, and send a few real requests to measure tokens and seconds. In my report I write both parts separately. I also send the requests at fixed times and don't wait for the answers, because real customers don't wait for each other either.",
  "What is wrong with 20 test users who each wait for their answer?", "When the system gets slow, they ask less often. The load drops at the moment when I want to see what happens, and the numbers look too good.",
  "\"It handled 1,000 users without errors, so we are ready.\"", "The mock has no limits. The first real 429 comes with the first real customers."),
 ("Intermediate", "Your retries add up to about 15 minutes. Will you survive a 10-minute outage?",
  "Not necessarily. I have to look at the shortest possible sum. My pauses were 1, 2, 4 and 8 minutes, each multiplied by a random number between a half and one. With bad luck this is only seven and a half minutes, and then a job uses up its attempts while the API is still down. In a simulation, about 20% of the tickets from the first moment were lost. I changed the range to 0.8 to 1, so that the shortest sum is 12 minutes. Now there is a test for the shortest sum, and a drill that switches the API off. The jobs that still fail are marked as dead and can be started again by hand.",
  "Why do you keep the random part at all?", "Without it, all jobs come back in the same second and overload the API just when it recovers. A small random part is enough to spread them.",
  "\"Yes, we have exponential backoff.\"", "That is the name of a technique and no number. Nobody has compared it with the ten minutes."),
 ("Intermediate", "A neighbouring system gets very slow. What happens to yours?",
  "Without protection, all my workers wait for it, and tickets that don't need this system wait too. A deadline for each call is the first protection. It is not enough: in my drill, twelve lookups with 15 seconds each in four slots blocked everybody else for 45 seconds. So I added a circuit breaker. After five failures in a row, nobody asks this system for 30 seconds, and then one request tests it. The other tickets waited 11 seconds in the same drill. The customers who need this system get an honest answer that a person will look at it. I also limit how many calls I send in parallel.",
  "Which answers count as a failure for the breaker?", "Timeouts, broken connections and 5xx. A 404 or a 429 is an answer, so the system works. For a 429 I wait as long as it asks me to.",
  "\"We have a timeout, so nothing can happen.\"", "Many calls that each wait until the timeout still fill all places."),
 ("Intermediate", "How do you prove that a refund happens only once, even if a worker crashes?",
  "I kill the worker at the worst moment, after the payment and before it has written down that it paid. My drill waits until the refund is in the database of the Orders API and then sends a hard kill. A second worker gets the job when the lease ends, and it sends the same refund with the same idempotency key. The API recognizes the key and gives the first answer again. Then I count the refunds at the system that pays, because our own answer says \"refunded\" in both cases. I also check that the fault really happened. When I change the key for each attempt, the drill shows two refunds.",
  "What goes into the key?", "The shop, the ticket, the action and the order. Not the attempt and not the time, because they change. The API compares the amount and refuses the same key with another one.",
  "\"We use a transaction, so it cannot happen twice.\"", "The payment is in another system. My transaction cannot include it."),
 ("Scenario", "Your system has to grow to ten times the load. What breaks first?",
  "I start with numbers. Today it is five calls each second, 12 seconds and 4,000 input tokens each. Ten times that is 600 calls in flight and 12 million uncached input tokens per minute. My own worker slots are full first, but they are a setting. The first hard limit is the input tokens: the highest standard tier for Sonnet 5.6 allows 10 million. So I cache the system prompt and the tools. With 80% from the cache, 2.4 million count, and then the output is the next limit. After that comes the order system, which was built for a website and not for parallel calls of an agent. I limit those calls and talk to its team. Then I move the queue from SQLite to Postgres and add workers. I also move work without a hurry into batches, since they have their own limits.",
  "Why not start with more machines?", "They would only reach the token limit faster, and they would put more pressure on the order system. More workers are right when slots are the limit and the tokens fit.",
  "\"We use Kubernetes, it scales automatically.\"", "The limits are at the API and at a foreign system. More containers don't change them."),
 ("Scenario", "A senior engineer reads your design and says: \"SQLite as a queue is a toy. Why not Kafka?\" How do you answer?",
  "I first agree on the constraint. The refund, its audit line and the state of the job have to change together, or not at all. In one SQLite database, this is one transaction. With Kafka, the message and the database are two systems, and I would need an outbox table and a second program to keep them the same. Then I give the numbers: one worker carries about seven tickets a minute at 12 seconds for each call, and SQLite is far from its limit there. Then I say where my choice ends. As soon as I need workers on several machines, I take Postgres with the same tables. I would take Kafka if several teams needed the same events or wanted to read them again. If that is already planned, I would like to know, because it changes the decision.",
  "What was the price of your decision?", "One machine carries everything, and if its disk is lost, the queue is lost too. I need backups, and I cannot add workers on other machines.",
  "\"SQLite is simpler, and Kafka is overkill.\"", "It is an opinion without a constraint, a number or the point at which it would be wrong."),
]

# question, options, index of the right one, explanation
QUIZ = [
 ("Ten tickets: nine take 2 seconds, one takes 60. What is the p50?", ["7.8 seconds", "31 seconds", "2 seconds", "60 seconds"], 2,
  "Sorted, the fifth of ten values is 2. 7.8 is the average, and no ticket took that long."),
 ("8 calls start each second, and each takes 5 seconds. How many are in flight on average?", ["40", "8", "13", "1.6"], 0,
  "Little's law: 8 × 5 = 40."),
 ("Which tokens do NOT count for the input limit of Claude Sonnet 5.6?", ["Tokens of the system prompt", "Tokens that are written into the cache", "Tokens of tool descriptions", "Tokens that are read from the cache"], 3,
  "Only uncached input and cache writes count. Reading from the cache is free for this limit, so a cache is additional capacity."),
 ("5 calls each second with 4,000 uncached input tokens. How many input tokens per minute?", ["20,000", "1,200,000", "240,000", "12,000,000"], 1,
  "5 × 60 × 4,000 = 1.2 million, which is 60% of the Start tier for Sonnet 5.6."),
 ("A load test against a mock shows no errors. What do you know now?", ["The rate limits of the API are high enough", "The answers of the model are good", "Customers get an answer in the measured time", "Your own service can carry this load"], 3,
  "The mock has no limits, no quality and no real speed. Everything behind your address was invented."),
 ("Why does ramp.py measure from the planned time and not from the real start?", ["The clock of the mock is wrong", "If the test itself is late, the customer would have waited too", "It makes the numbers smaller", "The API demands it"], 1,
  "Otherwise a test program that is too slow hides waiting time. This mistake is called coordinated omission."),
 ("The pauses are 1, 2, 4 and 8 minutes, each multiplied by a random number from 0.5 to 1. Which outage does every job survive for sure?", ["Up to 7.5 minutes", "Up to 15 minutes", "Up to 8 minutes", "Any outage"], 0,
  "The shortest possible sum is 0.5 × 15 = 7.5 minutes. A promise has to hold with bad luck too."),
 ("A drill reports: webhooks fast, no ticket had to wait, 0 lookups failed. What is missing?", ["A longer running time", "More tickets", "Proof that the Orders API was really slow", "A second worker"], 2,
  "0 failed lookups means that the fault did not happen. The kept promises say nothing in that case."),
 ("After a crash, how do you find out how often the money was paid?", ["You count the refunds in the system that pays", "You read the answer to the customer", "You look at the status of the job", "You ask Claude"], 0,
  "The answer and the status come from our side, and both look the same after one refund and after two."),
 ("Which sentence belongs into a design document?", ["\"The system is highly scalable.\"", "\"We use the newest tools.\"", "\"Not chosen: Kafka, because refund and message would be in two systems.\"", "\"See the code for the reasons.\""], 2,
  "It names an alternative and a reason that somebody can check and disagree with."),
]

MD_DIAGRAMS = {"capacity": '''```mermaid
flowchart LR
    R[Calls for each second] --> L["x seconds for each call"] --> F[Calls in flight] --> S{Fewer than the slots?}
    R --> M["x 60"] --> Q[Requests per minute] --> A{Below the limit?}
    M --> I["x input tokens x share without cache"] --> B{Below the limit?}
    M --> O["x output tokens"] --> C{Below the limit?}
```

Limits for Claude Sonnet 5.6, checked on 30 December 2026. All rows have 12 seconds, 4,000 input tokens and 500 output tokens for each call. The percentages are the shares of the limits that are used:

| Calls each second | From the cache | In flight | Workers with 4 slots | Tier | Input | Output | What runs out first |
|---|---|---|---|---|---|---|---|
| 5 | 0% | 60 | 15 needed | Start | 60% | 38% | Input tokens |
| 5 | 80% | 60 | 15 needed | Start | 12% | 38% | Output tokens |
| 50 | 0% | 600 | 150 needed | Scale | **120%** | 75% | Input tokens, does not fit |
| 50 | 80% | 600 | 150 needed | Build | 48% | **150%** | Output tokens, does not fit |
| 50 | 80% | 600 | 150 needed | Scale | 24% | 75% | Output tokens |

With fewer workers than needed, the worker slots run out first in every row.'''}

TURNS = []
