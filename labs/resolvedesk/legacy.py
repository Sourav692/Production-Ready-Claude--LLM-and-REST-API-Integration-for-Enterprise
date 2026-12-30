import csv
import hashlib
import os
import sqlite3
from pathlib import Path
from xml.sax.saxutils import escape

import httpx
from defusedxml import ElementTree  # blocks XML entity attacks

SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
NS = "http://example.com/warehouse"


class SoapFault(Exception):
    pass


async def stock_level(http: httpx.AsyncClient, sku: str) -> int:
    body = (f'<?xml version="1.0"?><s:Envelope xmlns:s="{SOAP}"><s:Body>'
            f'<GetStock xmlns="{NS}"><Sku>{escape(sku)}</Sku></GetStock>'
            "</s:Body></s:Envelope>")
    r = await http.post("/soap/warehouse", content=body.encode(), headers={
        "Content-Type": "text/xml; charset=utf-8",
        "SOAPAction": f'"{NS}/GetStock"'})
    if "xml" not in r.headers.get("content-type", ""):
        r.raise_for_status()  # e.g. an HTML error page from a proxy
    root = ElementTree.fromstring(r.content)
    fault = root.find(f".//{{{SOAP}}}Fault")  # SOAP 1.1 faults arrive with HTTP 500
    if fault is not None:
        raise SoapFault(fault.findtext("faultstring"))
    r.raise_for_status()
    return int(root.findtext(f".//{{{NS}}}Quantity"))


def import_file(db: sqlite3.Connection, path: Path, rejects: Path) -> str:
    """Load a CSV drop once. Bad rows go to a rejects file, not the bin."""
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if db.execute("SELECT 1 FROM files WHERE sha256=?", (digest,)).fetchone():
        return "duplicate"
    good, bad = [], []
    for row in csv.DictReader(data.decode("utf-8-sig").splitlines()):
        try:
            good.append((row["order_id"].strip(), int(row["amount"])))
        except (KeyError, ValueError, TypeError, AttributeError):
            bad.append(row)
    if bad:
        tmp = rejects.with_suffix(".tmp")
        tmp.write_text("\n".join(map(str, bad)), encoding="utf-8")
        os.replace(tmp, rejects)  # readers never see a half-written file
    with db:  # rows and the "seen" mark commit together
        db.executemany("INSERT INTO orders VALUES (?, ?) ON CONFLICT(order_id) "
                       "DO UPDATE SET amount=excluded.amount", good)
        db.execute("INSERT INTO files VALUES (?)", (digest,))
    return f"loaded {len(good)}, rejected {len(bad)}"
