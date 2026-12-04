from contextlib import ExitStack
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image
import asteris_import as keystone
import watcher_processing as processing


class DropWorker:
    def __init__(self):
        self.blocked_items = {}

    def _send_status(self, text):
        pass


class KeystoneDrop(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        self.root = Path(self.resources.enter_context(tempfile.TemporaryDirectory()))
        for name in ("APP_ROOT", "ARCHIVE", "FINISHED", "NEEDS_ATTENTION"):
            folder = self.root if name == "APP_ROOT" else self.root / name
            folder.mkdir(exist_ok=True)
            self.resources.enter_context(patch.object(processing, name, folder))
        self.marker = self.root / "keystone-config"
        self.resources.enter_context(patch.object(keystone, "preference_file", lambda: self.marker))

    def email(self, domain="keystone.asteris.com"):
        msg = EmailMessage()
        msg.set_content(
            "Medical images have been shared with you by an Asteris customer.\nView Images\n"
            f"https://{domain}/#/share/a/share-request/b/share-recipient/c"
        )
        f = self.root / "new-clinic.eml"
        f.write_bytes(msg.as_bytes())
        return f

    def test_enabled_drop_produces_jpegs_and_archives_both_sources(self):
        source = self.email()
        keystone.set_automatic_enabled(True)

        def export(url, inbox, *, automatic):
            self.assertTrue(automatic)
            payload = inbox / "downloaded"
            payload.mkdir(parents=True)
            with zipfile.ZipFile(payload / "export.zip", "w") as bundle:
                for i in range(4):
                    image = self.root / f"image-{i}.jpg"
                    Image.new("RGB", (20, 20), (i*40, 0, 0)).save(image)
                    bundle.write(image, image.name)
            return 1

        with patch.object(keystone, "launch_study", side_effect=export) as run:
            result = processing.process_sources(DropWorker(), [source], automatic_keystone=True)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(result.converted, 4)
        self.assertEqual(len(list(processing.FINISHED.rglob("*.jpg"))), 4)
        self.assertEqual(len(list(processing.ARCHIVE.rglob("*.zip"))), 1)
        self.assertEqual(len(list(processing.ARCHIVE.rglob("*.eml"))), 1)
        self.assertEqual(result.attention_items, 0)

    def test_disabled_not_opened_even_if_previous_scan_was_enabled(self):
        source = self.email()
        self.assertFalse(keystone.automatic_enabled())
        keystone.set_automatic_enabled(True)
        keystone.set_automatic_enabled(False)
        with patch.object(keystone, "launch_study") as run:
            result = processing.process_sources(DropWorker(), [source], automatic_keystone=True)
        run.assert_not_called()
        self.assertEqual(result.attention_items, 1)
        self.assertTrue((processing.NEEDS_ATTENTION / source.name).exists())

    def test_lookalike_is_not_opened(self):
        keystone.set_automatic_enabled(True)
        with patch.object(keystone, "launch_study") as run:
            processing.process_sources(DropWorker(), [self.email("keystone.asteris.com.example")], automatic_keystone=True)
        run.assert_not_called()

    def test_failed_export_keeps_email_and_publishes_no_jpegs(self):
        source = self.email()
        keystone.set_automatic_enabled(True)
        with patch.object(keystone, "launch_study", side_effect=ValueError("JPEG export unavailable.")):
            result = processing.process_sources(DropWorker(), [source], automatic_keystone=True)
        self.assertEqual(result.converted, 0)
        self.assertEqual(result.attention_items, 1)
        self.assertTrue((processing.NEEDS_ATTENTION / source.name).exists())
        self.assertEqual(list(processing.FINISHED.rglob("*.jpg")), [])

    def test_attached_jpeg_wins_over_a_study_link(self):
        source = self.email()
        msg = BytesParser(policy=policy.default).parsebytes(source.read_bytes())
        with io.BytesIO() as image:
            Image.new("RGB", (18, 18), (5, 20, 42)).save(image, format="JPEG")
            msg.add_attachment(image.getvalue(), maintype="image", subtype="jpeg", filename="actual.jpg")
        source.write_bytes(msg.as_bytes())
        keystone.set_automatic_enabled(True)
        with patch.object(keystone, "launch_study") as run:
            result = processing.process_sources(DropWorker(), [source], automatic_keystone=True)
        run.assert_not_called()
        self.assertEqual(result.converted, 1)
        self.assertEqual(result.attention_items, 0)
