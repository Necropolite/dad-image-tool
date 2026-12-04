from __future__ import annotations

from email.message import EmailMessage


import asteris_import

from tests import test_routing


class AsterisImportTests(test_routing.DadImageToolTestCase):
    _paths = test_routing.RoutingTests._paths
    _worker = test_routing.RoutingTests._worker
    _process_watched = test_routing.RoutingTests._process_watched
    url = "https://keystone.asteris.com/#/share/demo/share-request/test-request/share-recipient/test-recipient"

    def make_share(self, *urls):
        email = EmailMessage()
        email.set_content("Medical images have been shared with you by an Asteris customer.\n"
                          "View Images\n" + "\n".join(urls))
        path = self.root / "sample-share.eml"
        path.write_bytes(email.as_bytes())
        return path

    def test_original_style_email_uses_direct_share_not_email_tracker(self):
        email = self.make_share("https://url123.asteris.com/test-tracker", self.url)
        self.assertEqual(asteris_import.share_from_email(email), self.url)

    def test_external_lookalikes_and_ambiguous_links_are_rejected(self):
        for urls in (
            (self.url.replace(".com/", ".com.example.invalid/"),),
            (self.url.replace(".com/", ".com@example.invalid/"),),
            (self.url, self.url.replace("test-request", "another-request")),
        ):
            with self.subTest(urls=urls):
                with self.assertRaisesRegex(ValueError, "single Asteris study"):
                    asteris_import.share_from_email(self.make_share(*urls))

    def test_viewer_completion_imports_only_finished_files_through_watcher(self):
        incoming, _finished, _archive, _attention = self._paths()
        session = self.root / "viewer"
        self.make_image(session / "downloads" / "finished.jpg", image_format="JPEG")
        self.make_image(session / "downloads" / "still-in-progress.jpg", image_format="JPEG")
        (session / "completed.txt").write_text("finished.jpg\n", encoding="utf-8")
        self.assertEqual(asteris_import._copy_downloads(session, incoming), 1)
        summary, _, _, archive, _ = self._process_watched(list(incoming.iterdir()))
        self.assertEqual(summary.converted, 1)
        self.assertEqual(summary.attention_items, 0)
        self.assertEqual([p.name for p in archive.rglob("*.jpg")], ["finished.jpg"])
        self.assertEqual([p.name for p in summary.outputs[0].rglob("*.jpg")], ["finished.jpg"])

    def test_invalid_download_path_does_not_enter_watcher(self):
        incoming, _finished, _archive, _attention = self._paths()
        session = self.root / "viewer"
        session.mkdir()
        (session / "completed.txt").write_text("../outside.jpg\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unsupported filename"):
            asteris_import._copy_downloads(session, incoming)
        self.assertEqual(list(incoming.iterdir()), [])
