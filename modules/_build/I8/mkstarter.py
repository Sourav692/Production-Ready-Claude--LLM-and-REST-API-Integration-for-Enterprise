"""Make code/starter from code/solution. Run it after every change to the solution."""
import shutil
from pathlib import Path

CODE = Path(__file__).resolve().parent / "code"
SOL, OUT = CODE / "solution", CODE / "starter"


def edit(name, *changes):
    """Each change is (start, end, new): replace from start up to, not including, end."""
    s = (SOL / name).read_text()
    for start, end, new in changes:
        assert s.count(start) == 1, (name, start, s.count(start))
        i = s.index(start)
        s = s[:i] + new + s[s.index(end, i + 1):]
    (OUT / name).write_text(s)


OUT.mkdir(exist_ok=True)
EDITED = {"warehouse.py", "payments.py", "legacy_tools.py", "worker.py"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix == ".py" and path.name not in EDITED:
        shutil.copy(path, OUT)

edit("warehouse.py",
     ('    parts = "".join(', "    return (f'<?xml", '''    # TODO step 2: one element for each value, <Sku>SKU-1</Sku>, joined to one text. Use escape() for each value.
    parts = ""
'''),
     ('    try:\n        root = ElementTree.fromstring', "\n# [/parse]", '''    # TODO step 2: read r.content with ElementTree.fromstring, and forbid a DTD. If that fails with one of
    # ParseError, DefusedXmlException or LookupError, return None. Find the Body, and return its first element.
    return None'''),
     ('        answer = body_of(r)\n        if answer is not None and', "        return r\n    # [/attempt]", '''        # TODO step 3: is the answer a Fault? Read faultcode: "soap:Client.X" means Client. If it is not Server, raise a
        # SoapFault with the name of the first element in detail, without its namespace, or with the code.
'''),
     ('        try:\n            r = await self._request("POST"', "content=envelope", '''        try:
            # TODO step 3: tell _request with safe= whether it may repeat this POST
            r = await self._request("POST", "/soap/warehouse", '''),
     ('        answer = await self.call("GetStock"', "\n    # [/stock]", '''        # TODO step 2: call GetStock. The answer has the elements Sku and Quantity, both in the namespace NS.
        # If the Sku is another one, or the quantity is not a whole number, raise a VendorError.
        raise VendorError("warehouse: not written yet")'''),
     ("# [gentle]", "@asynccontextmanager\nasync def connect", ""),
     ("import time\n", "from collections.abc", ""),
     ("from collections.abc import AsyncIterator, Awaitable, Callable\n", "from contextlib", "from collections.abc import AsyncIterator\n"))

edit("payments.py",
     ('    try:\n        text = data.decode', "    if reader.fieldnames", '''    # TODO step 4: decode as "utf-8-sig". Read the text with csv.DictReader through io.StringIO(text, newline=""), with
    # strict=True. rows gets one pair for each row: (reader.line_num, row).
    # A UnicodeDecodeError and a csv.Error become a BadFile.
    raise BadFile("read_rows is not written yet")
    reader, rows = csv.DictReader([]), []
'''),
     ('    if len(rows) != promised:', "    return rows\n", "    # TODO step 4: compare the number of rows with the promised one\n"),
     ('    if not re.fullmatch("[0-9]{1,9}", row["amount_inr"])', '    if row["status"] not in', "    # TODO step 4: amount_inr must be one to nine digits from 0 to 9\n"),
     ('        elif versions[row["order_id"]] > 1:', "        else:\n            good", '''        # TODO step 4: if versions says that this order has more than one version, set the row aside
'''),
     ('    if len(bad) > len(rows) * MOST_BAD:', "    return list(good.values())", "    # TODO step 4: if more than MOST_BAD of all rows are bad, raise a BadFile\n"),
     ('    if not Path(f"{path}.done").exists()', "    data, as_of", "    # TODO step 5: if there is no .done file, return that the file is not ready\n"),
     ('    if db.execute("SELECT 1 FROM files', "    rows = read_rows", '    # TODO step 5: if files has this checksum, return "seen before"\n'),
     ('    with db:  # one transaction', '        db.execute("INSERT INTO files', "    # TODO step 5: this must be one transaction\n    if True:\n"),
     ('\n                          WHERE excluded.as_of', '\n                       ({**row',
      '""",  # TODO step 5: an old file must not win over a newer one'))

edit("legacy_tools.py",
     ('        try:\n            return {"sku"', "\n    return Tool(\"get_stock\"", '''        # TODO step 6: a SoapFault with the reason UnknownSku is a ToolError that tells the customer to check the number.
        # Let every other error through.
        return {"sku": wanted.sku, "in_stock": await stock(wanted.sku), "live": True}
'''),
     ('        day = payments.newest(db)', "\n    return Tool(\"get_payment\"", '''        # TODO step 6: which day does the newest file cover? If there is none, raise a RuntimeError.
        # Then find the payment. Return order_id, found, status and amount_inr if there is one, as_of, days_old, and
        # outdated, which is True if the data is older than payments.LATE days.
        return {"order_id": wanted.order_id, "found": False}
'''))

edit("worker.py",
     ("extra = [payment_tool", "        run = await resolve(", "extra = []  # TODO step 7: if there is a bank, the refund agent may look at payments too\n"),
     ("    elif tools.look and not", "    # [/answer]", '''    # TODO step 7: all other tickets that need no person go to an agent that can only read. It gets SUPPORT, the text
    # of the ticket and tools.look(...), but only if tools.look is there.
'''),
     ("warehouse.gentle(store.stock)", ", bank), bank=bank)", "store.stock"))
