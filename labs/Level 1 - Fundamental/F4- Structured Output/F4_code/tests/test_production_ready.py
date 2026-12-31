from dataclasses import replace
import pytest
from pydantic import ValidationError
from schema_evolution_demo import TriageV1, TriageV2, read_record
from precondition_demo import Proposal, OrderSnapshot, preflight

OLD=dict(category="billing",priority=2,order_id="ord_0001",summary="Charged twice.",needs_human=False)

def test_versioned_read_and_projection():
    assert read_record(1,OLD).priority==2
    assert TriageV2.model_validate(OLD).routing_note is None
    result=read_record(2,dict(OLD,routing_note="Review duplicate payment"))
    assert result.routing_note=="Review duplicate payment"
    assert TriageV1.model_validate(result.model_dump(exclude={"routing_note"}))==read_record(1,OLD)
    with pytest.raises(ValueError,match="unsupported"):read_record(3,OLD)

@pytest.mark.parametrize("payload",[
    dict(OLD,routing_note="unexpected"),dict(OLD,priority="2"),
    dict(OLD,priority=True),{k:v for k,v in OLD.items() if k!="order_id"}])
def test_strict_v1_rejects_invalid(payload):
    with pytest.raises(ValidationError):read_record(1,payload)

P=Proposal("tenant-a","cust-7","ord_0001","USD",500,7)
O=OrderSnapshot("tenant-a","cust-7","ord_0001","USD",1200,7,True)

@pytest.mark.parametrize("proposal,approved,current,expected",[
    (P,P,O,"ELIGIBLE_FOR_CONDITIONAL_WRITE"),
    (P,None,O,"REVIEW_REQUIRED"),
    (P,P,None,"BLOCK_NO_FRESH_STATE"),
    (P,P,replace(O,tenant_id="tenant-b"),"BLOCK_BINDING_MISMATCH"),
    (P,P,replace(O,currency="EUR"),"BLOCK_BINDING_MISMATCH"),
    (P,P,replace(O,refundable=False),"BLOCK_INELIGIBLE"),
    (P,P,replace(O,remaining_cents=300,version=8),"BLOCK_AMOUNT"),
    (P,P,replace(O,version=8),"REVIEW_STALE_STATE"),
    (replace(P,amount_cents=True),replace(P,amount_cents=True),O,"BLOCK_INELIGIBLE"),
    (replace(P,amount_cents=0),replace(P,amount_cents=0),O,"BLOCK_AMOUNT"),
])
def test_financial_preflight(proposal,approved,current,expected):
    assert preflight(proposal,approved,current)==expected
