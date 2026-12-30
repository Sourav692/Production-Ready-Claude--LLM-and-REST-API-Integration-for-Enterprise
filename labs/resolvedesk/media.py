import base64
import math
from pathlib import Path

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg",
               ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
MAX_BYTES = 7_000_000  # base64 adds about a third; the API image limit is 10 MB


def media_block(path: str) -> dict:
    p = Path(path)
    data = p.read_bytes()
    if len(data) > MAX_BYTES:
        raise ValueError("File too large, resize or split it")
    if p.suffix.lower() == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("Not a real PDF")
        kind, media_type = "document", "application/pdf"
    elif p.suffix.lower() in IMAGE_TYPES:
        kind, media_type = "image", IMAGE_TYPES[p.suffix.lower()]
    else:
        raise ValueError("Unsupported file type")
    return {"type": kind, "source": {
        "type": "base64", "media_type": media_type,
        "data": base64.standard_b64encode(data).decode()}}


def image_tokens(width: int, height: int) -> int:
    """Estimate for models with high-resolution vision (4.7 and later)."""
    scale = min(1.0, 2576 / max(width, height))
    w, h = width * scale, height * scale
    return min(4784, math.ceil(w / 28) * math.ceil(h / 28))


def receipt_message(path: str) -> dict:
    return {"role": "user", "content": [
        media_block(path),  # media first, question after
        {"type": "text", "text": "Extract order ID, date and total. "
                                 "Say 'unreadable' for anything you cannot read."},
    ]}
