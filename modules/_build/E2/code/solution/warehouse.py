"""The warehouse system. It speaks SOAP: every question is an XML letter, sent with POST to one address.

python warehouse.py SKU-1        how many pieces are in stock
python warehouse.py --xml SKU-1  the two letters, as they travel"""
import asyncio
import logging
import os
import re
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from xml.etree.ElementTree import Element, ParseError
from xml.sax.saxutils import escape

import httpx
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from crm_client import CRMClient
from enterprise import VendorError

SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
NS = "http://example.com/warehouse"
SKU = r"SKU-[0-9]{1,6}"


# [fault]
class SoapFault(VendorError):
    """The warehouse has understood us and says no. The same question again gets the same answer."""

    def __init__(self, reason: str):
        super().__init__(f"warehouse: refused, {reason or 'no reason given'}")
        self.reason = reason
# [/fault]


# [envelope]
def envelope(operation: str, **values: str) -> bytes:
    """The letter. The values are escaped, so a < stays a character and cannot become a tag."""
    parts = "".join(f"<{name}>{escape(value)}</{name}>" for name, value in values.items())
    return (f'<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="{SOAP}"><s:Body>'
            f'<{operation} xmlns="{NS}">{parts}</{operation}></s:Body></s:Envelope>').encode()
# [/envelope]


# [parse]
def body_of(r: httpx.Response) -> Element | None:
    """The first element inside the Body. None if this is not a SOAP message, such as the error page of a proxy."""
    try:
        root = ElementTree.fromstring(r.content, forbid_dtd=True)  # SOAP allows no DTD, and attacks need one
    except (ParseError, DefusedXmlException, LookupError):  # LookupError: an encoding that nobody knows
        return None
    body = root.find(f"{{{SOAP}}}Body")
    return None if body is None else next(iter(body), None)
# [/parse]


class Warehouse(CRMClient):
    """The client for the warehouse. Timeouts, repeats and spans come from CRMClient."""
    name = "warehouse"

    def __init__(self, http: httpx.AsyncClient):
        super().__init__(http, max_attempts=3)

    # [attempt]
    async def _attempt(self, *args, **kw) -> httpx.Response:
        """Look into the letter before the status decides. A SOAP 1.1 fault always comes with a 500."""
        r = await super()._attempt(*args, **kw)
        answer = body_of(r)
        if answer is not None and answer.tag == f"{{{SOAP}}}Fault":
            code = answer.findtext("faultcode", "").split(":")[-1].split(".")[0]
            if code != "Server":  # our question is wrong. Server: a problem over there, so the 500 may be repeated
                detail = answer.find("detail")
                raise SoapFault(code if detail is None or len(detail) == 0 else detail[0].tag.split("}")[-1])
        return r
    # [/attempt]

    # [call]
    async def call(self, operation: str, reading: bool, **values: str) -> Element:
        """reading: this operation changes nothing, so it may be repeated, although it is a POST."""
        try:
            r = await self._request("POST", "/soap/warehouse", safe=reading, content=envelope(operation, **values),
                                    headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{NS}/{operation}"'})
        except httpx.HTTPStatusError as e:
            raise VendorError(f"warehouse: status {e.response.status_code}") from None
        answer = body_of(r)
        if answer is None or answer.tag != f"{{{NS}}}{operation}Response":
            raise VendorError("warehouse: the answer is not the letter that we expected")
        return answer
    # [/call]

    # [stock]
    async def stock(self, sku: str) -> int:
        if not re.fullmatch(SKU, sku):
            raise ValueError("this is not a SKU, so nothing was asked")
        answer = await self.call("GetStock", reading=True, Sku=sku)
        quantity = answer.findtext(f"{{{NS}}}Quantity", "").strip()
        if answer.findtext(f"{{{NS}}}Sku") != sku or not re.fullmatch("[0-9]{1,9}", quantity):
            raise VendorError("warehouse: the answer has no usable quantity for this SKU")
        return int(quantity)
    # [/stock]


# [gentle]
def gentle(ask: Callable[[str], Awaitable[int]], seconds: float = 30, at_once: int = 2,
           clock: Callable[[], float] = time.monotonic) -> Callable[[str], Awaitable[int]]:
    """Protects an old system: one question for all who ask the same, at most two at once, and a short memory."""
    known: dict[str, tuple[float, asyncio.Task]] = {}
    places = asyncio.Semaphore(at_once)

    async def go(sku: str) -> int:
        async with places:
            return await ask(sku)

    async def shared(sku: str) -> int:
        for old in [key for key, (until, task) in known.items() if until <= clock() and task.done()]:
            del known[old]
        if sku not in known:
            known[sku] = clock() + seconds, asyncio.create_task(go(sku))
        task = known[sku][1]
        try:
            return await asyncio.shield(task)  # if one caller gives up, the others still get their answer
        except Exception:
            if known.get(sku, (0, None))[1] is task:
                del known[sku]  # a failure is not an answer. The next caller asks again
            raise
    return shared
# [/gentle]


@asynccontextmanager
async def connect() -> AsyncIterator[Warehouse]:
    lab = os.getenv("ENTERPRISE_URL")
    url, *auth = (lab, "warehouse-user", "lab-only") if lab else (
        os.environ[f"WAREHOUSE_{part}"] for part in ("URL", "USER", "SECRET"))
    async with httpx.AsyncClient(base_url=url, auth=tuple(auth), timeout=5) as http:
        yield Warehouse(http)


async def main(args: list[str]) -> None:
    async with connect() as warehouse:
        match args:
            case ["--xml", sku]:
                async def show(message) -> None:
                    print((await message.aread()).decode(), "\n")
                warehouse.http.event_hooks = {"request": [show], "response": [show]}
                await warehouse.stock(sku)
            case [sku]:
                print(f"{sku}: {await warehouse.stock(sku)} in stock")
            case _:
                sys.exit(__doc__)


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    try:
        asyncio.run(main(sys.argv[1:]))
    except KeyError as e:
        sys.exit(f"The setting {e} is missing.")
    except (VendorError, ValueError, httpx.TransportError) as e:
        sys.exit(f"Stopped: {e}")
