"""Check an uploaded file, then turn it into a content block for Claude."""
# [setup]
import base64
import math
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps
from pypdf import PdfReader

IMAGE_TYPES = ("PNG", "JPEG", "WEBP", "GIF")
MAX_BYTES = 7_000_000  # our limit. Base64 adds a third, and the API takes 10 MB for each image
MAX_PIXELS = 50_000_000  # a small file can unpack into gigabytes
MAX_PAGES = 5  # a receipt has one or two
MAX_EDGE = 1568  # pixels on the long side. Measure your own files with shrink.py


class BadFile(ValueError):
    """The customer has to send another file. The code is part of our contract."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code
# [/setup]


# [check]
def file_block(data: bytes, max_edge: int = MAX_EDGE) -> dict:
    """The bytes decide what a file is. Its name and its Content-Type are claims by the sender."""
    if len(data) > MAX_BYTES:
        raise BadFile("too_large")
    if data.startswith(b"%PDF-"):
        check_pdf(data)
        return block("document", "application/pdf", data)
    return block("image", "image/jpeg", clean_image(data, max_edge))


def block(kind: str, media_type: str, data: bytes) -> dict:
    return {"type": kind, "source": {"type": "base64", "media_type": media_type,
                                     "data": base64.standard_b64encode(data).decode()}}


def media_block(path: str, max_edge: int = MAX_EDGE) -> dict:
    p = Path(path)
    if p.stat().st_size > MAX_BYTES:  # before reading it into memory
        raise BadFile("too_large")
    return file_block(p.read_bytes(), max_edge)
# [/check]


# [pdf]
def check_pdf(data: bytes) -> None:
    try:
        reader = PdfReader(BytesIO(data))
        locked, pages = reader.is_encrypted, 0
        if not locked:
            pages = len(reader.pages)
    except Exception as e:  # a hostile file can fail in any way, and all of them mean the same to us
        raise BadFile("damaged") from e
    if locked:
        raise BadFile("password")
    if pages == 0:
        raise BadFile("damaged")
    if pages > MAX_PAGES:
        raise BadFile("too_many_pages")
# [/pdf]


# [image]
def clean_image(data: bytes, max_edge: int) -> bytes:
    """New pixels in a new file: upright, small enough, and without metadata such as the GPS position."""
    try:
        image = Image.open(BytesIO(data), formats=IMAGE_TYPES)  # reads the header only
    except Image.DecompressionBombError as e:
        raise BadFile("too_large") from e
    except Exception as e:
        raise BadFile("not_supported") from e
    if image.width * image.height > MAX_PIXELS:
        raise BadFile("too_large")
    try:
        image = ImageOps.exif_transpose(image)  # unpacks the pixels and turns them the right way up
    except Exception as e:
        raise BadFile("damaged") from e
    if image.has_transparency_data:  # black text on nothing would become black on black
        image = image.convert("RGBA")
        paper = Image.new("RGBA", image.size, "white")
        paper.alpha_composite(image)
        image = paper
    image = image.convert("RGB")
    image.thumbnail((max_edge, max_edge))  # only ever makes it smaller
    out = BytesIO()
    image.save(out, "JPEG", quality=90)
    return out.getvalue()
# [/image]


# [tokens]
def resized(width: int, height: int, max_edge: int = 2576, max_tokens: int = 4784) -> tuple[int, int]:
    """The size at which Claude sees an image. The rule is from the docs, for Claude 4.7 and later."""
    def fits(w: int, h: int) -> bool:
        return max(patches(w), patches(h)) * 28 <= max_edge and patches(w) * patches(h) <= max_tokens

    if fits(width, height):
        return width, height
    long, short = max(width, height), min(width, height)
    low, high = 1, long
    while low + 1 < high:  # search for the longest side that still fits both limits
        middle = (low + high) // 2
        if fits(middle, max(round(middle * short / long), 1)):
            low = middle
        else:
            high = middle
    other = max(round(low * short / long), 1)
    return (low, other) if width >= height else (other, low)


def patches(pixels: int) -> int:
    return math.ceil(pixels / 28)


def image_tokens(width: int, height: int) -> int:
    w, h = resized(width, height)
    return patches(w) * patches(h)
# [/tokens]
