"""Synthetic pages: deterministic provenance check, not PDF parsing or payment."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Manifest:
    document_id: str
    version_hash: str
    extractor: str
    pages: dict[int,str]  # trusted extracted text keyed by original page
    selected: frozenset[int]

@dataclass(frozen=True)
class Evidence:
    document_id: str
    version_hash: str
    extractor: str
    page: int
    start: int
    end: int
    quote: str
    value: str

def check_total(manifest,evidence):
    # manifest is already authorized and loaded by trusted application code.
    # TODO (Step 10): Bind document, immutable version and extractor; require selected readable page, valid offsets and exact quotation; require whole Total line matching the proposed value; otherwise abstain.
    raise NotImplementedError("Complete the production lab TODO")

if __name__=="__main__":
    page="Subtotal: USD 90.00\nTotal: USD 100.00"
    m=Manifest("receipt-1","mock-hash-v1","extract-v1",
               {84:page,95:""},frozenset({84,95}))
    start=page.index("\n")+1
    e=Evidence("receipt-1","mock-hash-v1","extract-v1",84,start,
               len(page),page[start:],"USD 100.00")
    assert check_total(m,e)=="EVIDENCE_VERIFIED"
    from dataclasses import replace
    assert check_total(m,replace(e,page=2))=="ABSTAIN_PAGE"
    assert check_total(m,replace(e,value="USD 90.00"))=="ABSTAIN_FIELD"
    assert check_total(m,replace(e,version_hash="old"))=="ABSTAIN_VERSION"
    print("Evidence passed: original page, version, span and field checked")
