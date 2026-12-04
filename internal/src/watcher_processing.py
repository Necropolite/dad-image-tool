from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import app
import asteris_import
import history
from watcher_support import (
    APP_ROOT,
    ARCHIVE,
    FINISHED,
    NEEDS_ATTENTION,
    ItemFingerprint,
    item_fingerprint,
    move_target,
)


class Worker(Protocol):
    blocked_items: dict[Path, ItemFingerprint]

    def _send_status(self, text: str) -> None: ...


@dataclass
class ProcessingSummary:
    converted: int = 0
    attention_items: int = 0
    outputs: list[Path] = field(default_factory=list)


def _convert_source(worker: Worker, source: Path, output_dir: Path, automatic_keystone: bool):
    url = None
    if automatic_keystone and asteris_import.automatic_enabled() and source.suffix.lower() in {".eml", ".msg"}:
        try:
            url = asteris_import.share_from_email(source)
        except ValueError:
            pass  # Ordinary attachments and unsupported links stay on the normal path.
    if not url:
        return app.process_items([str(source)], FINISHED, worker._send_status, output_dir=output_dir)

    with tempfile.TemporaryDirectory(prefix=".keystone-", dir=APP_ROOT) as scratch:
        stage = Path(scratch)
        # Real attached pictures take precedence over links, including mixed emails.
        attached = stage / "attached"
        direct = app.process_items([str(source)], FINISHED, worker._send_status, output_dir=attached)
        if direct.converted:
            attached.rename(app.unique_path(output_dir / "Email JPEGs", is_dir=True))
            direct.output_dir = output_dir
            return direct
        worker._send_status("Downloading JPEGs from Keystone...")
        inbox = stage / "download"
        if not asteris_import.launch_study(url, inbox, automatic=True):
            raise ValueError("Keystone did not return any JPEGs. Try opening the saved email manually.")
        archives = [p for p in inbox.rglob("*") if p.is_file() and p.suffix.lower() == ".zip"]
        if len(archives) != 1:
            raise ValueError("Keystone did not return one complete JPEG archive.")
        ready = stage / "converted"
        ready.mkdir()
        result = app.process_items([str(archives[0])], FINISHED, worker._send_status, output_dir=ready)
        if result.errors or not result.converted:
            result.converted = 0
            return result
        images = [file for file in ready.rglob("*") if file.is_file() and file.suffix.lower() in {".jpg", ".jpeg"}]
        if len(images) != result.converted:
            raise ValueError("The Keystone JPEGs could not all be saved.")
        archive_folder = app.unique_path(ARCHIVE / "Keystone JPEG download", is_dir=True)
        archive_folder.mkdir(parents=True)
        shutil.move(str(archives[0]), str(archive_folder / "Keystone images.zip"))
        # Stage the whole study off the watch folder; publish a single folder on the same volume.
        ready.rename(app.unique_path(output_dir / "Keystone JPEGs", is_dir=True))
        result.output_dir = output_dir
        return result


def process_sources(worker: Worker, items: list[Path], *, automatic_keystone: bool = False) -> ProcessingSummary:
    summary = ProcessingSummary()
    if not items:
        return summary

    batch_output_dir = app.create_output_dir(FINISHED)

    for index, source in enumerate(items, start=1):
        worker._send_status(f"Processing item {index} of {len(items)}: {source.name}")
        try:
            result = _convert_source(worker, source, batch_output_dir, automatic_keystone)
        except Exception as exc:
            result = app.JobResult(errors=[f"Unexpected processing error: {app.friendly_error(exc)}"])

        destination = ARCHIVE if result.converted > 0 and not result.errors else NEEDS_ATTENTION
        try:
            move_target(source, destination)
        except Exception as exc:
            result.errors.append(f"Could not move the original file: {app.friendly_error(exc)}")
            if source.exists() and destination != NEEDS_ATTENTION:
                try:
                    move_target(source, NEEDS_ATTENTION)
                except Exception:
                    _block_source(worker, source)
            elif source.exists():
                _block_source(worker, source)

        try:
            history.record_job(
                APP_ROOT,
                source_names=[source.name],
                converted=result.converted,
                errors=result.errors,
                output_folder=result.output_dir,
            )
        except Exception:
            worker._send_status("The job finished, but its history could not be saved.")

        summary.converted += result.converted
        if result.errors or result.converted == 0:
            summary.attention_items += 1

    if summary.converted > 0:
        summary.outputs.append(batch_output_dir)
    else:
        shutil.rmtree(batch_output_dir, ignore_errors=True)

    return summary


def _block_source(worker: Worker, source: Path) -> None:
    try:
        worker.blocked_items[source] = item_fingerprint(source) or ItemFingerprint(0, 0, 0)
    except OSError:
        pass
