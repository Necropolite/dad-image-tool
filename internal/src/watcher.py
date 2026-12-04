from __future__ import annotations

import queue
import threading
from pathlib import Path
from tkinter import BooleanVar, Tk, filedialog, messagebox

import app
import asteris_import
import history_window
import ui_assets
import ui_layout
import update_temp
import updater
from update_ui import UpdateMixin
from version import APP_DISPLAY_NAME, APP_NAME, APP_VERSION
from watcher_processing import ProcessingSummary, process_sources
from watcher_support import (
    APP_ROOT,
    ARCHIVE,
    FINISHED,
    IGNORED_SUFFIXES,
    INCOMING,
    NEEDS_ATTENTION,
    STABLE_CHECKS_REQUIRED,
    ItemFingerprint,
    Observation,
    acquire_single_instance,
    item_fingerprint,
    item_ready_for_processing,
)


class FolderWatcher(UpdateMixin, Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} {APP_VERSION}")
        self.geometry("590x440")
        self.minsize(540, 420)
        ui_assets.apply_window_icon(self)
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.observations: dict[Path, Observation] = {}
        self.blocked_items: dict[Path, ItemFingerprint] = {}
        self.busy = False
        self.asteris_running = False
        self.auto_keystone = BooleanVar(self, value=asteris_import.automatic_enabled())
        self.update_check_running = False
        self._make_folders()
        ui_layout.build_ui(self)
        self.after(1000, self._scan)
        self.after(200, self._drain_events)
        self.after(3000, lambda: self.check_for_updates(silent=True))

    def _make_folders(self) -> None:
        for folder in (INCOMING, FINISHED, ARCHIVE, NEEDS_ATTENTION):
            folder.mkdir(parents=True, exist_ok=True)

    def _scan(self) -> None:
        if not self.busy and not self.asteris_running:
            ready = self._stable_items()
            if ready:
                self.busy = True
                self.progress.start(12)
                self.status.config(text=f"Processing {len(ready)} item(s)...")
                threading.Thread(target=self._process, args=(ready, self.auto_keystone.get()), daemon=True).start()
        self.after(2500, self._scan)

    def _stable_items(self) -> list[Path]:
        try:
            present = {
                path
                for path in INCOMING.iterdir()
                if not path.name.startswith(".") and path.suffix.lower() not in IGNORED_SUFFIXES
            }
        except OSError:
            return []

        for missing in set(self.observations) - present:
            self.observations.pop(missing, None)
        for missing in set(self.blocked_items) - present:
            self.blocked_items.pop(missing, None)

        ready: list[Path] = []
        for path in sorted(present, key=lambda item: item.name.casefold()):
            try:
                fingerprint = item_fingerprint(path)
            except OSError:
                self.observations.pop(path, None)
                continue
            if fingerprint is None:
                self.observations.pop(path, None)
                continue

            blocked = self.blocked_items.get(path)
            if blocked is not None:
                if blocked == fingerprint:
                    continue
                self.blocked_items.pop(path, None)

            previous = self.observations.get(path)
            if previous is None or previous.fingerprint != fingerprint:
                self.observations[path] = Observation(fingerprint=fingerprint)
                continue

            previous.unchanged_checks += 1
            if previous.unchanged_checks >= STABLE_CHECKS_REQUIRED:
                if item_ready_for_processing(path):
                    ready.append(path)
                    self.observations.pop(path, None)
                else:
                    # A writer can pause without changing size/mtime. Require a
                    # new full stability window before probing the source again.
                    previous.unchanged_checks = 0
        return ready

    def _process(self, items: list[Path], auto_keystone: bool) -> None:
        self.events.put(("done", process_sources(self, items, automatic_keystone=auto_keystone)))

    def _send_status(self, text: str) -> None:
        self.events.put(("status", text))

    def toggle_automatic_keystone(self) -> None:
        requested = self.auto_keystone.get()
        if requested and not messagebox.askyesno(
            "Enable automatic Keystone imports?",
            "When you drop a saved Asteris Keystone email, the app will open its study link "
            "and download JPEGs. Opening a link can accept Asteris's terms. Enable this only "
            "if you agree to those terms and are authorized to access the studies you drop. "
            "You can turn it off here at any time.",
            parent=self,
        ):
            self.auto_keystone.set(False)
            return
        try:
            asteris_import.set_automatic_enabled(requested)
        except OSError:
            self.auto_keystone.set(asteris_import.automatic_enabled())
            messagebox.showwarning("Automatic Keystone imports", "This preference could not be saved.", parent=self)

    def open_asteris_email(self) -> None:
        if self.asteris_running or self.busy:
            return
        filename = filedialog.askopenfilename(
            parent=self, title="Select the saved Asteris email",
            initialdir=str(NEEDS_ATTENTION),
            filetypes=[("Saved email", "*.eml *.msg")],
        )
        if not filename:
            return
        try:
            url = asteris_import.share_from_email(Path(filename))
        except ValueError as exc:
            messagebox.showwarning("Open Asteris Email", str(exc), parent=self)
            return
        if not messagebox.askyesno(
            "Open Asteris study",
            "Open this study in Asteris? The email says opening it accepts Asteris’s terms. "
            "Choose JPEG in the study viewer, then select Import downloads.",
            parent=self,
        ):
            return
        self.asteris_running = True
        self._send_status("Opening Asteris study...")

        def run() -> None:
            try:
                count = asteris_import.launch_study(url, INCOMING)
                self.events.put(("asteris-result", (count, None)))
            except Exception as exc:
                message = str(exc) if isinstance(exc, ValueError) else "The study could not be imported."
                self.events.put(("asteris-result", (0, message)))

        threading.Thread(target=run, daemon=True).start()

    def show_history(self) -> None:
        history_window.show_history(self, APP_ROOT)

    def _drain_events(self) -> None:
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "status":
                    self.status.config(text=str(value))
                elif kind == "done":
                    self._finish(value)
                elif kind == "asteris-result":
                    self.asteris_running = False
                    count, error = value
                    if error:
                        self.status.config(text="Asteris import did not complete.")
                        messagebox.showwarning("Asteris import", error, parent=self)
                    elif count:
                        self.status.config(text="Downloaded files are ready for conversion.")
                    else:
                        self.status.config(text="Asteris viewer closed without importing.")
                elif kind == "update-result":
                    info, silent, error = value
                    self._finish_update_check(info, silent, error)
                elif kind == "update-install-started":
                    self.destroy()
                    return
                elif kind == "update-install-error":
                    self._handle_update_install_error()
        except queue.Empty:
            pass
        self.after(200, self._drain_events)

    def _finish(self, summary: ProcessingSummary) -> None:
        self.busy = False
        self.progress.stop()
        if summary.converted > 0:
            self.status.config(text=f"Done. {summary.converted} JPEG picture(s) saved.")
            if len(summary.outputs) == 1:
                app.open_path(summary.outputs[0])
            elif summary.outputs:
                app.open_path(FINISHED)
        else:
            self.status.config(text="No pictures were converted. Check Needs Attention.")

        if summary.attention_items:
            messagebox.showwarning(
                APP_DISPLAY_NAME,
                f"{summary.attention_items} item(s) need attention. The originals were kept in the Needs Attention folder.",
            )


def show_already_running_message() -> None:
    root = Tk()
    root.withdraw()
    ui_assets.apply_window_icon(root)
    messagebox.showinfo(APP_DISPLAY_NAME, f"{APP_NAME} is already running.", parent=root)
    root.destroy()


def main() -> None:
    if not acquire_single_instance():
        show_already_running_message()
        return
    update_temp.cleanup_update_temp_dirs()
    updater.cleanup_stale_update_files()
    FolderWatcher().mainloop()


if __name__ == "__main__":
    main()
