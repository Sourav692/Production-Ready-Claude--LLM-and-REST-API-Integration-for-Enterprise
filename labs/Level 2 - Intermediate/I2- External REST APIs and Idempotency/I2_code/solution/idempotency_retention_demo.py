"""Mock intent ledger; no money, network or provider integration."""
from dataclasses import dataclass
from hashlib import sha256
import json
from threading import Lock

@dataclass
class Intent:
    fingerprint: str
    created: int
    state: str="PENDING"

class Ledger:
    def __init__(self,ttl=24):
        self.ttl=ttl
        self.entries={}
        self.lock=Lock()

    def start(self,owner,intent,amount,currency,now):
        if type(amount) is not int or amount<=0 or not currency:
            raise ValueError("invalid amount")
        key=(owner,intent)
        fingerprint=sha256(json.dumps([amount,currency]).encode()).hexdigest()
        with self.lock:
            old=self.entries.get(key)
            if old is None:
                self.entries[key]=Intent(fingerprint,now)
                return "RESERVED"
            if old.fingerprint!=fingerprint:
                return "CONFLICT"
            if old.state=="CONFIRMED":
                return "REPLAY"
            if now-old.created>=self.ttl:
                return "RECONCILE_EXPIRED"
            return "PENDING_REVIEW"

    def confirm(self,owner,intent):
        # Trusted reconciler only; not called from an untrusted input.
        with self.lock:
            self.entries[(owner,intent)].state="CONFIRMED"

if __name__=="__main__":
    l=Ledger()
    assert l.start("A","r1",500,"USD",0)=="RESERVED"
    assert l.start("A","r1",500,"USD",1)=="PENDING_REVIEW"
    assert l.start("A","r1",500,"USD",25)=="RECONCILE_EXPIRED"
    assert l.start("A","r1",501,"USD",25)=="CONFLICT"
    l.confirm("A","r1")
    assert l.start("A","r1",500,"USD",40)=="REPLAY"
    print("Retention passed: expired ambiguity blocked, confirmed intent replayed")
