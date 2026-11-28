"""Pull photos out of an email and prepare them for upload.

Every photo is: rotated upright, stripped of ALL metadata (including GPS
location), converted from HEIC/PNG/etc. to JPEG, and resized to Bear's 1200 px.
"""
import io

from PIL import Image, ImageOps

try:  # iPhone photos arrive as HEIC
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:  # pragma: no cover
    pass

from config import JPEG_QUALITY, MAX_IMAGE_WIDTH

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif")


def photo_parts(msg) -> list[tuple[str, bytes]]:
    """Image attachments and inline images, in the order they appear in the email."""
    photos = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        name = part.get_filename() or ""
        if ctype.startswith("image/") or name.lower().endswith(IMAGE_EXTS):
            data = part.get_payload(decode=True)
            if data and len(data) > 2048:   # skip tiny signature logos / tracking pixels
                photos.append((name or f"photo.{ctype.split('/')[-1]}", data))
    return photos


def prepare(data: bytes) -> bytes:
    """Return clean JPEG bytes with no EXIF/GPS, upright, at most MAX_IMAGE_WIDTH wide."""
    with Image.open(io.BytesIO(data)) as im:
        im.seek(0)                                   # first frame of GIF/HEIC sequences
        im = ImageOps.exif_transpose(im)             # apply rotation BEFORE dropping EXIF
        if im.mode not in ("RGB", "L"):
            background = Image.new("RGB", im.size, (255, 255, 255))
            rgba = im.convert("RGBA")
            background.paste(rgba, mask=rgba.split()[-1])
            im = background
        if im.width > MAX_IMAGE_WIDTH:
            height = round(im.height * MAX_IMAGE_WIDTH / im.width)
            im = im.resize((MAX_IMAGE_WIDTH, height), Image.LANCZOS)
        # Copy pixels only: a fresh image carries no EXIF, GPS, XMP or ICC data.
        clean = Image.new(im.mode, im.size)
        clean.paste(im)
        out = io.BytesIO()
        clean.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        return out.getvalue()
