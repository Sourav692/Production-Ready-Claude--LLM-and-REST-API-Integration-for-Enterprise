"""The warehouse system. It speaks SOAP: every question is an XML letter, sent with POST to one address.

python warehouse.py SKU-1        how many pieces are in stock
python warehouse.py --xml SKU-1  the two letters, as they travel"""
import asyncio
import logging
import os
import re
import sys
from collections.abc import AsyncIterator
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
    # TODO step 2: one element for each value, <Sku>SKU-1</Sku>, joined to one text. Use escape() for each value.
    parts = ""
    return (f'<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="{SOAP}"><s:Body>'
            f'<{operation} xmlns="{NS}">{parts}</{operation}></s:Body></s:Envelope>').encode()
# [/envelope]


# [parse]
def body_of(r: httpx.Response) -> Element | None:
    """The first element inside the Body. None if this is not a SOAP message, such as the error page of a proxy."""
    # TODO step 2: read r.content with ElementTree.fromstring, and forbid a DTD. If that fails with one of
    # ParseError, DefusedXmlException or LookupError, return None. Find the Body, and return its first element.
    return None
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
        # TODO step 3: is the answer a Fault? Read faultcode: "soap:Client.X" means Client. If it is not Server, raise a
        # SoapFault with the name of the first element in detail, without its namespace, or with the code.
        return r
    # [/attempt]

    # [call]
    async def call(self, operation: str, reading: bool, **values: str) -> Element:
        """reading: this operation changes nothing, so it may be repeated, although it is a POST."""
        try:
            # TODO step 3: tell _request with safe= whether it may repeat this POST
            r = await self._request("POST", "/soap/warehouse", content=envelope(operation, **values),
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
        # TODO step 2: call GetStock. The answer has the elements Sku and Quantity, both in the namespace NS.
        # If the Sku is another one, or the quantity is not a whole number, raise a VendorError.
        raise VendorError("warehouse: not written yet")
    # [/stock]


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
