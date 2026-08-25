from pathlib import Path

from starlette.datastructures import UploadFile as StarletteUploadFile


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def is_image_upload(filename: str | None, content_type: str | None) -> bool:
    declared = (content_type or "").lower()
    if declared.startswith("image/"):
        return True
    return Path(filename or "").suffix.lower() in IMAGE_SUFFIXES


# Some browsers send Blob parts as application/octet-stream. Normalize only
# known image extensions so the existing endpoint validation remains strict.
_original_content_type = StarletteUploadFile.content_type.fget


def _normalized_content_type(self):
    content_type = _original_content_type(self)
    if content_type == "application/octet-stream" and is_image_upload(self.filename, content_type):
        return "image/png"
    return content_type


StarletteUploadFile.content_type = property(_normalized_content_type)
