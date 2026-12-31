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
    if (evidence.document_id,evidence.version_hash,evidence.extractor)!=(
        manifest.document_id,manifest.version_hash,manifest.extractor):
        return "ABSTAIN_VERSION"
    if evidence.page not in manifest.selected or evidence.page not in manifest.pages:
        return "ABSTAIN_PAGE"
    page=manifest.pages[evidence.page]
    if not page.strip():
        return "ABSTAIN_UNREADABLE"
    if not (type(evidence.start) is int and type(evidence.end) is int
            and 0<=evidence.start<evidence.end<=len(page)):
        return "ABSTAIN_SPAN"
    if page[evidence.start:evidence.end]!=evidence.quote:
        return "ABSTAIN_SPAN"
    # The synthetic contract accepts the whole exact Total line only.
    if (evidence.start>0 and page[evidence.start-1]!="\n") or (
        evidence.end<len(page) and page[evidence.end]!="\n"):
        return "ABSTAIN_FIELD"
    match=re.fullmatch(r"Total: (USD [0-9]+\.[0-9]{2})",evidence.quote)
    if not match or match.group(1)!=evidence.value:
        return "ABSTAIN_FIELD"
    return "EVIDENCE_VERIFIED"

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
