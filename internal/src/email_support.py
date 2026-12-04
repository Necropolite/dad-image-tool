from __future__ import annotations

from email import policy
from html import unescape
import re
from email.parser import BytesParser
from pathlib import Path
from typing import Callable

BudgetCallback = Callable[[int], None]

_SUPPORTED_IMAGE_EXTENSIONS = {
    "jpeg": ".jpg",
    "jpg": ".jpg",
    "png": ".png",
    "webp": ".webp",
    "heic": ".heic",
    "heif": ".heif",
    "tiff": ".tiff",
    "tif": ".tif",
    "bmp": ".bmp",
    "x-ms-bmp": ".bmp",
}
_SUPPORTED_SUFFIXES = set(_SUPPORTED_IMAGE_EXTENSIONS.values()) | {".jpeg"}


ASTERIS_DOWNLOAD_HINT = (
    "These radiographs are linked, not attached. In the original email, choose View Images. "
    "Download the JPEGs, then drop the JPEGs or their ZIP into Dad Image Tool. "
    "Keep DICOM originals in the radiograph viewer."
)


def is_asteris_share(body: object) -> bool:
    if not isinstance(body, str):
        return False
    normalized = " ".join(unescape(re.sub(r"<[^>]*>", " ", body)).casefold().split())
    return "medical images have been shared with you by an asteris customer" in normalized and "view images" in normalized


def is_asteris_outlook_decoration(filename: str | None, inline: bool, size: int) -> bool:
    # A forwarded Outlook message may carry a tiny Word-rendered graphic, not a radiograph.
    return bool(inline and filename and size <= 4096 and re.fullmatch(r"~wrd[0-9a-f]+\.jpe?g", filename, re.I))


def _eml_is_asteris_share(message) -> bool:
    for part in message.walk():
        if part.get_content_type() not in {"text/plain", "text/html"} or part.get_content_disposition() == "attachment":
            continue
        try:
            if is_asteris_share(part.get_content()):
                return True
        except (LookupError, UnicodeError, ValueError):
            continue
    return False


def extract_eml_images(source: Path, destination: Path, budget_add: BudgetCallback) -> list[Path]:
    """Extract supported inline and attached MIME images from an EML message in message order."""
    destination.mkdir(parents=True, exist_ok=False)

    try:
        with source.open("rb") as message_file:
            message = BytesParser(policy=policy.default).parse(message_file)
    except Exception as exc:
        raise ValueError("the email message could not be opened") from exc

    linked_radiographs = _eml_is_asteris_share(message)
    extracted: list[Path] = []
    sequence = 1

    for part in message.walk():
        if part.is_multipart() or part.get_content_maintype().lower() != "image":
            continue

        subtype = part.get_content_subtype().lower()
        default_suffix = _SUPPORTED_IMAGE_EXTENSIONS.get(subtype)
        filename = part.get_filename()
        filename_suffix = Path(filename).suffix.lower() if filename else ""

        if filename_suffix in _SUPPORTED_SUFFIXES:
            suffix = ".jpg" if filename_suffix == ".jpeg" else filename_suffix
        elif default_suffix is not None:
            suffix = default_suffix
        else:
            continue

        try:
            payload = part.get_payload(decode=True)
        except Exception as exc:
            raise ValueError("an embedded email picture could not be decoded") from exc

        if not isinstance(payload, (bytes, bytearray)) or not payload:
            continue
        if linked_radiographs and is_asteris_outlook_decoration(
            filename, bool(part.get('Content-ID')) or part.get_content_disposition() == 'inline', len(payload)
        ):
            continue
        image_bytes = bytes(payload)
        budget_add(len(image_bytes))

        leaf_name = _image_leaf_name(filename, part.get("Content-ID"), sequence, suffix)
        target = destination / f"{sequence:03d}-{leaf_name}"
        target.write_bytes(image_bytes)
        extracted.append(target)
        sequence += 1

    if linked_radiographs and not extracted:
        raise ValueError(ASTERIS_DOWNLOAD_HINT)
    return extracted


def _image_leaf_name(filename: str | None, content_id: str | None, sequence: int, suffix: str) -> str:
    if filename:
        stem = Path(filename).stem
    elif content_id:
        stem = str(content_id).strip().strip("<>")
        stem = Path(stem).stem
    else:
        stem = f"image{sequence}"

    cleaned = _safe_leaf_name(stem)
    return f"{cleaned}{suffix}"


def _safe_leaf_name(value: str) -> str:
    forbidden = '<>:"/\\|?*'
    cleaned = "".join("_" if character in forbidden or ord(character) < 32 else character for character in value)
    cleaned = cleaned.strip(" .")
    return cleaned[:150] or "image"
