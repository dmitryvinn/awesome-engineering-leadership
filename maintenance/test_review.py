import json
import unittest
from pathlib import Path
from unittest.mock import patch

import library
import review
import sources


class ReviewTest(unittest.TestCase):
    def test_directory_and_proposals(self):
        entries = library.read_catalog(Path("README.md").read_text())
        self.assertGreater(len(entries), 1000)
        original = dict(title="Team Planning", author="A. Writer", sourceUrl="https://example.org/old")
        current = dict(original, sourceUrl="https://example.org/new")
        rows = list(review.candidates([original], [current]))
        text = ("- [Team Planning](https://example.org/old) by *A. Writer* — See https://example.org/old.\n"
                "- [Other](https://example.org/old) by *Another* — No change.\n")
        self.assertEqual(review.updated_readme(text, rows), text.replace("/old", "/new", 1))
        for alternative in [dict(current, author="Someone else"), dict(current, sourceUrl="https://example.org/"),
                            dict(current, sourceUrl="https://example.org/?a=1"), original]:
            self.assertFalse(list(review.candidates([original], [alternative])))
        self.assertFalse(list(review.candidates([original], [current, current])))

    def test_counts_are_idempotent(self):
        original = Path("README.md").read_text()
        updated = review.recount(original)
        self.assertEqual(updated, review.recount(updated))
        self.assertEqual(library.read_catalog(original), library.read_catalog(updated))
        self.assertIn(f"**{len(library.read_catalog(original)):,}** resources", updated)

    def test_short_links_and_markdown(self):
        self.assertEqual(library.external_links(
            "[a](https://one.example/doc) [b](<https://two.example/a(b)>) [read](https://engleader.dev/guide)"),
            {"https://one.example/doc", "https://two.example/a(b)"})
        with self.assertRaises(ValueError):
            library.lesson_index({"questions": [], "total": 0})
        with patch("library.document", return_value=json.dumps(dict(resources=[], total=300, page=1))):
            with self.assertRaises(ValueError):
                library.live_catalog()

    def test_targets(self):
        for u in ["https://127.0.0.1/", "https://[::1]/", "http://example.org/",
                  "https://me:secret@example.org", "https://example.org:8443/", "https://metadata.internal/"]:
            with self.assertRaises(ValueError):
                sources.safe_url(u)

    @patch("sources.time.sleep")
    @patch("sources.get")
    def test_availability_is_not_inferred_from_one_failure(self, fetch, _):
        url = "https://example.org/article"
        missing = 404, "text/html", url, ""
        ok = 200, "text/html", url, "<title>Article</title>"
        fetch.side_effect = [missing, ok, missing, missing,
                             (403, "text/html", url, ""), (200, "text/html", url, "<title>Course (Deactivated)</title>")]
        for expected in ["available", "missing", "restricted", "review-title"]:
            self.assertEqual(sources.observe(url)[0], expected)

    @patch("sources.get", return_value=(429, "text/html", "", ""))
    def test_pause_on_rate_limit(self, fetch):
        urls = ["https://example.org/a", "https://example.org/b"]
        result = sources.scan(urls)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(result[urls[1]][0], "deferred")
