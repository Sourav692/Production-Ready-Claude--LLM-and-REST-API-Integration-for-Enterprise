import base64
import json
from io import BytesIO

import pytest
from PIL import Image
from pypdf import PdfWriter

import make_receipts
import media
from media import BadFile, file_block, image_tokens, media_block, resized


@pytest.fixture(scope="session")
def folder(tmp_path_factory):
    path = tmp_path_factory.mktemp("receipts")
    make_receipts.make(path)
    return path


def data(block: dict) -> bytes:
    return base64.b64decode(block["source"]["data"])


def picture(block: dict) -> Image.Image:
    return Image.open(BytesIO(data(block)))


def png(image: Image.Image) -> bytes:
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


# Step 2: check the file
@pytest.mark.parametrize("name, code", [
    ("fake.pdf", "not_supported"), ("big.png", "too_large"), ("bomb.png", "too_large"), ("cut_off.png", "damaged"),
    ("locked.pdf", "password"), ("policy.pdf", "too_many_pages")])
def test_check_refuses(folder, name, code):
    with pytest.raises(BadFile) as e:
        media_block(folder / name)
    assert e.value.code == code
    with pytest.raises(BadFile) as e:  # an upload has no path
        file_block((folder / name).read_bytes())
    assert e.value.code == code


def test_check_does_not_read_a_huge_file(tmp_path, monkeypatch):
    path = tmp_path / "huge.png"
    path.write_bytes(b"0" * (media.MAX_BYTES + 1))
    monkeypatch.setattr(type(path), "read_bytes", lambda self: pytest.fail("read the whole file"))
    with pytest.raises(BadFile, match="too_large"):
        media_block(path)


@pytest.mark.parametrize("content, code", [
    (b"", "not_supported"), (b"%PDF-1.7 and then nothing", "damaged"), (b"<svg></svg>", "not_supported")])
def test_check_refuses_nonsense(content, code):
    with pytest.raises(BadFile, match=code):
        file_block(content)


def test_check_refuses_a_pdf_without_pages():
    out = BytesIO()
    PdfWriter().write(out)
    with pytest.raises(BadFile, match="damaged"):
        file_block(out.getvalue())


def test_check_refuses_an_unlisted_image_type():
    out = BytesIO()
    Image.new("RGB", (50, 50)).save(out, "TIFF")
    with pytest.raises(BadFile, match="not_supported"):
        file_block(out.getvalue())


def test_check_counts_pixels_below_the_limit_of_the_library(folder):
    with pytest.raises(BadFile, match="too_large"):
        file_block(png(Image.new("1", (8000, 7000))))


def test_check_ignores_the_name(folder, tmp_path):
    path = tmp_path / "receipt.pdf"
    path.write_bytes((folder / "01_sharp.png").read_bytes())
    assert media_block(path)["type"] == "image"


def test_check_accepts_a_pdf(folder):
    block = media_block(folder / "receipt.pdf")
    assert block["type"] == "document" and block["source"]["media_type"] == "application/pdf"
    assert data(block) == (folder / "receipt.pdf").read_bytes()


@pytest.mark.parametrize("name", ["01_sharp.png", "02_sharp.webp", "03_phone.jpg"])
def test_check_sends_a_small_upright_jpeg(folder, name):
    block = media_block(folder / name)
    assert block["type"] == "image" and block["source"]["media_type"] == "image/jpeg"
    assert picture(block).format == "JPEG" and picture(block).size == (1176, 1568)


def test_check_removes_metadata(folder):
    assert b"12.97" in (folder / "03_phone.jpg").read_bytes()
    block = media_block(folder / "03_phone.jpg")
    assert b"12.97" not in data(block) and not picture(block).getexif()


def test_check_puts_transparent_images_on_white():
    image = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    assert picture(file_block(png(image))).getpixel((50, 50)) == (255, 255, 255)


def test_check_never_enlarges():
    assert picture(file_block(png(Image.new("RGB", (300, 200))))).size == (300, 200)


# Step 3: tokens
@pytest.mark.parametrize("size, seen, tokens", [
    ((800, 600), (800, 600), 638), ((1000, 1000), (1000, 1000), 1296), ((1920, 1080), (1920, 1080), 2691),
    ((1600, 1200), (1600, 1200), 2494), ((4000, 3000), (2212, 1659), 4740), ((3000, 4000), (1659, 2212), 4740),
    ((3840, 2160), (2576, 1449), 4784), ((1, 1), (1, 1), 1)])
def test_tokens(size, seen, tokens):
    assert resized(*size) == seen and image_tokens(*size) == tokens
