from dataclasses import dataclass

@dataclass(frozen=True)
class Mapping:
    tenant: str
    source: str
    external: str
    canonical: str
    version: int
    until: int
    active: bool = True

def resolve(rows, tenant, source, external, version, now):
    matches = [r for r in rows if
               (r.tenant,r.source,r.external,r.version) == (tenant,source,external,version)
               and r.active and now < r.until]
    if len(matches) != 1:
        raise ValueError("missing or ambiguous current mapping")
    return matches[0].canonical

if __name__ == "__main__":
    rows = [Mapping("A","CRM","42","customer-A",2,100),
            Mapping("B","CRM","42","customer-B",2,100)]
    print(resolve(rows,"A","CRM","42",2,10))
