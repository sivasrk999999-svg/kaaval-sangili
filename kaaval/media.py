"""Photo stamping (date-time + GPS + HS burned into the picture) and file checks."""
import io, os
from PIL import Image, ImageDraw, ImageFont, ImageOps
FONT = os.path.join(os.path.dirname(__file__), "fonts", "NotoSans-Bold.ttf")

def stamp_image(data: bytes, lines, max_side=1280) -> bytes:
    """Return a JPEG with a dark band of text at the bottom. Original bytes are kept separately for OCR / hashing."""
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB"); im.thumbnail((max_side, max_side))
    w, h = im.size; fs = max(12, w // 38); f = ImageFont.truetype(FONT, fs); pad = fs // 2; bh = (fs + 4) * len(lines) + pad * 2
    out = Image.new("RGB", (w, h + bh), (20, 25, 40)); out.paste(im, (0, 0)); d = ImageDraw.Draw(out)
    for i, t in enumerate(lines): d.text((pad, h + pad + i * (fs + 4)), t, font=f, fill=(255, 255, 255))
    b = io.BytesIO(); out.save(b, "JPEG", quality=85); return b.getvalue()

def mime_for(name: str, default="application/octet-stream") -> str:
    ext = (name or "").lower().rsplit(".", 1)[-1]
    return {"mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm", "3gp": "video/3gpp", "m4a": "audio/mp4", "mp3": "audio/mpeg", "wav": "audio/wav", "ogg": "audio/ogg", "aac": "audio/aac",
            "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "heic": "image/heic"}.get(ext, default)
