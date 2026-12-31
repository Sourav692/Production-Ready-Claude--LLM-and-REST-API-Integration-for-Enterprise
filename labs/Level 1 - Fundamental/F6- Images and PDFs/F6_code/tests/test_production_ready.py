from dataclasses import replace
import pytest
from attachment_lifecycle_demo import Store,digest
from document_evidence_demo import Manifest,Evidence,check_total

OWNER=("A","alice")
RAW=b"mock receipt"

def test_attachment_lifecycle_quarantine_approval_and_owner():
    s=Store()
    key=s.upload(OWNER,RAW,100)
    with pytest.raises(PermissionError):s.read(key,OWNER,1)
    s.approve(key,digest(RAW),b"clean",True,2)
    assert s.read(key,OWNER,3)==b"clean"
    for other in [("B","alice"),("A","bob")]:
        with pytest.raises(PermissionError):s.read(key,other,3)

def test_attachment_lifecycle_failed_scan_and_expiry():
    s=Store()
    a=s.upload(OWNER,RAW,100)
    s.approve(a,digest(RAW),b"",False,1)
    with pytest.raises(PermissionError):s.read(a,OWNER,2)
    with pytest.raises(ValueError):s.approve(a,digest(RAW),b"clean",True,2)
    b=s.upload(OWNER,b"x",10)
    s.approve(b,digest(b"x"),b"y",True,1)
    with pytest.raises(PermissionError):s.read(b,OWNER,10)
    s.purge_expired(10)
    assert b not in s.items

def test_attachment_lifecycle_integrity():
    s=Store()
    key=s.upload(OWNER,RAW,100)
    with pytest.raises(ValueError,match="integrity"):s.approve(key,"wrong",b"clean",True,2)
    s.approve(key,digest(RAW),b"clean",True,2)
    s.items[key].data=b"tampered"
    with pytest.raises(ValueError,match="changed"):s.read(key,OWNER,3)

def test_attachment_lifecycle_quota_derivative():
    s=Store(max_bytes=8,tenant_quota=10)
    a=s.upload(OWNER,b"aaaa",100)
    s.upload(OWNER,b"bbbb",100)
    with pytest.raises(ValueError,match="quota"):s.upload(OWNER,b"ccc",100)
    with pytest.raises(ValueError,match="quota"):s.approve(a,digest(b"aaaa"),b"1234567",True,1)
    with pytest.raises(ValueError,match="size"):s.approve(a,digest(b"aaaa"),b"123456789",True,1)
    assert s.items[a].state=="QUARANTINED"

PAGE="Subtotal: USD 90.00\nTotal: USD 100.00".replace("\\n","\n")
M=Manifest("receipt-1","mock-hash-v1","extract-v1",{84:PAGE,95:"",12:"Total: USD 70.00"},frozenset({84,95}))
START=PAGE.index("\n")+1
E=Evidence("receipt-1","mock-hash-v1","extract-v1",84,START,len(PAGE),PAGE[START:],"USD 100.00")

@pytest.mark.parametrize("e,expected",[
    (E,"EVIDENCE_VERIFIED"),
    (replace(E,document_id="other"),"ABSTAIN_VERSION"),
    (replace(E,version_hash="old"),"ABSTAIN_VERSION"),
    (replace(E,extractor="old"),"ABSTAIN_VERSION"),
    (replace(E,page=2),"ABSTAIN_PAGE"),
    (replace(E,page=12),"ABSTAIN_PAGE"),
    (replace(E,page=95),"ABSTAIN_UNREADABLE"),
    (replace(E,start=-1),"ABSTAIN_SPAN"),
    (replace(E,quote="invented"),"ABSTAIN_SPAN"),
    (replace(E,value="USD 90.00"),"ABSTAIN_FIELD"),
    (replace(E,start=0,end=START-1,quote=PAGE[:START-1],value="USD 90.00"),"ABSTAIN_FIELD"),
])
def test_document_evidence_provenance(e,expected):
    assert check_total(M,e)==expected
