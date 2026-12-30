"""Interview questions, quiz and Markdown version of the diagram for module E4."""
TITLE = "Evals and release"
LEAD = "Measure whether a prompt or a model got better, release it in small steps, and take it back with one command."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "What is an eval, and how does it differ from a unit test?",
  "A unit test calls my code and expects one exact result. An eval asks a model many questions and measures the share of good answers, because the output varies and is never always right. I need three things: a golden set with inputs and the right answers from a person, a way to mark each answer, and a limit. For labels, a program compares. For free text, I need a rubric and perhaps a second model as a judge. I still write unit tests for everything around the model, such as parsing and retries. The eval runs when a prompt, a model or a setting changes, and it also runs on a schedule.",
  "Where do you get the first test cases?", "I take about 50 realistic cases, above all real mistakes from support, and I redact them. After that, each new mistake in production adds one.",
  "\"I try some questions in the chat window and see if it looks good.\"", "Nobody can repeat it, nothing is counted, and people remember the good answers."),
 ("Basic", "What belongs to a prompt version?",
  "Everything that can change the answer: the text, the model, the effort or similar settings, and the output schema, because the model reads the field names and descriptions. If the agent has tools, their definitions belong to it too. I compute a fingerprint, which is a short hash of all of it, and I log the version and the fingerprint with each answer. A released version is never edited. I add a new one, and CI compares the fingerprints with a lock file. So when a customer complains, I know exactly which prompt has answered, and the old version is still there if I need to go back.",
  "Why isn't the Git commit enough?", "It changes with every line of code and tells me nothing about the prompt. And one deployment can serve two versions at the same time during a rollout.",
  "\"We keep the prompt in a file, and Git has the history.\"", "Git knows what was in the file. It does not know which version answered this customer, or with which model."),
 ("Basic", "What is the difference between a shadow run and a canary?",
  "In a shadow run, the new version gets the same real input as the old one, but nobody sees its answer. I compare both and learn how often they differ, what it costs and whether it fails on real data. There is no risk for the customer as long as the shadow only reads. In a canary, the new version really answers for a small group, for example one shop or 5% of the customers. Now I also see reactions, such as corrections by the support team. I do the eval first, then the shadow, then the canary, then all. At each stage, there is a clear reason to go back.",
  "What can go wrong with a shadow run?", "It can do things twice if it has tools that write, such as refunds. It can use up the rate limit or the budget of the real tickets. So it only reads, has its own budget, and its errors are caught.",
  "\"A canary is a small shadow.\"", "In a canary, customers get the answers. That is the whole difference in risk."),
 ("Intermediate", "Your eval says 92% overall. Can you release?",
  "Not on this number alone. First I split it by language, category and customer group, and I look at the lowest part. 92% overall can mean 100% in English and 67% in Bengali. Second, I look at harmful errors separately: how many tickets that needed a person did not reach one? Third, I ask how many cases there are. With 60 tickets, 92% probably means something between 82% and 96%. Then I compare with the version in production on the same tickets. If no slice falls below its limit, no harmful error is new and the cost is fine, I release to a small group first.",
  "A slice has only five tickets. What do you do with it?", "I show it, but I don't let it block, because one ticket is 20%. And I collect more tickets for this slice before the next release.",
  "\"Yes, 92% is above our 90% limit.\"", "The average hides the group that suffers. The customers in this group will find it before you do."),
 ("Intermediate", "How do you use an LLM as a judge, and when do you trust it?",
  "I use it only where code cannot compare, for example for free text. I write a rubric with checkable rules, such as: it is bad if it names an amount that is not in the facts. I ask for a fixed verdict with the option unknown, and I use another model than the one that wrote the text. Before I trust it, I measure it. People mark some dozens of replies, the judge marks the same ones without seeing their marks, and I compare. I look at Cohen's kappa, because simple agreement is misleading when most replies are good. And I count how many of the bad replies it has found. I repeat this when the judge's prompt or model changes.",
  "Agreement is 90%, kappa is 0.1. What does that mean?", "Most replies belong to one class, and the judge almost always says this class. It agrees often and knows little. I add more bad examples to the check and make the rubric more concrete.",
  "\"We ask the strongest model for a score from 1 to 10.\"", "Nobody knows what a 7 means, and nobody has checked whether it matches the opinion of a person."),
 ("Intermediate", "When do you route requests to a smaller model?",
  "When an eval shows that it is good enough for a part of the traffic that I can recognize before the call. I start with plain rules, for example English, short, no attachment. The rule must not use something that only the model finds out, such as the category. Then I evaluate the combination of rule and both models, and not only each model. I compare the cost of a right answer and add what a wrong one costs in human time. Often the model is the small part of the bill, and then saving tokens at the price of more mistakes is a bad deal. If it pays off, I release it like any other version.",
  "Why not let a small model decide where each request goes?", "It can work, but the router then adds a call, a delay and mistakes of its own, and it needs its own eval. I begin with rules and change only if they leave a lot of money on the table.",
  "\"Haiku is twenty times cheaper, so we send everything there.\"", "It looks only at the price of tokens. Nobody has measured who corrects the additional mistakes."),
 ("Scenario", "On 50 examples, you went from 90% to 94%. Do you ship?",
  "Not on this number alone. 90% of 50 is 45, and 94% is 47. The difference is two tickets, and it can be chance. I look at the tickets that changed. If four changed, three for the better and one for the worse, fair coins would give a result like this in more than 60% of all cases. I also read the one that got worse. If it is a customer in danger who no longer reaches a person, I don't ship, whatever the average says. Then I run each version several times, because the answers vary, and I make the set larger, above all with cases like the ones that I tried to fix. If the lead stays, no slice falls and nothing harmful is new, I start with a shadow run and one customer.",
  "Your boss wants it live today. What do you offer?", "A shadow run today, which has no risk for customers. If it looks good, one shop tomorrow, with a rollback that takes seconds. I say clearly that the improvement is not proven yet.",
  "\"Yes, four percent is a clear improvement.\"", "It is two tickets. The answer ignores chance and does not ask which tickets got worse."),
 ("Scenario", "Two hours after a release, support reports strange labels in Bengali tickets. What do you do?",
  "First I roll back, because it takes one command and the old version is known. I don't search for the cause while customers are affected. Then I check that the new tickets really carry the old version and its fingerprint in the log. With the same log, I find all tickets that the bad version has labelled, and I have them labelled again or checked, first those in which somebody may need help. Then I ask why the eval didn't stop it. Perhaps there were too few Bengali tickets, or the gate looked only at the average. The wrong tickets go into the golden set, redacted and with labels from a person who reads Bengali. The next version has to pass them, and it starts in a shadow run.",
  "The rollback doesn't help. What now?", "Then the prompt wasn't the cause, or not the only one. I look at the model that has really answered, since a fallback may be active, and at other changes from the same time, such as redaction or the data that comes in.",
  "\"I fix the prompt quickly and deploy again.\"", "It is a second untested change during an incident. Customers are affected until the guess is right."),
]

QUIZ = [
 ("Your golden set has 24 English and 3 Bengali tickets. All English ones are right, and one Bengali one is wrong. What do you know about Bengali?",
  ["The quality is exactly 67%", "Bengali is as good as English", "Very little, because 3 tickets are too few", "The model does not know Bengali"], 2,
  "2 of 3 probably means something between 21% and 94%. You need more Bengali tickets."),
 ("Which example may you put into the prompt?",
  ["The hardest ticket of the golden set", "A new ticket that is in no test set", "Any ticket that the model gets wrong in the eval", "A ticket of the golden set with one other word"], 1,
  "If the model has read the test ticket with its answer, the score says nothing about new tickets."),
 ("Three tickets got better and one got worse. How often would chance alone give a result at least as uneven?",
  ["In about 62% of all cases", "In about 5%", "In about 25%", "Never"], 0,
  "Four fair coins show 3 to 1, 1 to 3, 4 to 0 or 0 to 4 in 10 of 16 cases."),
 ("During an eval, the API answers with 529 for every request. What is the right result?",
  ["0%", "The score of the last eval", "Passed, because nothing was wrong", "No result, and an exit code of its own"], 3,
  "You have not measured the prompt. 0% would send the team to the wrong place, and \"passed\" would be a lie."),
 ("A judge agrees with people in 95% of the cases. 95% of all replies are good. What do you check?",
  ["Nothing, 95% is excellent", "How many of the bad replies it has found", "Whether the judge is polite", "Whether it is the same model that wrote the replies"], 1,
  "A judge that always says \"good\" reaches 95% too. Kappa and the found bad cases show the difference."),
 ("You change the description of a field in the output schema and leave the text of the prompt alone. What is it?",
  ["A new version", "The same version", "A bug fix without a number", "A question for the legal team"], 0,
  "Claude reads the schema. Another description can change all answers, and the fingerprint changes too."),
 ("Why is the name of the candidate part of the hash that chooses the shops?",
  ["To make the hash longer", "Because the database needs it", "To hide the shops", "So that other shops go first with the next candidate"], 3,
  "Without it, the same shops would be the first for each new version, with all its mistakes."),
 ("You have two customers and set the canary to 10 percent. What probably happens?",
  ["Each customer gets 10% new answers", "One customer gets it", "Nobody gets it", "Both get it"], 2,
  "Each customer has a number from 0 to 99, and only 0 to 9 are chosen. In our project, the numbers are 80 and 22. Name the customer instead."),
 ("What must a rollback need?",
  ["One command, without an eval or a deployment", "A new eval of the old version", "The approval of all shops", "A corrected new version"], 0,
  "The old version was in use yesterday. During an incident, every additional step costs time."),
 ("A small model costs $0.0001 for a right answer, and the large one $0.0023. It makes 7 more mistakes in 60 tickets, and each one costs a colleague $0.40. What is cheaper?",
  ["The small model, 23 times", "Both cost the same", "The large model", "You cannot know, because tokens are missing"], 2,
  "7 mistakes cost $2.80. The large model costs about $0.12 more for these 60 tickets."),
]

MD_DIAGRAMS = {"slices": '''```mermaid
flowchart TD
    A[Answers of the new version] --> B{Average at least 90%?}
    B -- no --> X[Blocked]
    B -- yes --> C{Does the gate check each language?}
    C -- no --> R1[Released. A weak language stays hidden]
    C -- yes --> D{At least 10 tickets in this language?}
    D -- no --> R2[Not checked. Collect more tickets]
    D -- yes --> E{At least 80% in this language?}
    E -- no --> X
    E -- yes --> R3[Released]
```

The set has 60 English, 20 Hindi and 20 Hinglish tickets, and a number of Bengali ones that you choose. v1 is weak in Bengali, v2 is good everywhere, and v3 is a small model that is weak in Hinglish and Bengali. All scores are invented. The table shows the average and what the gate does:

| Version | Bengali tickets | Bengali right, probably | Average | Gate looks only at the average | Gate also looks at each language |
|---|---|---|---|---|---|
| v1 | 3 | 2, 21% to 94% | 94% | **released, a mistake** | **released, a mistake**: 3 tickets are too few |
| v1 | 12 | 8, 39% to 86% | 92% | **released, a mistake** | blocked because of Bengali |
| v1 | 60 | 40, 54% to 77% | 84% | blocked | blocked |
| v2 | 3, 12 or 60 | 3, 11 or 55 | 94% to 96% | released, right | released, right |
| v3 | 3 | 2, 21% to 94% | 90% | **released, a mistake** | blocked because of Hinglish |
| v3 | 12 or 60 | 6 or 30 | 87% or 76% | blocked | blocked |'''}

TURNS = []
