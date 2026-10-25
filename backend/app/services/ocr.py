"""OCR for screenshots and promotional graphics (SRS FR-VER-03, 10.2).

Uses Tesseract when available; returns "" otherwise so analysis continues
with the text that was typed in (SRS Section 19: OCR failure).
"""

import io
import logging

log = logging.getLogger(__name__)

SUPPORTED = {"image/png", "image/jpeg", "image/jpg", "image/webp"}


def image_text(data: bytes, langs: str = "eng+hin+kan") -> str:
    try:
        import pytesseract
        from PIL import Image, ImageOps
    except ImportError:
        log.warning("pytesseract/Pillow not installed; skipping OCR")
        return ""
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("L")
        if img.width < 1000:  # upscale small screenshots for better OCR
            ratio = 1000 / img.width
            img = img.resize((1000, int(img.height * ratio)))
        img = img.point(lambda p: 255 if p > 160 else 0)
        try:
            return pytesseract.image_to_string(img, lang=langs).strip()
        except pytesseract.TesseractError:
            return pytesseract.image_to_string(img, lang="eng").strip()
    except Exception as exc:  # noqa: BLE001 - never fail the pipeline on OCR
        log.warning("OCR failed: %s", exc)
        return ""


def average_hash(data: bytes) -> str | None:
    """64-bit perceptual (average) hash as hex, for reused-graphic detection (FR-ENT-05)."""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data)).convert("L").resize((8, 8))
        px = list(img.getdata())
        avg = sum(px) / 64
        bits = "".join("1" if p > avg else "0" for p in px)
        return f"{int(bits, 2):016x}"
    except Exception:  # noqa: BLE001
        return None
