import base64
import io
import re
from typing import Optional, Tuple
from PIL import Image

MAX_SCREENSHOT_BYTES = 2_000_000  # 2 MB decoded image cap
Image.MAX_IMAGE_PIXELS = 4_000_000  # Guard against Pillow decompression bombs

class ScreenshotProcessor:
    @staticmethod
    def clean_base64(raw_image_str: str) -> Tuple[str, str]:
        """
        Extracts clean base64 string and mime type from data URI or raw base64.
        """
        if not raw_image_str:
            return "", "image/png"
        if len(raw_image_str) > 2_800_000:
            raise ValueError("Screenshot payload exceeds maximum allowed size.")

        # Check for data URI prefix e.g. data:image/png;base64,...
        match = re.match(r"data:(image/(?:png|jpeg|jpg|webp));base64,(.+)", raw_image_str)
        if match:
            mime_type = match.group(1)
            b64_data = match.group(2)
            return b64_data, mime_type

        return raw_image_str, "image/png"

    @staticmethod
    def validate_and_inspect(b64_str: str) -> Tuple[bool, Optional[Tuple[int, int]]]:
        """
        Validates Base64 image payload and returns dimensions (width, height).
        """
        try:
            clean_data, _ = ScreenshotProcessor.clean_base64(b64_str)
            if not clean_data:
                return False, None

            img_bytes = base64.b64decode(clean_data, validate=True)
            if len(img_bytes) > MAX_SCREENSHOT_BYTES:
                return False, None
            img = Image.open(io.BytesIO(img_bytes))
            size = img.size
            img.verify()
            return True, size
        except Exception:
            return False, None

screenshot_processor = ScreenshotProcessor()
