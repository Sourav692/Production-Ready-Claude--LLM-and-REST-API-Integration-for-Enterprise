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
EDITED = {"media.py", "receipt.py", "app.py"}
for path in SOL.glob("*.py"):
    if path.name not in EDITED | {"pick_pages.py"}:
        shutil.copy(path, OUT)
edit("media.py",
     ("    if len(data) > MAX_BYTES:", "\n\ndef block(", '''    # TODO step 2: refuse more than MAX_BYTES with BadFile("too_large").
    # Bytes that start with %PDF- are a PDF: check_pdf, then a document block.
    # Everything else has to survive clean_image, and goes out as image/jpeg.
    return block("image", "image/png", data)
'''),
     ("    p = Path(path)\n", "# [/check]", '''    # TODO step 2: look at the size on disk before you read the file into memory.
    return file_block(Path(path).read_bytes(), max_edge)
'''),
     ("    try:\n        reader = ", "# [/pdf]", '''    """TODO step 2: BadFile with damaged, password or too_many_pages. pypdf has is_encrypted and pages."""
'''),
     ("    try:\n        image = Image.open", "# [/image]", '''    # TODO step 2: open (only IMAGE_TYPES), check the pixels, unpack, turn upright, white paper, make smaller, save.
    # Codes: not_supported, too_large, damaged.
    return data
'''),
     ("    def fits(w: int", "\n\ndef patches", '''    # TODO step 3: this version knows only the limit for the long side. There is a limit for the tokens too.
    scale = min(1.0, max_edge / max(width, height))
    return round(width * scale), round(height * scale)
'''))
edit("receipt.py",
     ("    order_id: str = Field(", '"""\n# [/schema]', '''    # TODO step 4: allow the answer "unreadable" for every field, here and in SYSTEM.
    order_id: str = Field(description="Exactly as printed, such as ord_0123")
    date: str = Field(description="YYYY-MM-DD")
    currency: str = Field(description="Three letters, such as INR")
    total: str = Field(description="The digits as printed, without the currency")


SYSTEM = """You copy four fields from a photo or scan of a shop receipt.'''),
     ('    problems = [f"{name}: wrong format.', "# [/rules]", '''    # TODO step 4: UNREADABLE, or the right shape (SHAPES), and a day that exists.
    # Every message has to offer UNREADABLE, or the second attempt will guess.
    return []
'''),
     ('    reasons = [f"{name}_unreadable"', "\n\nasync def compare", '''    # TODO step 5: <field>_unreadable for each unreadable field, order_not_found if there is no such order
    # or it belongs to somebody else, and date_differs, currency_differs, total_differs.
    # order has customer_id, amount (whole rupees) and created_at (UTC). Money is Decimal, never float.
    return []
'''),
     ("    order = None\n", "    reasons = differences(", '''    # TODO step 5: do not ask without an order ID. A 404 means that there is no such order.
    # Any other error means that we do not know, so let it out.
    order = await orders.get_order(receipt.order_id)
'''))
edit("app.py",
     ("    if isinstance(e, BadFile):", "    if isinstance(e, (ClaudeStopped", '''    # TODO step 6: a BadFile keeps its own code: 413 for too_large, 400 for the others.
'''),
     ("    async with asyncio.timeout(TRIAGE_SECONDS):\n        block = ", "# [/receipt]", '''    # TODO step 6: check the file, read it, compare it. The free check comes first, and not on the event loop.
    # Stop after TRIAGE_SECONDS.
    raise HTTPException(501, "not written yet")
'''))
