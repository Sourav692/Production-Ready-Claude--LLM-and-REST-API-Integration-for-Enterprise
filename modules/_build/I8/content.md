## Overview {#overview}

Many companies still run on systems that are older than REST. In this module, the warehouse speaks SOAP, which means XML letters over HTTP. The bank has no API for us at all and sends a file every night. You connect both, and you teach the agent to say how old its information is. At the end, all parts of Level 2 run together as ResolveDesk v2.

| | |
|---|---|
| **You will be able to** | Read and write a SOAP message safely. Tell a wrong question from a broken server, although both have the status 500. Import a file completely or not at all. Set bad rows aside. Give Claude old data together with its date. Run the whole of ResolveDesk v2 and explain it in an interview. |
| **Before you start** | Modules F1 to F6 and I1 to I7. You need tools (I1), retries (I2), the queue and the worker (I4), traces (I6) and adapters (I7). |
| **Time** | About 6 hours: 1.5 hours for the lessons, 2 hours for the lab, 30 minutes for the challenge, 1 hour for the project, 1 hour for the interview questions, quiz and mock interview. |
| **Cost** | Nothing. The lab runs against mocks. One optional step calls the real API. |
| **ResolveDesk milestone** | Two new tools, `get_stock` and `get_payment`. The worker can now answer questions from every source. This completes v2. |

Words used throughout:

- **Legacy system:** an old system that the company still needs every day.
- **SOAP:** a protocol for calling operations with XML messages. SOAP 1.1 is from the year 2000.
- **Envelope:** the outer XML element of each SOAP message. Inside is the `Body`.
- **WSDL:** a file that describes all operations and types of a SOAP service.
- **Fault:** the error message inside a SOAP envelope.
- **SKU:** the number of a product in the warehouse, such as `SKU-1`.
- **DTD:** a part at the top of an XML document that can define abbreviations, called entities.
- **CSV:** a text file with one row for each line and commas between the fields.
- **SFTP:** file transfer over SSH.
- **Marker:** a small second file that says "the first one is finished".
- **Transaction:** a group of changes in a database. Either all of them happen or none.

## The problem {#problem}

This is an invented incident. You will reproduce its parts in the lab.

A shop adds two old systems to its support agent. The warehouse gets a tool, and the payment file of the bank is loaded every night at 2:00.

In the first week, a customer types `SKU-9` instead of `SKU-19`. The warehouse answers with status `500`. The program waits, tries again, waits and tries again. Then the agent says: "Our warehouse system is not available." The warehouse was working the whole time.

On a Thursday night, the line to the bank is slow. At 2:00, the file has arrived up to the middle of the alphabet. The import reads what is there and reports success. When the rest arrives, the job is over. On Friday morning, the agent tells 340 customers: "As of today, we have no payment from you." Many had paid on Wednesday.

Somebody starts the import again. The program finds its note that this file was loaded, and does nothing.

| What happened | Missing idea | Lesson |
|---|---|---|
| Nobody knew how to ask the warehouse safely | A letter with a fixed form | 1 |
| A wrong product number looked like a broken system | Read the fault before the status | 2 |
| Half a file was loaded as a whole one | A file is finished when somebody says so | 3 |
| The second import did nothing | Rows and note belong into one transaction | 4 |
| "As of today" was not true | Old data needs its date | 5 |

## Lesson 1. SOAP: a letter in an envelope {#lesson-1}

### The idea

With REST, the address names the thing, and the method says what to do: `GET /stock/SKU-1`. SOAP has one address for everything, usually only `POST`, and the question is inside the message:

```xml title="The question, with line breaks added"
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">
  <s:Body>
    <GetStock xmlns="http://example.com/warehouse">
      <Sku>SKU-1</Sku>
    </GetStock>
  </s:Body>
</s:Envelope>
```

The answer has the same form, with `GetStockResponse` in the body. The header `SOAPAction` names the operation a second time. In [SOAP 1.1](https://www.w3.org/TR/2000/NOTE-SOAP-20000508/), a client must send it, and the content type is `text/xml`.

`xmlns` gives a **namespace**. It is a long unique name that belongs to each tag, so that the `Body` of SOAP is never confused with a `Body` of the warehouse. The prefix `s:` is only a short form. The other side may use `soap:` or `e:` for the same namespace. Compare the full name and never the prefix.

**Think of registered mail at an authority.** There is one letter box for all departments. The form number is on the envelope and on the form inside. If you leave out a box on the form, you get the whole letter back.

### Step by step

1. **Look at the WSDL.** It lists the operations with their fields. Many services show it when you add `?wsdl` to the address.
2. **Check the value.** A SKU is `SKU-` with one to six digits. Refuse everything else before you ask.
3. **Escape each value.** `<` becomes `&lt;`. Otherwise, a value can add tags of its own.
4. **Send the envelope** with `POST`, a time limit and the login.
5. **Read the answer with a strict parser.** Refuse a DTD.
6. **Check what you got.** Is it `GetStockResponse`? Is it about our SKU? Is the quantity a whole number?

```mermaid
flowchart TD
  A["A SKU arrives"] --> B{"SKU- and one to six digits?"}
  B -->|yes| C["Escape it and put it into the envelope"]
  B -->|no| X["Refuse it before you ask"]
  C --> D["POST with a time limit and the login"]
  D --> E{"Safe XML, without a DTD?"}
  E -->|yes| F{"Our operation, our SKU, a whole number?"}
  E -->|no| Y["Refuse it"]
  F -->|yes| G["Use the quantity"]
  F -->|no| Z["Refuse it"]
```

### Worked example

| Input | What our code does | Result |
|---|---|---|
| `SKU-1` | Sends the letter above | `7` |
| `1</Sku><Admin>yes</Admin><Sku>` | Has no form of a SKU | Refused, nothing is sent |
| The same text in a field with free text | `escape` turns each `<` into `&lt;` | One field with a strange value, and no new tag |
| An answer with `<Quantity></Quantity>` | An empty text is no number | An error, and not `0` |

The last row matters for the customer. An empty field that turns into `0` means "sold out", and nobody would notice the mistake.

### Why a strict parser?

A DTD can define an entity, for example `&seven;` for the text `7`. A few entities that contain each other can grow to gigabytes, an attack called "billion laughs". SOAP does not need any of this. The specification says that a message [must not contain a DTD](https://www.w3.org/TR/2000/NOTE-SOAP-20000508/).

Python's own parser uses the library Expat. According to the [Python documentation](https://docs.python.org/3/library/xml.html), it does not open local files or addresses by default, and versions of Expat before 2.7.2 may be open to attacks with growing entities. `defusedxml` does not depend on the version. With `forbid_dtd=True`, it refuses each document that has a DTD.

### In production

- **Your own envelope or a library?** For one or two small operations, the code of this module is enough. For a large WSDL, [zeep](https://docs.python-zeep.org/en/master/) reads the types and builds the messages. It also knows WS-Security, the signatures and passwords in the header that banks like to use.
- **SOAP 1.2** has another namespace and the content type `application/soap+xml`. Ask which version the service speaks.
- **`defusedxml` is old.** The last stable release, 0.7.1, is from 2021. It is small and does what we need. Look once a year whether it still works with your Python version.
- **Keep the old names inside.** Claude sees `get_stock` and `in_stock`, and never an envelope.

### Check yourself

@@hide The answer has the prefix `soap:` today and `S:` tomorrow. Does the program break?
Not if you compare the namespace. `{http://schemas.xmlsoap.org/soap/envelope/}Body` stays the same with every prefix. A search for the text `<soap:Body>` breaks at once.
@@end

@@hide The SKU is checked with a pattern. Why do we still escape it?
The pattern belongs to this one field. The function `envelope` is used for every operation, and the next one may have a field with free text, such as a name. The protection has to be where the XML is written.
@@end

## Lesson 2. One status, two meanings {#lesson-2}

### The idea

In REST, `4xx` means "your question is wrong", and `5xx` means "we have a problem". Your retry code from I2 depends on this. SOAP 1.1 breaks the rule: the server [must send every fault with status 500](https://www.w3.org/TR/2000/NOTE-SOAP-20000508/). The difference is inside, in `faultcode`:

| `faultcode` | Meaning in the specification | What we do |
|---|---|---|
| `Client` | The message was wrong and should not be sent again without a change | Do not repeat. Explain it |
| `Server` | The processing failed, and it may succeed later | Repeat, if the operation only reads |
| `VersionMismatch`, `MustUnderstand` | The form of the message is wrong | Do not repeat. A developer has to look |

A code can have a second part after a dot, such as `Client.Authentication`. The first part decides.

**Think of a call to an office.** "You have the wrong number" and "All our lines are busy" both mean that you did not get an answer. You would call again only in the second case.

There is a second question before each repeat: **does the operation change something?** Every SOAP call is a `POST`, so the method cannot tell you. `GetStock` only reads. `ReserveStock` would take goods from the shelf, and after a timeout, nobody knows if it did.

### Step by step

1. **Read the body first,** before anybody looks at the status.
2. **Is there a `Fault`?** If its code is not `Server`, stop and raise an error with the reason.
3. **Everything else keeps the rules of I2.** A `500` with a `Server` fault, a `502` with a web page and a timeout are repeated, at most three attempts.
4. **Repeat only calls that read.** Each call in our code says so.
5. **Translate for Claude.** "There is no product SKU-9" is an answer for the customer. "I could not check it" is another one.

```mermaid
flowchart TD
  A["Read the body first"] --> B{"Is there a Fault?"}
  B -->|yes| C{"Is its code Server?"}
  B -->|no, and status 200| X["Use the answer"]
  B -->|no: 502, timeout| D
  C -->|yes| D{"A read, and attempts left?"}
  C -->|no| Y["Stop. Give the reason"]
  D -->|no| E["Say: I could not check it"]
  D -->|yes| Z["Ask once more"]
  Z --> A
```

### Worked example

Five answers, and what the customer hears:

| Answer of the warehouse | Requests | What Claude gets |
|---|---|---|
| `200`, quantity 7 | 1 | `{"in_stock": 7, "live": true}` |
| `500`, `Client`, detail `UnknownSku` | 1 | "There is no product SKU-9. Ask the customer to check the number." |
| `500`, `Client`, no detail | 1 | "This did not work because of a problem on our side" |
| `500`, `Server`, three times | 3 | The same |
| `200` with a web page | 1 | The same |

The third row is important. `Client` means that **our program** has asked wrongly. That is the customer's mistake only if we know the reason, and we know it from `detail`. For the text in `faultstring`, there is no fixed list, and it can contain names of internal machines. We do not use it.

The last row happens when a proxy or a login page stands in front of the service. The status is `200`, and the content is HTML.

### In production

- **SOAP 1.2 is different.** The codes are called `Sender` and `Receiver`, and over HTTP, [`Sender` has the status 400](https://www.w3.org/TR/soap12-part2/).
- **Some servers send `Server` for everything.** Ask for a list of their error codes, and decide by the `detail`. Until then, you lose some seconds with useless repeats. With a call that only reads, nothing breaks.
- **Log the reason and not the letter.** The letter can contain personal data.

### Check yourself

@@hide The warehouse answers `500` with `<faultcode>soap:Server</faultcode>` to `ReserveStock`. Do you repeat it?
No. The server had a problem, but perhaps after it had taken the goods. You need a way to ask whether the reservation exists, or a key that the server recognises. It is the same rule as for refunds in I2 and for SAP orders in I7.
@@end

@@hide Why does the tool not say "Unknown SKU" for each `Client` fault?
Because a mistake in our own program is also a `Client` fault, for example after a change in the WSDL. Then Claude would tell every customer that their product does not exist.
@@end

## Lesson 3. A file is finished when somebody says so {#lesson-3}

### The idea

A file on an SFTP server becomes visible with its first byte. A program that looks at this moment sees a short file, and nothing in it says "to be continued". CSV has no end sign. If the cut is between two lines, the half file is a perfect file with fewer rows.

So sender and receiver need an agreement. Two are common:

| Agreement | How it works | Watch out |
|---|---|---|
| **Marker** | Upload `payments.csv`, then `payments.csv.done` | The receiver must look for the marker first |
| **Final rename** | Upload `payments.csv.part`, then rename it | In [the SFTP version that OpenSSH uses](https://datatracker.ietf.org/doc/html/draft-ietf-secsh-filexfer-02), a rename fails if the target exists |

We use the marker, and it holds the **number of rows**. So it tells us two things: the upload has ended, and how much should be there.

**Think of a move to a new flat.** The first box in the hall does not mean that the van is empty. You wait until the driver says "that was all, 42 boxes", and then you count them.

### Step by step

1. **Look for the marker.** If it is missing, do nothing. The next run looks again.
2. **Take the day from the name,** and refuse a day in the future.
3. **Decode strictly as UTF-8.** If that fails, stop. A guess turns `José` into `JosÃ©`, and nobody finds the customer again.
4. **Read with a CSV parser.** `"O'Brien, Sean"` is one field, and a field in quotes can even contain a line break.
5. **Compare the columns** with the agreement, in the same order.
6. **Compare the number of rows** with the marker.
7. **Check each row.** Bad ones go into a separate table, with their line and the reason.
8. **If more than a quarter is bad, refuse the whole file.** Then the format has changed, and the "good" rows are good by accident.

```mermaid
flowchart TD
  A["Look into the folder"] --> B{"Is the marker there?"}
  B -->|yes| C{"A valid day, and strict UTF-8?"}
  B -->|no| X["Do nothing. The next run looks again"]
  C -->|yes| D{"Columns and number of rows as agreed?"}
  C -->|no| Y["Stop"]
  D -->|yes| E["Check each row. Bad ones go into their own table"]
  D -->|no| Z["Refuse the file"]
  E --> F{"More than a quarter bad?"}
  F -->|no| G["Import the good rows"]
  F -->|yes| W["Refuse the whole file"]
```

### Worked example

```text title="payments_2026-12-28.csv"
order_id,customer_id,payer,amount_inr,status
ord_0001,cust_001,Asha Rao,510,received
ord_0001,cust_001,Asha Rao,510,received
ord_0002,cust_002,"O'Brien, Sean",520,received
ord_0003,cust_003,অনন্যা সেন,530,pending
ord_0004,cust_004,José Díaz,,received
ord_0021,cust_001,Asha Rao,710,returned
```

| Line | What we find | What we do |
|---|---|---|
| 2 and 3 | The same row twice | It counts once |
| 4 | A comma inside the quotes | One name. Load it |
| 5 | A Bengali name | Load it |
| 6 | No amount | Set aside: `amount_inr` |
| 7 | All right | Load it |

The result is `loaded 4, repeated 1, set aside 1`. If lines 2 and 3 had different amounts, the file would contradict itself. Then both rows are set aside, because we cannot know which one is right.

### Three traps in Python

- **`text.splitlines()`** also splits at characters such as `U+2028`, and it cuts a field with a line break in two. The [list is in the documentation](https://docs.python.org/3/library/stdtypes.html#str.splitlines). Give the reader `io.StringIO(text, newline="")` instead.
- **`int("1_000")`** is 1000, and [`int`](https://docs.python.org/3/library/functions.html#int) also takes spaces and digits from other scripts. Check the form with a pattern first.
- **`csv.DictReader`** does not complain about [short or long rows](https://docs.python.org/3/library/csv.html#csv.DictReader). Missing fields become `None`, and extra ones land under the key `None`.

### In production

- **SFTP** itself needs a few lines with a library such as asyncssh or paramiko. Check the key of the server, and give your account the right to read only.
- **The rejects contain personal data.** Decide who looks at them and when they are deleted.
- **An empty file with the marker `0` is valid.** A missing file is not. Set an alarm for it.

### Check yourself

@@hide A colleague suggests: "We wait until the size has not changed for five minutes." What do you think?
It is better than nothing, and it is a guess. An upload can hang for ten minutes and go on. If the partner cannot send a marker, combine the waiting time with a last line that holds the number of rows.
@@end

@@hide Every row has a wrong status since today, `RECEIVED` in capital letters. What does our import do, and why is this good?
All rows are bad, so the file is refused and not marked as seen. A person gets a message. After the bank or we have corrected the format, the same file can be loaded. If we had set aside each row and saved the checksum, today's data would be lost without an error.
@@end

## Lesson 4. All or nothing, and only once {#lesson-4}

### The idea

An import can die at any line: a restart, a full disk, a power cut. After that, somebody starts it again. Two things have to be true: **a dead import leaves nothing behind, and a second import changes nothing.**

For the second, we store a **checksum** of each loaded file. SHA-256 turns the name and the content into 64 characters. The same file gives the same characters, and one changed letter gives others.

For the first, we use a **transaction**. SQLite, like every relational database, [writes all changes of a transaction or none](https://www.sqlite.org/atomiccommit.html).

The important part is to put **both into the same transaction**. Suppose the checksum is saved first, on its own, and the program dies after half of the rows. The next run sees the checksum and skips the file. Half of the data is missing, and it stays like this.

**Think of a notary.** Money and house change hands in one appointment. Nobody pays today and hopes that the keys will come next week.

### Step by step

1. **Read and check the whole file** before the first write.
2. **Open a transaction.** In Python's `sqlite3`, this is `with db:`.
3. **Write the checksum, the good rows and the rejects.**
4. **Leave the block.** Python commits. With an exception, it rolls back. If the process is killed, SQLite removes the rest when the database is opened again.

### A file that comes too late

On Tuesday, Monday's file arrives after Tuesday's, because the bank has repeated an upload. Monday's row says `pending`, and Tuesday's says `received`. The later import must not win. The later **day** must win:

```sql title="The rule in the database"
ON CONFLICT (order_id) DO UPDATE SET ...
WHERE excluded.as_of >= payments.as_of
```

`excluded` is the row that we want to write. This `WHERE` is part of [SQLite's upsert](https://www.sqlite.org/lang_upsert.html). With `>=`, a corrected file for the same day can still replace the first one.

@@diagram import

Try all five situations with every rule switched on. Then switch off the rule that belongs to each one.

### Worked example

We kill an import with 5,000 rows in the middle:

| | One transaction | Each row for itself |
|---|---|---|
| In the database after the crash | 0 payments, 0 files | 2,500 payments, 1 file |
| Second try | `loaded 5000` | `seen before` |
| In the end | 5,000 payments | 2,500 payments, for ever |

You will see both columns in the lab.

### In production

- **Very large files:** load them into an empty side table first. Then move everything in one short transaction, so that readers never wait and never see half a file.
- **One import at a time.** Here, a second process fails, because the checksum is a primary key. With PostgreSQL, you would also take a lock.
- **Test the crash.** `kill` in the middle is a test that takes one second. An outage is the wrong time to find out.

### Check yourself

@@hide Why does the checksum include the name of the file?
On a quiet day, the bank may send exactly the same rows as yesterday. The content is the same, and the day is new. Without the name, the import would say "seen before", and the agent would call the data older than it is.
@@end

@@hide We use an upsert, so a second import writes the same values. Do we need the checksum at all?
The rows would be the same, that is right. But the rejects would be there twice, and an old file that somebody copies again would be checked and written again. With the checksum, "seen before" is one short query, and you have a list of all loaded files.
@@end

## Lesson 5. Say how old it is {#lesson-5}

### The idea

The stock is live: the warehouse has just counted. The payment is from last night. Both arrive at Claude as JSON, and both look equally true. If we say nothing, Claude has no way to know the difference, and will write "Your payment has not arrived" at noon about data from yesterday.

So the age has to be a **part of the data**:

```json title="What get_payment gives to Claude"
{"order_id": "ord_0001", "found": true, "status": "received", "amount_inr": 510,
 "as_of": "2026-12-28", "days_old": 1, "outdated": false}
```

**Think of milk.** The date is printed on the carton and not on a list in the office. Whoever has the carton in their hand can read it.

### Step by step

1. **Take the date from the file.** The day of the import is something else.
2. **Put `as_of` into each result,** also if nothing was found.
3. **Let the code decide what is too old.** `outdated` is true after more than two days. Claude should not have to calculate with dates.
4. **Say it in the description of the tool and in the prompt:** always name the date, never say "now".
5. **"Not found" gets its own sentence:** until that day, the bank had not reported a payment. That does not mean that the customer has not paid.
6. **No file at all is an error** and not an empty result.

```mermaid
flowchart TD
  A["Claude asks for a payment"] --> B{"Has any file been imported?"}
  B -->|yes| C{"Is the payment in it?"}
  B -->|no| X["An error, not an empty result"]
  C -->|yes| D["Return it with as_of"]
  C -->|no| Y["Until that day, the bank had not reported it"]
  Y --> E
  D --> E{"Older than two days?"}
  E -->|no| F["Claude names the date"]
  E -->|yes| Z["outdated is true"]
  Z --> F
```

### Worked example

| Situation | Bad answer | Our answer |
|---|---|---|
| Payment is in last night's file | "Your payment is there." | "As of 2026-12-28, the bank reports your payment as received." |
| Payment is not in the file | "You have not paid." | "As of 2026-12-28, the bank had not reported a payment." |
| The newest file is five days old | The same as above | The same, and "newer payments may be missing" |
| The order belongs to somebody else | "This order belongs to another customer." | The same answer as for an order without a payment |

The last row protects the other customer. Our query always contains the customer from the login, as in I1. The answer for a stranger's order and for an order without a payment is the same, so nobody can find out which orders exist.

### In production: a small service in front

In a company, more than one program wants the stock and the payments. Then you put a small REST service in front of the old systems. It knows SOAP and files, and everybody else gets JSON. It is also the place to protect an old system that can only handle a few requests at once. You build this protection in the [challenge](#challenge).

Three rules for it:

- **Promise only what the data allows.** A file from last night cannot give a live balance.
- **Start with reading.** Writing comes later, one operation at a time, with a key against duplicates.
- **Ask the owners how much their system can take,** and do not find it out in production.

### Check yourself

@@hide Why does Claude get `outdated` and not only the date?
Claude does not reliably know which day it is today, and calculating with dates is a source of errors. What counts as too old is also a rule of the business. It belongs into our code, where a test can check it.
@@end

@@hide The agent should use both tools for one question: "Is SKU-1 in stock, and has my payment arrived?" What do you look for in the answer?
The stock may be "now". The payment needs its date. A single "As of today" for both would be wrong, and so would the date of the file for the stock.
@@end

## Code walkthrough {#code}

`warehouse.py` speaks SOAP. `payments.py` imports the files. `legacy_tools.py` gives both to Claude. `worker.py` from I4 gets the new tools. Three programs belong only to the lab: `mock_enterprise.py` from I7 now plays the warehouse too, `make_payments.py` plays the bank, and `crash_test.py` plays the power cut.

### Writing the letter

@@code solution/warehouse.py#envelope

`escape` replaces `&`, `<` and `>`. That is enough for text between two tags. Inside an attribute, you would also need `quoteattr`.

**What breaks if you change it:** without `escape`, a customer called `Müller & Söhne` leads to invalid XML. That is the harmless case.

### Reading the letter

@@code solution/warehouse.py#parse

It gets the bytes, `r.content`, and not `r.text`. The first line of an XML document names its encoding, and the parser reads it. The function gives `None` for everything that is no SOAP message. The caller decides what that means.

### The fault before the status

@@code solution/warehouse.py#attempt

`Warehouse` inherits from `CRMClient` of I2. Its `_request` calls `_attempt` for each attempt, and looks at the status afterwards. Our version looks into the letter first. A `SoapFault` is no HTTP error, so `_request` does not repeat it. Everything else goes back unchanged.

**What breaks if you change it:** if you ask for `code == "Client"`, a fault with an unknown code would be repeated. We repeat only what we know to be temporary.

### Calling an operation

@@code solution/warehouse.py#call

`reading` has no default value. Whoever adds `ReserveStock` has to think about it. `CRMClient._request` has a new parameter for this, `safe`. It is the only change in `crm_client.py`.

### The quantity

@@code solution/warehouse.py#stock

**What breaks if you change it:** with `int(quantity or 0)`, an empty field becomes "sold out".

### Opening a file

@@code solution/payments.py#open

The order matters: marker first, file second. The other way round, the file could be read half, the marker could arrive a moment later, and the program would believe it.

### Reading the rows

@@code solution/payments.py#read

`utf-8-sig` is UTF-8 that also accepts three extra bytes at the beginning. Excel writes them. With plain `utf-8`, the first column would be called `\ufefforder_id`.

### Good rows and bad rows

@@code solution/payments.py#check

`versions` counts how many different rows there are for one order. Two identical rows are one version.

### The import

@@code solution/payments.py#import

The function reads and checks everything before `with db:`. If the file is bad, the transaction never begins.

**What breaks if you change it:** if you connect with `isolation_level=None`, [each statement is saved at once](https://docs.python.org/3/library/sqlite3.html#sqlite3-transaction-control-isolation-level), and `with db:` does nothing. The code looks the same. You will try this in the lab.

### The two tools

@@code solution/legacy_tools.py#stock

Only `UnknownSku` becomes a message for the customer. `raise` sends every other refusal to the agent loop of I1, which tells Claude that there was a problem on our side.

@@code solution/legacy_tools.py#payment

`note` writes the age of the data into the span from I6. So you can see in the trace of a complaint how old the data was at that moment.

### All sources in the worker

@@code solution/worker.py#support

@@code solution/worker.py#answer

Until now, the worker only labelled a ticket that was not about money. Now an agent answers it. This agent gets only tools that read. The refund agent of I2 stays separate and is the only one that can pay. It gets `get_payment` in addition, because questions about payments are often labelled `billing`.

@@code solution/worker.py#connect

**What breaks if you change it:** with one agent for everything, each complaint about a product would run with a tool that moves money. A hidden instruction in a ticket would then have more to work with.

## Guided lab {#lab}

All places are marked with `TODO` and the number of the step.

### Step 1. Set up and look at the raw letter

Unzip `I8_code.zip` and open a terminal in the `I8_code` folder.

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

```text title="Expected last line, after about 20 seconds"
71 failed, 110 passed, 1 skipped
```

Keep this **test terminal** in `I8_code`. Open a second one, the **server terminal**, in `I8_code/starter`:

@@shell
cd starter
source ../.venv/bin/activate
python -m uvicorn mock_enterprise:app --port 9000
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
python -m uvicorn mock_enterprise:app --port 9000
@@end

Open a third one, the **lab terminal**, also in `starter`:

@@shell
cd starter
source ../.venv/bin/activate
export ENTERPRISE_URL=http://127.0.0.1:9000
python warehouse.py SKU-1
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
$env:ENTERPRISE_URL="http://127.0.0.1:9000"
python warehouse.py SKU-1
@@end

```text title="Expected"
Stopped: warehouse: not written yet
```

First look at what the warehouse says about itself:

@@curl
curl -u warehouse-user:lab-only "http://127.0.0.1:9000/soap/warehouse?wsdl"
@@end

Find four things in the long answer: the operation `GetStock`, its field `Sku`, the two fields of `GetStockResponse`, and the address at the end.

### Step 2. Ask for the stock

Write `envelope`, `body_of` and `stock` in `warehouse.py`.

@@shell
python -m pytest -q tests/test_warehouse.py
@@windows
python -m pytest -q tests/test_warehouse.py
@@end

```text title="Expected last line, in the test terminal"
22 passed
```

In the lab terminal:

@@shell
python warehouse.py SKU-1
python warehouse.py --xml SKU-1
@@windows
python warehouse.py SKU-1
python warehouse.py --xml SKU-1
@@end

```text title="Expected"
SKU-1: 7 in stock
<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><GetStock xmlns="http://example.com/warehouse"><Sku>SKU-1</Sku></GetStock></s:Body></s:Envelope> 

<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body><w:GetStockResponse xmlns:w="http://example.com/warehouse"><w:Sku>SKU-1</w:Sku><w:Quantity>7</w:Quantity></w:GetStockResponse></soap:Body></soap:Envelope>
```

The two letters use different prefixes, and both are right.

### Step 3. Two kinds of 500

Before you write anything, produce both kinds. `SKU-9` does not exist. The second command makes the warehouse fail once:

@@shell
python warehouse.py SKU-9
python mock_enterprise.py set soap_busy 1
python warehouse.py SKU-1
@@windows
python warehouse.py SKU-9
python mock_enterprise.py set soap_busy 1
python warehouse.py SKU-1
@@end

```text title="Expected"
warehouse POST /soap/warehouse attempt=1 failed=500 giving up
Stopped: warehouse: status 500
{"soap_busy":1}
warehouse POST /soap/warehouse attempt=1 failed=500 giving up
Stopped: warehouse: status 500
```

A wrong number and a busy system look the same. Now write `_attempt`, and tell `_request` in `call` what it may repeat.

@@shell
python -m pytest -q tests/test_soap_errors.py
@@windows
python -m pytest -q tests/test_soap_errors.py
@@end

```text title="Expected last line"
17 passed
```

@@shell
python warehouse.py SKU-9
python mock_enterprise.py set soap_busy 2
python warehouse.py SKU-1
@@windows
python warehouse.py SKU-9
python mock_enterprise.py set soap_busy 2
python warehouse.py SKU-1
@@end

```text title="Expected, the pauses are random"
Stopped: warehouse: refused, UnknownSku
{"soap_busy":2}
warehouse POST /soap/warehouse attempt=1 failed=500 again in 0.1 s
warehouse POST /soap/warehouse attempt=2 failed=500 again in 0.9 s
SKU-1: 7 in stock
```

One more case, the web page with status `200`:

@@shell
python mock_enterprise.py set soap_html 1
python warehouse.py SKU-1
@@windows
python mock_enterprise.py set soap_html 1
python warehouse.py SKU-1
@@end

```text title="Expected"
{"soap_html":1}
Stopped: warehouse: the answer is not the letter that we expected
```

### Step 4. Read a file

Write the places for step 4 in `payments.py`: `read_rows`, and three checks in `problem_of` and `sort_rows`.

@@shell
python -m pytest -q tests/test_payment_files.py
@@windows
python -m pytest -q tests/test_payment_files.py
@@end

```text title="Expected last line"
26 passed
```

Let the bank deliver, and load the file:

@@shell
python make_payments.py
python payments.py load inbox
python payments.py
@@windows
python make_payments.py
python payments.py load inbox
python payments.py
@@end

```text title="Expected, with the date of yesterday"
inbox/payments_2026-12-27.csv, 311 bytes
payments_2026-12-27.csv: loaded 4, repeated 1, set aside 1
No file has been loaded yet.
```

Open the file in your editor and find the six rows. The numbers of the second line are right. But the third line says that the database is empty. Python has opened a transaction by itself, and nobody has committed it. That is the next step. "Yesterday" is always meant in UTC, so the date can differ from your calendar for some hours.

### Step 5. All or nothing

Write the four places for step 5 in `import_file`.

@@shell
python -m pytest -q tests/test_payment_import.py
@@windows
python -m pytest -q tests/test_payment_import.py
@@end

```text title="Expected last line"
8 passed
```

Load the file twice:

@@shell
python payments.py load inbox
python payments.py load inbox
python payments.py
@@windows
python payments.py load inbox
python payments.py load inbox
python payments.py
@@end

```text title="Expected"
payments_2026-12-27.csv: loaded 4, repeated 1, set aside 1
payments_2026-12-27.csv: seen before
4 payments, as of 2026-12-27, age in days: 1
set aside: payments_2026-12-27.csv line 6: amount_inr
```

Now three bad nights with today's file. First the upload is still running. Then it broke off, and the marker is there anyway. Then the encoding is wrong:

@@shell
python make_payments.py uploading
python payments.py load inbox
python make_payments.py cut
python payments.py load inbox
python make_payments.py latin1
python payments.py load inbox
@@windows
python make_payments.py uploading
python payments.py load inbox
python make_payments.py cut
python payments.py load inbox
python make_payments.py latin1
python payments.py load inbox
@@end

```text title="Expected, only the lines for today's file"
payments_2026-12-28.csv: not ready, the .done file is missing
payments_2026-12-28.csv: NOT LOADED: 3 rows, but the marker promises 6
payments_2026-12-28.csv: NOT LOADED: the file is not UTF-8
```

An old file arrives late, and the bank corrects yesterday's file:

@@shell
python make_payments.py old
python make_payments.py fixed
python payments.py load inbox
python payments.py
@@windows
python make_payments.py old
python make_payments.py fixed
python payments.py load inbox
python payments.py
@@end

```text title="Expected"
inbox/payments_2026-12-25.csv, 307 bytes
inbox/payments_2026-12-27.csv, 314 bytes
payments_2026-12-25.csv: loaded 4, repeated 1, set aside 1
payments_2026-12-27.csv: loaded 5, repeated 1, set aside 0
payments_2026-12-28.csv: NOT LOADED: the file is not UTF-8
5 payments, as of 2026-12-27, age in days: 1
set aside: payments_2026-12-25.csv line 6: amount_inr
set aside: payments_2026-12-27.csv line 6: amount_inr
```

The old file says `pending` where the newer one says `received`. The database still has `received`. The lines that were set aside stay as a history.

At last, the power cut. A second process imports 5,000 rows and stops itself in the middle, without any cleanup:

@@shell
python crash_test.py
@@windows
python crash_test.py
@@end

```text title="Expected"
the import died with code 9. In the database: 0 payments and 0 files
second try: loaded 5000, repeated 0, set aside 0. In the database: 5000 payments and 1 files
```

### Step 6. Two tools for Claude

Write the two places for step 6 in `legacy_tools.py`.

@@shell
python -m pytest -q tests/test_legacy_tools.py
@@windows
python -m pytest -q tests/test_legacy_tools.py
@@end

```text title="Expected last line"
9 passed
```

Open a fourth terminal in `starter` with the environment activated, and start the mock of Claude:

@@shell
python -m uvicorn mock_claude:app --port 9002
@@windows
python -m uvicorn mock_claude:app --port 9002
@@end

If port 9002 is taken, use another one here and in the next command. In the lab terminal:

@@shell
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
python legacy_tools.py cust_001 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"
python legacy_tools.py cust_001 "Is SKU-9 in stock, and has my payment for ord_0002 arrived?"
@@windows
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
$env:ANTHROPIC_API_KEY="not-a-real-key"
python legacy_tools.py cust_001 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"
python legacy_tools.py cust_001 "Is SKU-9 in stock, and has my payment for ord_0002 arrived?"
@@end

```text title="Expected, without the lines about the key and the cost"
  get_stock {"sku": "SKU-1"}: ok
  get_payment {"order_id": "ord_0001"}: ok
SKU-1 is in stock: 7 pieces. As of 2026-12-27, the bank reports your payment of INR 510 for ord_0001 as received.

  get_stock {"sku": "SKU-9"}: There is no product SKU-9. Ask the customer to check the number.
  get_payment {"order_id": "ord_0002"}: ok
I cannot find SKU-9. Please check the number. As of 2026-12-27, the bank had not reported a payment for ord_0002.
```

`ord_0002` has a payment, but it belongs to `cust_002`. We are logged in as `cust_001`.

What happens if the bank has sent nothing for days? Use a second database that knows only an old file:

@@shell
python make_payments.py old late
export PAYMENTS_DB=late.db
python payments.py load late
python legacy_tools.py cust_001 "Has my payment for ord_0001 arrived?"
unset PAYMENTS_DB
@@windows
python make_payments.py old late
$env:PAYMENTS_DB="late.db"
python payments.py load late
python legacy_tools.py cust_001 "Has my payment for ord_0001 arrived?"
Remove-Item Env:PAYMENTS_DB
@@end

```text title="Expected last line"
As of 2026-12-25, the bank reports your payment of INR 510 for ord_0001 as pending. This information is old, and newer payments may be missing.
```

The mock of Claude follows fixed rules. It shows that the date reaches Claude. It does not prove that the real Claude always mentions it.

### Step 7. The worker

Write the two places for step 7 in `worker.py`.

@@shell
python -m pytest -q tests/test_support.py
python -m pytest -q tests
@@windows
python -m pytest -q tests/test_support.py
python -m pytest -q tests
@@end

```text title="Expected last lines"
7 passed
181 passed, 1 skipped
```

The skipped file belongs to the challenge. You will run the worker with all its neighbours in the [project step](#project).

### Optional: let a library read the WSDL

`zeep` brings several other packages, so install it in its own environment. In the lab terminal:

@@shell
curl -s -u warehouse-user:lab-only "http://127.0.0.1:9000/soap/warehouse?wsdl" -o warehouse.wsdl
python3 -m venv ../.zeep
../.zeep/bin/pip install zeep==5.0.1
../.zeep/bin/python -m zeep warehouse.wsdl
@@windows
curl.exe -s -u warehouse-user:lab-only "http://127.0.0.1:9000/soap/warehouse?wsdl" -o warehouse.wsdl
py -3 -m venv ..\.zeep
..\.zeep\Scripts\pip install zeep==5.0.1
..\.zeep\Scripts\python -m zeep warehouse.wsdl
@@end

```text title="Expected, the last lines"
Service: Warehouse
     Port: WarehousePort (Soap11Binding: {http://example.com/warehouse}WarehouseBinding)
         Operations:
            GetStock(Sku: xsd:string) -> Sku: xsd:string, Quantity: xsd:int
```

This is the fastest way to get an overview of an unknown SOAP service.

### Step 8. Optional: the real API

This step costs money. The question cost half a cent in our run. Set a spend limit in the [Claude Console](https://platform.claude.com) first. The warehouse stays a mock, so leave `ENTERPRISE_URL` set, and `payments.db` must contain the file from step 5. The program reads your key from the file `.env`, as in F3.

@@shell
unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
python legacy_tools.py cust_001 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"
@@windows
Remove-Item Env:ANTHROPIC_BASE_URL, Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
python legacy_tools.py cust_001 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"
@@end

```text title="From our run on 30 December 2026. Your answer will differ"
  get_stock {"sku": "SKU-1"}: ok
  get_payment {"order_id": "ord_0001"}: ok
  turns: 2, tool calls: 2, cost: $0.0049
Yes, SKU-1 is in stock, with 7 pieces available. The bank had reported your payment of ₹510 for ord_0001 as received, according to data up to 29 December 2026.
```

Look at the last words. Claude passes on the age of the data, because every result carries `as_of`. Afterwards, set the two lab variables again.

## Break it on purpose {#break}

Undo each change afterwards.

### Failure 1. Treat every 500 the same

In `_attempt` in `starter/warehouse.py`, change `if code != "Server":` to `if False:`.

@@shell
python legacy_tools.py cust_001 "Is SKU-9 in stock?"
@@windows
python legacy_tools.py cust_001 "Is SKU-9 in stock?"
@@end

```text title="Expected, shortened"
warehouse POST /soap/warehouse attempt=1 failed=500 again in 0.2 s
warehouse POST /soap/warehouse attempt=2 failed=500 again in 0.2 s
warehouse POST /soap/warehouse attempt=3 failed=500 giving up
tool failed name=get_stock cause=VendorError('warehouse: status 500')
I could not check SKU-9. A colleague will look at it.
```

**Symptom:** the alarm says that the warehouse is failing, and customers with a typing error wait for a colleague. **Diagnosis:** ask for the same SKU with `python warehouse.py --xml SKU-9`. The letter says `soap:Client` and `UnknownSku`. The warehouse is healthy. **Correction:** read the fault before the status.

### Failure 2. Believe the marker without counting

In `read_rows` in `starter/payments.py`, change `if len(rows) != promised:` to `if False:`. Use an empty database:

@@shell
export PAYMENTS_DB=broken.db
python make_payments.py cut broken
python payments.py load broken
python legacy_tools.py cust_001 "Has my payment for ord_0021 arrived?"
unset PAYMENTS_DB
@@windows
$env:PAYMENTS_DB="broken.db"
python make_payments.py cut broken
python payments.py load broken
python legacy_tools.py cust_001 "Has my payment for ord_0021 arrived?"
Remove-Item Env:PAYMENTS_DB
@@end

```text title="Expected, shortened"
payments_2026-12-28.csv: loaded 2, repeated 1, set aside 0
As of 2026-12-28, the bank had not reported a payment for ord_0021.
```

**Symptom:** no error anywhere. The import reports success, and the answer has a date and sounds careful. It is wrong, because the row for `ord_0021` was in the missing half. **Diagnosis:** compare the number of rows with the marker, `6`, or with the days before. **Correction:** undo the change. A partner who sends no number should at least give you a last line with a total.

### Failure 3. A transaction that is none

In `connect` in `starter/payments.py`, add `isolation_level=None` to `sqlite3.connect`:

```python title="The changed line"
    db = sqlite3.connect(path or os.getenv("PAYMENTS_DB", "payments.db"), timeout=5, isolation_level=None)
```

@@shell
python crash_test.py
@@windows
python crash_test.py
@@end

```text title="Expected"
the import died with code 9. In the database: 2500 payments and 1 files
second try: seen before. In the database: 2500 payments and 1 files
```

**Symptom:** half of the payments are missing, and starting the import again does not help. **Diagnosis:** the file is in the table `files`, so the note was saved without its rows. `with db:` is still in the code. With this setting, every statement is saved at once, and the block has nothing to commit. **Correction:** remove the setting. Only the crash test shows this mistake. All other results look the same.

## Challenge: be gentle to an old system {#challenge}

The warehouse can handle two requests at the same time. A newsletter mentions `SKU-1`, and 50 customers ask about it within a minute. At the moment, we send 50 questions.

Write a function `gentle` in `warehouse.py`:

```python title="The frame"
def gentle(ask: Callable[[str], Awaitable[int]], seconds: float = 30, at_once: int = 2,
           clock: Callable[[], float] = time.monotonic) -> Callable[[str], Awaitable[int]]:
    """Gives a function that is used like ask, and that protects the system behind it."""
```

Rules:

1. An answer is remembered for 30 seconds. After that, the next caller asks again.
2. If several callers ask for the same SKU at the same time, there is only one request, and all get its answer.
3. At most two requests run at once, also for different SKUs.
4. A failure is not remembered.
5. If one caller gives up, the others still get their answer.

Then use it in `main` of `worker.py`, once for all tickets: `warehouse.gentle(store.stock)`.

Test with `python -m pytest -q tests/test_gentle.py`. You need `5 passed`. The tests use their own clock, so nobody has to wait.

@@hide Hint 1: what do you store?
If you store the numbers, the second caller finds nothing while the first is still waiting. Store the **task** that will have the number. A finished task gives its result again, as often as you ask.
@@end

@@hide Hint 2: which tools of asyncio?
`asyncio.create_task` starts the question. `asyncio.Semaphore(at_once)` has places for two. `await asyncio.shield(task)` waits for a task without cancelling it when the caller is cancelled.
@@end

@@hide Hint 3: the failure
Put a `try` around the `await`. In `except Exception`, remove the entry and raise the error again. Several callers get the same error. Remove the entry only if it still holds **your** task, since somebody may have started a new one.
@@end

Is a stock from 30 seconds ago still "live"? For the question "is it available", yes. To reserve goods, the warehouse has to decide itself, at that moment.

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the important parts are shown in the [code walkthrough](#code). Check the supplied version from the `I8_code` folder with:

@@shell
python -m pytest -q tests --target solution
@@windows
python -m pytest -q tests --target solution
@@end

```text title="Expected last line"
186 passed
```

@@hide Show the challenge solution
@@code solution/warehouse.py#gentle

- **50 questions become one.** We measured it with the mock: 50 requests without `gentle` and 1 with it.
- **An unknown SKU is not remembered either,** since it is an exception here. If many callers ask for products that do not exist, remember `UnknownSku` for a short time as well.
- **It works within one process.** With ten workers, there are ten memories and up to 20 requests at once. Then you need a shared place, or the small REST service from lesson 5.
@@end

@@hide Show the full `warehouse.py`
@@code solution/warehouse.py
@@end

@@hide Show the full `payments.py`
@@code solution/payments.py
@@end

@@hide Show the full `legacy_tools.py`
@@code solution/legacy_tools.py
@@end

@@hide Show the full `worker.py`
@@code solution/worker.py
@@end

@@hide Show `make_payments.py`, `crash_test.py` and `fake_letters.py`
@@code solution/make_payments.py
@@code solution/crash_test.py
@@code solution/fake_letters.py
@@end

@@hide Show the full `crm_client.py`
@@code solution/crm_client.py
@@end

@@hide Show the new tests
@@code tests/test_warehouse.py
@@code tests/test_soap_errors.py
@@code tests/test_payment_files.py
@@code tests/test_payment_import.py
@@code tests/test_legacy_tools.py
@@code tests/test_support.py
@@code tests/test_gentle.py
@@end

## Common mistakes {#mistakes}

### Read the file as soon as it appears

```python title="Wrong"
for path in inbox.glob("*.csv"):
    import_file(db, path)
```

A file is visible from its first byte. You load the part that has arrived so far.

```python title="Right"
if not Path(f"{path}.done").exists():
    return "not ready, the .done file is missing"
```

### Split CSV by hand

```python title="Wrong"
for line in text.splitlines():
    order_id, customer_id, payer, amount, status = line.split(",")
```

`"O'Brien, Sean"` has a comma inside. This line crashes, or worse, moves all columns by one.

```python title="Right"
reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
```

### Repair the encoding with errors="replace"

```python title="Wrong"
text = data.decode("utf-8", errors="replace")  # José becomes Jos�
```

The import works, and the names are destroyed for ever.

```python title="Right"
text = data.decode("utf-8-sig")  # stops with an error, and we call the partner
```

### Decide by the status of a SOAP answer

```python title="Wrong"
if r.status_code >= 500:
    continue  # try again
```

In SOAP 1.1, an unknown product number has the status 500 too.

```python title="Right"
if answer is not None and answer.tag == f"{{{SOAP}}}Fault":
    code = answer.findtext("faultcode", "").split(":")[-1].split(".")[0]
```

### Build XML with an f-string only

```python title="Wrong"
f"<Name>{name}</Name>"
```

```python title="Right"
f"<Name>{escape(name)}</Name>"
```

A `&` in a name makes the letter invalid, and `</Name><Role>admin</Role>` adds a field.

### Give old data without its date

```python title="Wrong"
return {"status": "pending"}
```

Claude writes "Your payment is still pending", and the customer has a receipt from this morning.

```python title="Right"
return {"status": "pending", "as_of": "2026-12-28", "days_old": 1, "outdated": False}
```

## Interview questions {#interview}

Answer aloud first, in about 60 seconds. Then compare.

@@interview

## Quiz {#quiz}

@@quiz

## One-page summary {#summary}

### Key rules

1. In SOAP 1.1, every fault has the status 500. Read the fault before the status.
2. `Client` means our question is wrong. Only `Server` and lost connections are worth a second attempt.
3. Repeat a SOAP call only if you know that it changes nothing. `POST` does not tell you.
4. Escape each value in XML, and refuse each document with a DTD.
5. Compare namespaces and never prefixes.
6. A file is finished when its marker is there and the number of rows is right.
7. Stop at a wrong encoding or wrong columns. Set single bad rows aside, with line and reason.
8. Rows, rejects and checksum belong into one transaction. Test it with a crash.
9. The day of the file decides which row is newer, and not the time of the import.
10. Each result from a file has its date. "Not found" means "not reported until that day".
11. No file is an error, and not an empty answer.
12. Ask how much an old system can take, and stay below it.

### Decision table

| Situation | Do this |
|---|---|
| `500` with a `Client` fault that you know | A clear answer for the customer |
| `500` with another `Client` fault | "Could not check", and a developer looks |
| `500` with a `Server` fault, `502`, timeout | Repeat if the call only reads, at most three attempts |
| `200` with HTML | An error. Look for a proxy or a login page |
| One or two small operations | Your own envelope |
| A large WSDL or WS-Security | `zeep` |
| File without a marker | Wait |
| Fewer rows than promised | Refuse it, and ask the partner |
| A few bad rows | Set them aside, load the rest |
| More than a quarter is bad | Refuse the file. The format has changed |
| Same file again | Do nothing |
| Older file arrives late | Load it, and keep the newer rows |
| Newest file is too old | Answer with date and warning, and raise an alarm |
| Live question, but only a file exists | Say what the data allows, or ask for another source |

### Commands

| Task | Command |
|---|---|
| Start the warehouse | `python -m uvicorn mock_enterprise:app --port 9000` |
| See the WSDL | `curl -u warehouse-user:lab-only "http://127.0.0.1:9000/soap/warehouse?wsdl"` |
| Ask for the stock | `python warehouse.py SKU-1` |
| See both letters | `python warehouse.py --xml SKU-1` |
| Let the warehouse fail twice | `python mock_enterprise.py set soap_busy 2` |
| Let a proxy answer once | `python mock_enterprise.py set soap_html 1` |
| Let the bank deliver | `python make_payments.py` |
| Load all new files | `python payments.py load inbox` |
| What do we have, and how old is it? | `python payments.py` |
| Kill an import in the middle | `python crash_test.py` |
| Ask Claude | `python legacy_tools.py cust_001 "Has my payment for ord_0001 arrived?"` |

## Project step: complete v2 {#project}

### Put the files together

1. Copy these files from `starter/` into your `resolvedesk` folder. They replace existing ones: `case_tools.py`, `crm_client.py`, `mock_claude.py`, `mock_enterprise.py`, `refund_tools.py` and `worker.py`. If you added the helpdesk in the challenge of I7, it stays, because it is in `enterprise.py` and `customer_ids.py`.
2. Copy the new files: `warehouse.py`, `payments.py`, `legacy_tools.py`, `make_payments.py`, `crash_test.py` and `fake_letters.py`. The old `legacy.py` from the course starter is no longer needed.
3. Copy `conftest.py` and all `test_*.py` files from `tests/` into `resolvedesk/tests_f3`.
4. Add the line `defusedxml==0.7.1` to `requirements.txt` if it is missing or has no version.
5. Run `python -m pytest -q` inside `resolvedesk`. The expected last line is `875 passed, 9 skipped`. With the challenge of this module, it is `880 passed, 8 skipped`. The challenges of I4, I5, I6 and I7 add 9, 16, 6 and 9 more.

What changed compared with the old files:

| Old | New | Why |
|---|---|---|
| `legacy.py`: every fault was the same error | `SoapFault` only for refusals | A busy server may be asked again |
| `splitlines()` before the CSV reader | `io.StringIO(text, newline="")` | Line breaks inside a field |
| `int(row["amount"])` | A pattern for the digits | `int` accepts `1_000` |
| No date of the file | `as_of` in each row and result | The agent must say how old the data is |
| The last imported file won | The newest day wins | Files can arrive late |
| No check whether the file is complete | Marker with the number of rows | Half a file looks like a whole one |
| A file with wrong columns was marked as seen | It is refused and can come again | The day would be lost |
| The rejects were in a file outside the transaction | A table in the same transaction | A crash left them without their rows |
| The mock warehouse had no login and no WSDL | It has both, and can have bad days | You could not practise with it |
| `case_tools` failed for a customer without accounts | "No account in this system" | Most customers are not in every system |
| The worker answered only tickets about money | A second agent that only reads answers the others | Every source is now in use |

The worker now needs the addresses of all systems when it starts. With `ENTERPRISE_URL`, all of them point to the mock. In production, each has its own settings, and the worker names the first one that is missing.

### Run v2 with all its parts

You need seven terminals in `resolvedesk`, each with the environment activated. That is a lot, and it is what a real system looks like. The steps for the logins and the secret are the ones from I4.

First, once:

@@shell
python orders_auth.py add resolvedesk orders:read
python orders_auth.py add resolvedesk-refunds orders:read refunds:write
python shop.py secret
python make_payments.py
python payments.py load inbox
@@windows
python orders_auth.py add resolvedesk orders:read
python orders_auth.py add resolvedesk-refunds orders:read refunds:write
python shop.py secret
python make_payments.py
python payments.py load inbox
@@end

The first two lines each show a secret, and only once. The third gives the secret for the webhooks. Then start each program in its own terminal:

| Terminal | Settings | Command |
|---|---|---|
| 1. Orders | `ORDERS_FAIL_RATE=0`, `ORDERS_SLOW_RATE=0` | `python -m uvicorn orders_api:app --port 9001` |
| 2. Claude (mock) | none | `python -m uvicorn mock_claude:app --port 9002` |
| 3. All enterprise systems | none | `python -m uvicorn mock_enterprise:app --port 9000` |
| 4. App | Claude, `RESOLVEDESK_KEY=dev-key`, `WEBHOOK_SECRET`, login `resolvedesk` | `python -m uvicorn app:app --port 9003` |
| 5. Callbacks of the shop | `CALLBACK_SECRET` | `python -m uvicorn shop:app --port 9004` |
| 6. Worker | see below | `python worker.py` |
| 7. Shop | `RESOLVEDESK_KEY=dev-key`, `WEBHOOK_SECRET` | the commands below |

"Claude" means `ANTHROPIC_BASE_URL` and `ANTHROPIC_API_KEY`, as in step 6 of the lab. "Login" means `ORDERS_CLIENT_ID` and `ORDERS_CLIENT_SECRET`. Set `TRACE_DIR=traces` in terminals 4, 6 and 7. The worker needs the most:

@@shell
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002 ANTHROPIC_API_KEY=not-a-real-key
export ENTERPRISE_URL=http://127.0.0.1:9000 TRACE_DIR=traces
export ORDERS_CLIENT_ID=resolvedesk-refunds ORDERS_CLIENT_SECRET=...
export CALLBACK_URL=http://127.0.0.1:9004/callbacks CALLBACK_SECRET=whsec_...
python worker.py
@@windows
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"; $env:ANTHROPIC_API_KEY="not-a-real-key"
$env:ENTERPRISE_URL="http://127.0.0.1:9000"; $env:TRACE_DIR="traces"
$env:ORDERS_CLIENT_ID="resolvedesk-refunds"; $env:ORDERS_CLIENT_SECRET="..."
$env:CALLBACK_URL="http://127.0.0.1:9004/callbacks"; $env:CALLBACK_SECRET="whsec_..."
python worker.py
@@end

In the lab, you can use the same `whsec_...` for both directions. In production, take two.

Now send three tickets, one for each part of v2:

@@shell
python shop.py send ticket_801 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"
python shop.py poll evt_ticket_801
python shop.py send ticket_802 "Which of my complaints are still open?"
python shop.py poll evt_ticket_802
python shop.py send ticket_803 "Please refund INR 100 for ord_0021." --times 3
python shop.py poll evt_ticket_803
python refund_job.py show ord_0021
@@windows
python shop.py send ticket_801 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"
python shop.py poll evt_ticket_801
python shop.py send ticket_802 "Which of my complaints are still open?"
python shop.py poll evt_ticket_802
python shop.py send ticket_803 "Please refund INR 100 for ord_0021." --times 3
python shop.py poll evt_ticket_803
python refund_job.py show ord_0021
@@end

The last command needs the login `resolvedesk-refunds`, so set it in terminal 7 too.

```text title="Expected, only the answers and the last line"
"SKU-1 is in stock: 7 pieces. As of 2026-12-27, the bank reports your payment of INR 510 for ord_0001 as received."
"salesforce: 500A000 (New), 500A002 (Escalated), 500A004 (Waiting for parts). servicenow: INC0008980 (In Progress), ..."
"INR 100 for order ord_0021 has been refunded."
refunded in total: INR 100
```

The ticket with the refund was delivered three times, and the money moved once. Look at the path of the first ticket:

@@shell
python show_trace.py evt_ticket_801
@@windows
python show_trace.py evt_ticket_801
@@end

```text title="Expected, shortened"
POST /v1/webhooks/tickets  [resolvedesk-api] status=202
  process ticket  [worker] attempt=1 job=done
    ask triage  [worker] cost=$0.002044
    invoke_agent support  [worker] stop=end_turn
      ask support  [worker] cost=$0.004540
      execute_tool get_stock  [worker]
        POST /soap/warehouse  [worker] status=200
      execute_tool get_payment  [worker] order=ord_0001
      ask support  [worker] cost=$0.001930
    process callback  [worker] attempt=1 job=done
```

### What the README has to show

Add these parts to the README of v1, in your own words and with your own numbers.

**1. One picture** with the path of a ticket: webhook, queue, worker, agent, tools, callback.

**2. One table with all sources.** Interviewers like it, because it shows that you know the limits of your data:

| Source | How | Age | Can the agent write? | If it fails |
|---|---|---|---|---|
| Orders API | REST | live | refunds, with a key | repeat, then a colleague |
| Salesforce, ServiceNow, Jira, SAP | adapters | live | no | "could not check" |
| Warehouse | SOAP | live | no | "could not check" |
| Bank | nightly file | up to one day | no | answer with date and warning |

**3. One failure story.** Something broke, you found it with a trace, and you have numbers from before and after. Use a failure that you had yourself. Every "Break it on purpose" part since I1 can give you one. This is an example with the first failure of this module, measured on the mock:

| Part | Example |
|---|---|
| **What the customer saw** | "I could not check SKU-9. A colleague will look at it." The number was a typing error |
| **What I saw in the trace** | Three spans `POST /soap/warehouse` below `get_stock`, each with status 500, and 1.2 seconds in total |
| **What I thought first** | The warehouse is overloaded, so we need longer pauses |
| **What it was** | A `Client` fault. In SOAP 1.1, it also has the status 500 |
| **What I changed** | Read the fault before the status, and repeat only `Server` |
| **Before and after** | 3 requests and 1.2 s, now 1 request and less than 0.1 s. The customer now hears that the number does not exist |
| **How it stays fixed** | `test_a_refusal_is_not_repeated` |

The third row makes a story believable. Keep your wrong first idea in it.

### Done when

@@checklist
A SOAP fault for an unknown SKU becomes a clear tool error, after one request
A busy warehouse is asked again, and never reported as sold out
An answer with a DTD is refused
The same file twice changes nothing
A killed import leaves no rows and no checksum
A file that is cut off is not loaded, even with a marker
An old file does not replace newer rows
Each answer about a payment names the date of the file
The worker answers one ticket with stock and payment, one with open cases, and one with a refund
Three deliveries of one refund ticket move the money once
The README has the picture, the table of sources and one failure story with numbers
python -m pytest -q passes inside resolvedesk
@@end

## Checkpoint 2: answers {#checkpoint}

Level 2 ends here. Answer each question aloud first. Then compare.

@@hide Who actually runs a tool, Claude or your code?
Your code. Claude sends a block `tool_use` with a name and an input. This is a request in text form, and nothing has happened yet. Your program checks the input, decides whether it is allowed, runs the function and sends the result back as `tool_result`. Then Claude goes on.

So all protection belongs into your code. It knows the customer from the login, and it can refuse. The exception are server tools, such as web search, which run at Anthropic.
@@end

@@hide If two parallel tool_use blocks arrive, how do you return the results?
In **one** user message with two `tool_result` blocks. Each has the `tool_use_id` of its request, so the order does not matter for the assignment. The results stand at the beginning of the message, and text comes after them.

You may run both at the same time if they only read. If one fails, it still gets a result, with `is_error: true`. If a result is missing, the API refuses the next request with a `400`. Two separate messages with one result each teach Claude to stop asking in parallel.
@@end

@@hide With both SDK retries and your own, how many calls can happen in total?
They multiply. The SDK repeats twice by default, so one call is up to three attempts. If your own loop makes three attempts around it, there can be 3 × 3 = 9 requests. With a job queue that tries each job three times, there are 27.

This is expensive, and it hits an overloaded service when it needs a pause. Choose one place for repeats of a single request, and set the other to zero, for example `max_retries=0`. A job queue on top is fine if its pauses are long and it has a maximum. Also give the whole job a deadline.
@@end

@@hide What does a timestamp at the start of the prompt do to the cache?
It destroys it. The cache works for a prefix that is the same byte for byte. With a new time at the beginning, each request has a new prefix, so there is never a hit. With caching switched on, it gets more expensive than without: each request pays the price for writing, 1.25 times the input price for five minutes.

Put everything that stays the same first: tools, system prompt, examples. The time and the question come last, after the cache marker. Check it with `cache_read_input_tokens` in the usage. If it is always 0, something in the front changes.
@@end

@@hide Your job takes 40 seconds. How does the caller get the result?
Not inside the request. The API checks the request, stores the job, and answers at once with `202` and an ID. A worker does the job. Then there are two ways:

- **Callback:** we send a signed webhook to the caller when the job is done. The caller must handle duplicates, and we repeat the delivery if it fails.
- **Polling:** the caller asks `GET /v1/jobs/{id}` from time to time.

Offer both. A callback can get lost, and then polling is the way to find out. If a person waits at a screen, streaming is an alternative, because they see the first words early.
@@end

@@hide Why should an agent not see raw Salesforce or SAP responses?
- **Money:** a raw record has dozens or hundreds of fields. You pay for each token again in every turn of the loop.
- **Privacy:** internal notes, names of employees and data of others can end up in the answer.
- **Quality:** the right field is easier to find among four than among two hundred.
- **Safety:** each text field is a place for hidden instructions.
- **Freedom to change:** if the vendor renames a field, only the adapter changes. The prompt and the tools stay.

An adapter turns the answer into a small shape of our own, and checks each row before Claude sees it.
@@end

## Project review checklist {#review}

Review your project like a stranger would. Better still, exchange projects with somebody.

@@checklist
Start: the README lists every program, port and setting, and a new person gets one ticket through in 30 minutes
Start: each program names a missing setting and stops
Webhook: a wrong signature, an old time and a changed body are refused before anything is stored
Queue: the same event ID is stored once, and a killed worker loses no job
Queue: a job that always fails ends as dead, and a person can see it
Identity: the customer comes from the signed ticket, and no tool has a customer as a parameter
Tools: each has a time limit, a checked input and a result below 500 tokens
Tools: only the refund agent can write, and its limits are in code
Refund: the same ticket pays once, also after a crash between payment and answer
Adapters: each value in a query is checked or escaped, and each row of the answer is compared with the question
Limits: repeats happen in one place, and shared quotas are left for others
Prompt: the fixed part comes first, and the share of cached tokens is measured
Files: complete or not at all, only once, and every answer has its date
Traces: one ID leads from the webhook to the callback, and no text of a customer is inside
Tests: they run without a network and without money, and a contract test compares the mocks with what the vendors document
Failure story: what broke, the trace, the change, the numbers
Known gaps are written down: one shop only, no real vendor tested, quality of the answers not measured
@@end

The last line is honest and planned. Several customers in one system come in E3, and measuring the quality of answers comes in Level 3 as well.

## Mock interview, 45 minutes {#mock-interview}

Ask a friend to read the questions, or record yourself. No notes. The interviewer may ask "why?" after every answer.

| Minutes | Part | Question |
|---|---|---|
| 0 to 5 | Start | Describe the path of one ticket through ResolveDesk v2. What was the hardest part? |
| 5 to 12 | Agent | What happens between Claude's wish to refund and the moving money? Who can stop it, and where? |
| 12 to 18 | Failure | The worker is killed right after the refund was paid. What happens next? |
| 18 to 24 | Limits and cost | At 9:00 on Monday, 2,000 tickets arrive. What becomes slow first, and what do you do about it? |
| 24 to 36 | Design | A bank's core system only has SOAP and a nightly file. Design a support agent on top of it. Draw it. |
| 36 to 42 | Trouble | Since yesterday, the agent says "I could not check this" ten times as often. How do you investigate? |
| 42 to 45 | End | What would you never let this agent do alone? What have you not tested? |

@@hide What good answers contain
- **Start:** signed webhook, stored event, `202`, worker, labels, one of two agents, tools, stored answer, signed callback. Then one hard part with a reason. Not a list of libraries.
- **Agent:** Claude only asks. The code checks the input, takes the customer from the ticket, looks up the order, applies the limits of the policy, asks a person above a certain amount, and pays with an idempotency key. A hidden instruction in the ticket can change the wish of Claude and none of these checks.
- **Failure:** the lease of the job ends, and another worker takes it. It runs the same steps again. The key is made from the ticket and the order, so the Orders API recognises it and gives back the first refund. Without the key, the money would move twice.
- **Limits and cost:** the queue takes the tickets at once, and the shop notices nothing. The limits of the Claude API decide the speed, usually tokens per minute. So: a fixed number of jobs at once, `retry-after`, urgent tickets first, a cached prefix, a smaller model for labels if tests allow it. Say what the customer is told while they wait. A rough number helps: 2,000 tickets with about 3 calls each are 6,000 calls.
- **Design:** a small REST service in front of the core. SOAP for a few live questions, the file for the rest. Fault codes before the status. Marker, number of rows, checksum, transaction. The date in each answer. A short cache and a limit for requests at once, agreed with the owners of the core. Reading first. Writing later, with approval and a key. A plan for the maintenance window and for a missing file.
- **Trouble:** which tool, since when, for all customers or some? The traces show the failed tool span and its error. Then compare: an expired login, a used-up quota, a changed field, a file that did not arrive. Look at what was changed yesterday, on both sides. Compare the contract test with the real system.
- **End:** examples are payments above a limit, changes to bank details, deleting data, legal promises. And an honest gap, such as "tested on mocks only", with the next step.
@@end

**Scoring.** Give 0 to 4 points in each row, 20 in total.

| | 0 to 1 | 2 to 3 | 4 |
|---|---|---|---|
| **Correct** | Mixes up basic terms | Right, with small gaps | Right, and names the limits of the answer |
| **Failure cases** | Only the normal path | Names errors when asked | Starts with duplicates, crashes and lost answers |
| **Control over the agent** | "The prompt forbids it" | Has checks, but cannot say where | Says which code decides, and with which data |
| **Old and foreign systems** | Treats all like a modern REST API | Knows one or two differences | Knows what the data allows, and asks the owners about load |
| **Clear speech** | Long, no order | Mostly clear | The answer first, then the reasons, about a minute |

| Points | Meaning |
|---|---|
| 17 to 20 | Ready for Level 3, and for interviews about integration |
| 12 to 16 | Repeat the lessons for your weakest row, then do the interview again in a week |
| below 12 | Do the "Break it on purpose" parts of I1 to I8 again. They teach the failure cases |

These limits are a rule of thumb by the author, not the scale of any company.

## Easily confused {#confused}

| These two | The difference |
|---|---|
| `tool_use` and `tool_result` | Claude asks for something. And: your code answers |
| Tool error and exception | A text that Claude can use, such as "no such product". And: our problem, which Claude hears about only in general words |
| Idempotency key and event ID | Makes one **action** happen once, such as a refund. And: finds one **delivery** that came twice |
| Checksum and transaction | Not twice. And: not half |
| Lease and retry | How long a worker may keep a job. And: a new attempt after a failure |
| Signature and login | Proves that this message is unchanged and from the sender. And: proves who is calling |
| Webhook and polling | We are told. And: we ask |
| `202` and `200` | Accepted, and not done yet. And: done |
| Rate limit and quota | How much in a minute. And: how much in a day, often shared by the company |
| `429` from Claude and `403` from Salesforce | Wait and repeat. And: the limit of the company is used up, or a right is missing. Read the code |
| Cache write and cache read | Costs more than normal input. And: costs a small part of it |
| Prompt caching and our own cache | Saves the reading of the same prompt start. And: saves the request to another system |
| Trace and log | The path of one request with its times. And: single messages in a row |
| Contract test and unit test | Do we and the vendor mean the same shape? And: does our code do what we want? |
| Adapter and tool | Translates one foreign system into our shape. And: the narrow entrance for Claude |
| SOAP `Client` and `Server` | The question is wrong. And: the other side has a problem. Both have the status 500 |
| Marker and checksum | The file is finished. And: the file was loaded before |
| `as_of` and time of the import | Until when the data is true. And: when we loaded it |
| "Not found" and "could not check" | We looked, and there is nothing. And: we do not know |

**Next:** Level 3 starts with E1. All calls to Claude go through one gateway with its own limits, keys and a second way if a model is not available.
