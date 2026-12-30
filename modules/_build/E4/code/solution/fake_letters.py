"""SOAP letters for the tests, as the warehouse could send them."""
import httpx

NS, SOAP = "http://example.com/warehouse", "http://schemas.xmlsoap.org/soap/envelope/"


def letter(inner: str, status: int = 200, before: str = "") -> httpx.Response:
    text = f'{before}<e:Envelope xmlns:e="{SOAP}"><e:Header/><e:Body>{inner}</e:Body></e:Envelope>'
    return httpx.Response(status, content=text.encode(), headers={"content-type": "text/xml"})


def stock(quantity="7", sku="SKU-1", name="GetStockResponse", ns=NS) -> str:
    return f'<{name} xmlns="{ns}"><Sku>{sku}</Sku><Quantity>{quantity}</Quantity></{name}>'


def fault(code: str, detail: str = "") -> str:
    return f"<e:Fault><faultcode>{code}</faultcode><faultstring>secret host db-7</faultstring>{detail}</e:Fault>"
