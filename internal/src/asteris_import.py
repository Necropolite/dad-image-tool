from __future__ import annotations

from email import policy
from email.parser import BytesParser
from html import unescape
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from uuid import uuid4

import extract_msg

from email_support import is_asteris_share

_SHARE_ROUTE = re.compile(r"/share/[^/?#]+/share-request/[^/?#]+/share-recipient/[^/?#]+/?")
_URL = re.compile(r'https://keystone\.asteris\.com/[^\s<>"\x27]+', re.I)
_FORMATS = {".jpg", ".jpeg", ".png", ".zip"}


def _read_bodies(path: Path) -> list[str]:
    if path.suffix.lower() == ".eml":
        with path.open("rb") as source:
            message = BytesParser(policy=policy.default).parse(source)
        bodies = []
        for part in message.walk():
            if part.get_content_type() not in {"text/plain", "text/html"} or part.get_content_disposition() == "attachment":
                continue
            content = part.get_content()
            if isinstance(content, str):
                bodies.append(content)
        return bodies
    if path.suffix.lower() == ".msg":
        message = extract_msg.openMsg(str(path))
        try:
            raw = (message.body, getattr(message, "htmlBody", None))
            return [value.decode("utf-8", "replace") if isinstance(value, bytes) else value
                    for value in raw if isinstance(value, (str, bytes))]
        finally:
            message.close()
    return []


def share_from_email(path: Path) -> str:
    try:
        bodies = _read_bodies(path)
        links = set()
        for body in bodies:
            if not is_asteris_share(body):
                continue
            for url in _URL.findall(unescape(body)):
                parsed = urlsplit(url)
                if (parsed.scheme == "https" and parsed.netloc.lower() == "keystone.asteris.com" and
                        parsed.path == "/" and not parsed.query and _SHARE_ROUTE.fullmatch(parsed.fragment)):
                    links.add(url)
    except Exception:
        # Provider link can contain recipient-specific access; don't include it in exceptions/logs.
        raise ValueError("The saved email couldn’t be read.") from None
    if len(links) != 1:
        raise ValueError("Save a single Asteris study email as EML or Outlook MSG, then select it here.")
    return links.pop()


def helper_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "asteris-viewer" / "DadImageAsterisViewer.exe"
    return Path(__file__).resolve().parents[2] / "build" / "asteris-viewer" / "DadImageAsterisViewer.exe"


def _copy_downloads(session: Path, incoming: Path) -> int:
    entries = (session / "completed.txt").read_text(encoding="utf-8-sig").splitlines()
    if not entries or len(set(entries)) != len(entries):
        raise ValueError("The viewer did not return a valid download list.")
    staged = session / "ready"
    staged.mkdir()
    for name in entries:
        if Path(name).name != name or ":" in name or Path(name).suffix.lower() not in _FORMATS:
            raise ValueError("The viewer returned an unsupported filename.")
        source = session / "downloads" / name
        if not source.is_file() or source.is_symlink():
            raise ValueError("The viewer did not return a completed download.")
        shutil.copyfile(source, staged / name)
    # Atomic local rename where incoming and its staging directory share the same volume.
    incoming.mkdir(parents=True, exist_ok=True)
    temporary = incoming / f".asteris-staging-{uuid4().hex}"
    try:
        shutil.copytree(staged, temporary)
        temporary.rename(incoming / f"Asteris download {uuid4().hex[:10]}")
    finally:
        if temporary.exists():
            shutil.rmtree(temporary, ignore_errors=True)
    return len(entries)


def preference_file() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "DadImageTool" / "auto-keystone-v1"


def automatic_enabled() -> bool:
    try:
        return preference_file().read_bytes() == b"enabled"
    except OSError:
        return False


def set_automatic_enabled(enabled: bool) -> None:
    marker = preference_file()
    if enabled:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_bytes(b"enabled")
    else:
        marker.unlink(missing_ok=True)


def launch_study(url: str, incoming: Path, *, automatic: bool = False) -> int:
    helper = helper_path()
    if not helper.is_file():
        raise ValueError("The Asteris viewer isn’t installed in this build.")
    parent = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "DadImageTool" / "StudySessions"
    parent.mkdir(parents=True, exist_ok=True)
    session = Path(tempfile.mkdtemp(prefix="asteris-", dir=parent))
    cleaned = False
    try:
        (session / "request.txt").write_text(url, encoding="utf-8")
        command = [str(helper), str(session)]
        if automatic:
            command.append("--auto-jpeg")
        result = subprocess.run(command, check=False, timeout=150 if automatic else None)
        if result.returncode == 1:
            cleaned = True
            return 0
        if result.returncode:
            raise ValueError("The Asteris viewer couldn’t open. Use the original email’s viewer if needed.")
        count = _copy_downloads(session, incoming)
        cleaned = True
        return count
    except Exception:
        if (session / "completed.txt").exists():
            raise ValueError("The downloaded files were saved locally but didn’t import. Contact support before retrying.") from None
        cleaned = True
        raise ValueError("The Asteris viewer couldn’t open. Use the original email’s viewer if needed.") from None
    finally:
        (session / "request.txt").unlink(missing_ok=True)
        if cleaned:
            shutil.rmtree(session, ignore_errors=True)
