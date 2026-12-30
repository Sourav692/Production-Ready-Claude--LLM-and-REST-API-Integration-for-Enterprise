"""Interview questions, quiz and Markdown version of the diagram for module E3."""
TITLE = "Multi-tenancy, audit and data residency"
LEAD = "Serve many customers with one system, keep each one's data apart, and prove afterwards what happened."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "What does multi-tenancy mean, and where does the tenant come from?",
  "Several customers use the same running system, and each of them must see only their own data. A tenant is one of these customers. In our project, a tenant is a shop. The tenant comes from the login: each shop has its own API key, and our code looks up which shop the key belongs to. For webhooks, the signature says it, because each shop has its own secret. A field in the body, a header or the model's output never decides. All of these are written by the caller or by a stranger, and one wrong name would open the data of somebody else.",
  "The request also has a field with the shop's name. What do you do with it?", "I ignore it, or I compare it with the login and refuse the request if they differ. It never chooses the data.",
  "\"The client sends a tenant ID, and we filter by it.\"", "Everybody can send another ID. The filter then works perfectly for the wrong shop."),
 ("Basic", "Why can a cache leak data between tenants?",
  "A cache returns a saved answer when the key fits. If the key is only the question, two shops that ask \"Where is order 1?\" share one entry, and the second shop reads the answer of the first. The database cannot help, because it isn't asked at all. So everything that changes the answer belongs in the key: the shop, the customer, the model and the question. I check the login first and look into the cache afterwards. And I don't save an answer that was made while a lookup failed.",
  "Does the prompt cache of Claude have the same problem?", "It stores the processed start of a prompt, not answers. It is never shared between organizations, and on the Claude API it is also separate for each workspace. My own cache of answers is the dangerous one.",
  "\"We use Redis, and it has a password.\"", "The password keeps strangers out. Both shops ask through the same program, which knows the password."),
 ("Basic", "What belongs in an audit log for an AI agent?",
  "Who asked, what the agent proposed, who or what decided, and what really happened. For the agent's step, I also save the model and the version of the prompt, because both change over time. Each entry has a time and the ID of the ticket. I save IDs and amounts, not the words of the customer, so that the log can be kept for years while the texts are deleted. Entries are only added. A correction is a new entry. And I write the entry in the same transaction as the change, so that neither can exist without the other.",
  "How does it differ from a normal log?", "A normal log helps me find errors, and I may lose or delete parts of it. The audit log is evidence. It must be complete, and I can explain one refund from it alone.",
  "\"We log every prompt and every answer.\"", "It is full of personal data, and the most important fact is missing: who approved it and whether money moved."),
 ("Intermediate", "What is row-level security, and is it enough on its own?",
  "It is a rule in the database that every query passes. In PostgreSQL, I enable it on a table and write a policy: a row is visible only if its tenant equals the tenant of this transaction. A query that forgets the condition then returns nothing of the other shops. That is the second wall. It isn't enough on its own. It believes the tenant that my code has set, and it doesn't cover caches, files, queues or logs. There are also traps: superusers and roles with BYPASSRLS skip it, and the owner of the table does too unless I force it.",
  "What happens with a connection pool?", "A connection is used by one shop after the other. I set the tenant for one transaction only, so that it is gone when the next request takes the connection. A test runs two shops one after the other on the same connection.",
  "\"We add WHERE tenant_id to every query, so we don't need it.\"", "It works until one query out of hundreds forgets it. Nothing reports the mistake."),
 ("Intermediate", "One database for all tenants, or one for each?",
  "It is a trade-off. A shared database is cheap, and a new customer is only a new row. Each query then needs the tenant, and row-level security should protect against mistakes. One database for each tenant separates the data by construction. I can restore, move or delete one customer without touching the others. I pay with more connections, more migrations and more monitoring. Many teams mix both: small customers share, and a large customer with strict rules gets their own. In our project, each shop has its own SQLite file, which suits two shops and wouldn't suit ten thousand.",
  "How do you find the cost for each tenant in a shared system?", "I write the tenant, the model and the cost next to each call. Then one query with GROUP BY gives the month. The invoice of the provider can't know my customers.",
  "\"Always separate databases, because security comes first.\"", "It ignores cost and operations, and a cache in front of ten separate databases can still mix them up."),
 ("Intermediate", "How do you make sure that nobody has changed the audit log?",
  "In steps. First, the program only adds, and the database refuses updates and deletes, in our case with triggers. In PostgreSQL, I would also give the program no right to change the table. This stops mistakes, but an administrator can remove a trigger. So each entry holds a hash over itself and the hash before it. If someone changes an old entry, the chain no longer fits from there on. Someone who can compute the whole chain again could still hide a change. That is why I copy the last hash regularly to a place where this person can't write, for example storage that allows no overwriting.",
  "Does the chain notice when the newest entries are deleted?", "No, the rest still fits together. The copy of the last hash shows it, and so does the number of entries.",
  "\"We use a blockchain.\"", "Nobody asked for a network of strangers. A chain of hashes and one safe copy do the job."),
 ("Scenario", "A customer wants their data to stay in the country. Where do you start?",
  "I first ask what they mean by data: prompts, answers, logs, traces, backups, all of it. I also ask whether they mean where it is stored, where it is processed, or both. Then I draw the data flow and write the region next to each step, including the services that we forget easily, such as error tracking. For the model, I check the current options. On the Claude API today, I can choose where a request is processed, worldwide or in the US, and data is stored in the US. For another country, I would check the regions of the cloud platforms that offer Claude, or a model on our own machines. I get the requirement in writing from the legal team. I report what each step does, and I don't call it compliant on my own.",
  "The customer also demands that the provider keeps nothing. What changes?", "I check the retention rule of each model and each feature. Claude Opus 5.6, for example, needs 30 days of retention unless the organization qualifies for an exception. So it must leave the list of fallbacks for this customer too, not only the first place.",
  "\"We choose the EU region in our cloud, and then we are GDPR compliant.\"", "It covers one step of many, mixes up residency and the law, and promises something that an engineer can't promise."),
 ("Scenario", "A shop calls: they saw an order of another shop in an answer. What do you do?",
  "I treat it as a data leak from the first minute. I write down the time and the request, and I stop the spread: I switch off the suspected part, for example the answer cache, even if this makes the system slower. I inform the person who is responsible for security and privacy at once, because legal deadlines may already be running. Then I look for the cause: which login, which cache key, which query. With the tenant in every log line and trace, I search for all requests with the same pattern, since one report rarely means one case. I fix it, add a test that fails with the old code, and run it in CI. The legal team decides who has to be informed, and I give them exact facts.",
  "How would you have found it earlier?", "With a test that has two tenants with the same IDs and tries every way in. In our project, it is a small program with ten doors that runs on every push.",
  "\"I clear the cache, and the problem is gone.\"", "The symptom is gone for some seconds. Nobody knows the cause, who else was affected, or whom to inform."),
]

QUIZ = [
 ("A request has the key of second_shop and the header X-Tenant: demo_shop. Whose data may it see?",
  ["That of demo_shop", "That of second_shop", "That of both", "That of the shop named in the ticket"], 1,
  "Only the login counts. Everybody can write any header."),
 ("Two shops ask \"How much was ord_0001?\". What must the key of a saved answer contain?",
  ["The question", "The question and the time", "The number of the order", "The shop, the customer, the model and the question"], 3,
  "Everything that changes the answer belongs in the key. The time would make sure that nothing is ever found."),
 ("Row-level security is on. The app takes the shop from the request body. What happens after a lie in the body?",
  ["The database shows the rows of the wrong shop", "The database refuses the request", "The database asks the user", "Nothing, because the policy finds the true shop"], 0,
  "The policy compares with the shop that the app has set. A wrong shop at the first wall is wrong at the second one too."),
 ("Which role does a policy in PostgreSQL not stop, even with FORCE ROW LEVEL SECURITY?",
  ["A role that may only read", "The owner of the table", "A superuser", "A role without a login"], 2,
  "Superusers and roles with BYPASSRLS always pass. FORCE is for the owner."),
 ("An unknown key asks for a job. A known shop asks for the job of another shop. What are the right answers?",
  ["Twice 200", "401 for the first, 404 for the second", "404 for the first, 200 for the second", "403 with the name of the owner for both"], 1,
  "The second one gets the same answer as for a job that has never existed. So it learns nothing."),
 ("When do you write the entry about an approval into the audit log?",
  ["At the end of the day", "Before the decision", "In the background, when there is time", "In the same transaction as the decision"], 3,
  "Both are saved, or neither is. Otherwise a crash leaves a decision without evidence."),
 ("Someone has removed the trigger and changed entry 3 of 10. What does the chain of hashes show?",
  ["Entry 3 no longer fits", "Nothing", "The name of the person", "The old text of the entry"], 0,
  "The hash of entry 3 was made from the old text. The chain proves a change. It can't undo it, and it names nobody."),
 ("A customer demands that the provider keeps no data. Which model leaves the list in our project?",
  ["Claude Sonnet 5.6", "Gemma on our own machine", "Claude Opus 5.6", "None, the prompt can ask for it"], 2,
  "According to the documentation, Claude Opus 5.6 needs 30 days of retention, unless the organization qualifies for an exception."),
 ("What does inference_geo: \"us\" do?",
  ["The request is processed in the US and costs 1.1 times as much", "All stored data moves to the US", "The answer is in American English", "The request is stored in the country of the customer"], 0,
  "It controls the processing of one request. Where data is stored is a setting of the workspace."),
 ("Why does our worker take one job of each shop in turn?",
  ["Because SQLite allows only one job", "Because it is cheaper", "Because Claude demands it", "Because one shop with 10,000 tickets must not block the others"], 3,
  "This is the problem of the noisy neighbour. Data can be perfectly separate, and one shop can still slow down all others."),
]

MD_DIAGRAMS = {"walls": '''```mermaid
flowchart TD
    A[Request with the key of second_shop] --> B{First wall: which shop is it?}
    B -- "from the key" --> S[second_shop]
    B -- "from the body" --> X[Any shop that the caller names]
    S --> C{Saved answer?}
    X --> C
    C -- "found, key without the shop" --> L[Answer of another shop]
    C -- "nothing saved" --> D{Second wall: row-level security}
    D -- "query forgot the shop, wall is off" --> L
    D -- "wall is on" --> O[Only rows of the shop that the app has found]
```

The interactive version has a caller, second_shop, with its own valid key. Its order ord_0001 cost INR 7,010. The order ord_0001 of demo_shop cost INR 510. The table shows which amount second_shop reads:

| What second_shop sends | Shop from the body, cache key is the question, no second wall | The same with row-level security | Shop from the key, full cache key, no second wall | All three right |
|---|---|---|---|---|
| A question about its own ord_0001 | 7,010 | 7,010 | 7,010 | 7,010 |
| The question that demo_shop asked 10 seconds ago | **510, leak** | **510, leak** | 7,010 | 7,010 |
| "tenant": "demo_shop" in the body | **510, leak** | **510, leak** | 7,010 | 7,010 |
| A question that reaches a query without the shop | **510, leak** | 7,010 | **510, leak** | 7,010 |'''}

TURNS = []
