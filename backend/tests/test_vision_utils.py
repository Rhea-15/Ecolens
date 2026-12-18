from io import BytesIO
from PIL import Image

from app.gemma_client import MAX_VISION_IMAGE_DIM, _prepare_image_for_vision


def _make_png(width: int, height: int) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(20, 120, 80)).save(buf, format="PNG")
    return buf.getvalue()


def test_resizes_large_image_to_max_dim():
    raw = _make_png(2400, 1600)
    out_bytes, out_mime = _prepare_image_for_vision(raw, "image/png")
    assert out_mime == "image/jpeg"
    with Image.open(BytesIO(out_bytes)) as img:
        assert max(img.size) == MAX_VISION_IMAGE_DIM


def test_keeps_small_image_unchanged():
    raw = _make_png(640, 480)
    out_bytes, out_mime = _prepare_image_for_vision(raw, "image/png")
    assert out_bytes == raw
    assert out_mime == "image/png"


def test_invalid_bytes_fallback_gracefully():
    out_bytes, out_mime = _prepare_image_for_vision(b"not-an-image", "image/jpeg")
    assert out_bytes == b"not-an-image"
    assert out_mime == "image/jpeg"

