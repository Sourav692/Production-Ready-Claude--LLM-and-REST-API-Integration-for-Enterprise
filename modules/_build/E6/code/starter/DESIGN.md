# ResolveDesk v3: design

TODO step 7: replace every TODO. About two pages. The reader is critical and has ten minutes.

## Problem

TODO: who has which problem, and what does a mistake cost?

## Constraints

TODO: what could you not choose? Name at least four.

## Architecture

```mermaid
flowchart LR
    Shop -- signed webhook --> App
    App --> TODO
```

## Decisions

TODO: at least three. For each: what you chose, what it costs you, and the alternative.

**A queue between webhook and agent.** TODO. Not chosen: TODO, because TODO.

## Numbers

TODO: what you measured, what you calculated, what you assumed. Say which is which.

## Failures

| Drill | Promise | Result | Proof |
|---|---|---|---|
| Claude is down for 10 minutes | TODO | TODO | `evidence/outage.txt` |

## Not tested

TODO: what was a mock?

## Ten times the load

TODO: what breaks first, with a number? What do you do first?
