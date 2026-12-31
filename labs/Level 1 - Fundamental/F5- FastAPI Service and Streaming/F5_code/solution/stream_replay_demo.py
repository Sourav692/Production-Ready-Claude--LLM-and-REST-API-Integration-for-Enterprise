"""Local replay protocol: no network, model requests or real user data."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Event:
    stream_id: str
    seq: int
    kind: str
    text: str = ""

class Journal:
    def __init__(self, stream_id, owner):
        self.stream_id, self.owner = stream_id, owner  # (tenant, subject)
        self.events, self.expired = [], False

    def append(self, kind, text=""):
        if self.expired or (self.events and self.events[-1].kind in {"done","error"}):
            raise ValueError("generation closed")
        if kind not in {"delta","done","error"} or (kind=="done" and text):
            raise ValueError("invalid event")
        event = Event(self.stream_id, len(self.events)+1, kind, text)
        self.events.append(event)
        return event

    def replay(self, owner, after):
        if owner != self.owner:
            raise PermissionError("stream unavailable")
        if self.expired:
            raise LookupError("replay expired; restart explicitly")
        if type(after) is not int or not 0 <= after <= len(self.events):
            raise ValueError("invalid cursor")
        return tuple(self.events[after:])

class Reducer:
    def __init__(self, stream_id):
        self.stream_id, self.applied = stream_id, []
        self.draft, self.state = "", "draft"

    def apply(self, event):
        if event.stream_id != self.stream_id or event.seq < 1:
            raise ValueError("wrong generation or sequence")
        if event.seq <= len(self.applied):
            if self.applied[event.seq-1] != event:
                raise ValueError("conflicting replay")
            return
        if event.seq != len(self.applied)+1 or self.state != "draft":
            raise ValueError("gap or terminal already applied")
        if event.kind=="delta":
            self.draft += event.text
        elif event.kind=="done" and not event.text:
            self.state="complete"
        elif event.kind=="error":
            self.state="failed"
        else:
            raise ValueError("invalid event")
        self.applied.append(event)

    @property
    def complete_text(self):
        return self.draft if self.state=="complete" else None

if __name__=="__main__":
    owner=("bank-a","alice")
    journal=Journal("gen-1",owner)
    a=journal.append("delta","Your order ")
    b=journal.append("delta","was received.")
    journal.append("done")
    client=Reducer("gen-1")
    client.apply(a)
    assert client.complete_text is None
    for event in journal.replay(owner,1):
        client.apply(event)
    client.apply(b)  # duplicate delivery
    assert client.complete_text=="Your order was received."
    assert len(client.applied)==3
    print("Replay passed: same generation, no duplicate text, explicit completion")
