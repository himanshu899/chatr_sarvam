"""Make a photo small enough to keep and read. Phones do this themselves, but some cannot open their own camera's photos."""
import io
import threading

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

LONGEST = 1600         # pixels, the same as app/static/camera.js
SMALL = 600 * 1024     # a photo the phone has already made small is less than this
MOST_PIXELS = 60_000_000
_one = threading.Lock()  # an open photo takes much memory, so they are opened one at a time

register_heif_opener()


class NotAPhoto(Exception):
    pass


def small(photo):
    """The photo as a small upright JPEG, or as it was sent if it is small already."""
    if len(photo) <= SMALL and photo.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        return photo
    with _one:
        try:
            with Image.open(io.BytesIO(photo), formats=("JPEG", "PNG", "WEBP", "HEIF")) as image:
                if image.width * image.height > MOST_PIXELS:
                    raise NotAPhoto("too many pixels")
                image.draft("RGB", (LONGEST, LONGEST))  # opens a large JPEG at a smaller size, which saves memory
                image.thumbnail((LONGEST, LONGEST))
                made = io.BytesIO()
                ImageOps.exif_transpose(image).convert("RGB").save(made, "JPEG", quality=85)
                return made.getvalue()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
            raise NotAPhoto(str(error)) from error
