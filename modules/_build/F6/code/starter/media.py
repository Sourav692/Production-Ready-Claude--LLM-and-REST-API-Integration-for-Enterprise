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
    # TODO step 2: refuse more than MAX_BYTES with BadFile("too_large").
    # Bytes that start with %PDF- are a PDF: check_pdf, then a document block.
    # Everything else has to survive clean_image, and goes out as image/jpeg.
    return block("image", "image/png", data)


def block(kind: str, media_type: str, data: bytes) -> dict:
    return {"type": kind, "source": {"type": "base64", "media_type": media_type,
                                     "data": base64.standard_b64encode(data).decode()}}


def media_block(path: str, max_edge: int = MAX_EDGE) -> dict:
    # TODO step 2: look at the size on disk before you read the file into memory.
    return file_block(Path(path).read_bytes(), max_edge)
# [/check]


# [pdf]
def check_pdf(data: bytes) -> None:
    """TODO step 2: BadFile with damaged, password or too_many_pages. pypdf has is_encrypted and pages."""
# [/pdf]


# [image]
def clean_image(data: bytes, max_edge: int) -> bytes:
    """New pixels in a new file: upright, small enough, and without metadata such as the GPS position."""
    # TODO step 2: open (only IMAGE_TYPES), check the pixels, unpack, turn upright, white paper, make smaller, save.
    # Codes: not_supported, too_large, damaged.
    return data
# [/image]


# [tokens]
def resized(width: int, height: int, max_edge: int = 2576, max_tokens: int = 4784) -> tuple[int, int]:
    """The size at which Claude sees an image. The rule is from the docs, for Claude 4.7 and later."""
    # TODO step 3: this version knows only the limit for the long side. There is a limit for the tokens too.
    scale = min(1.0, max_edge / max(width, height))
    return round(width * scale), round(height * scale)


def patches(pixels: int) -> int:
    return math.ceil(pixels / 28)


def image_tokens(width: int, height: int) -> int:
    w, h = resized(width, height)
    return patches(w) * patches(h)
# [/tokens]
