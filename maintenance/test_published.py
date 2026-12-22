import unittest
from pathlib import Path

from library import read_catalog
from published import additions, differences, insert_entries, format_entry
from review import recount


class AlignmentTest(unittest.TestCase):
    def setUp(self):
        self.readme = Path("README.md").read_text()
        self.row = dict(title="Choose an architecture", author="A. Writer", sourceUrl="https://publisher.example.org/article",
                        description="A reader-facing description.", type="article", category="strategy-and-architecture",
                        internalReview="Internal review marker", notes="Must not appear")

    def test_only_public_fields_are_rendered(self):
        self.assertEqual(format_entry(self.row),
                         "- [Choose an architecture](https://publisher.example.org/article) by *A. Writer* — A reader-facing description.")
        for change in [{"title": "Title\n- second link"}, {"author": "<iframe>"}, {"sourceUrl": "file:///tmp/test"}]:
            with self.assertRaises(ValueError):
                format_entry(dict(self.row, **change))

    def test_only_new_and_unique_works_are_proposed(self):
        listed = read_catalog(self.readme)
        rows = [self.row, dict(self.row, title="Different title"), dict(self.row, sourceUrl="https://publisher.example.org/other")]
        self.assertEqual(list(additions(listed, rows)), [self.row])
        new = recount(insert_entries(self.readme, [self.row]))
        self.assertEqual(len(read_catalog(new)), len(listed)+1)
        self.assertEqual(list(additions(read_catalog(new), rows)), [])
        start=new.index("### Strategy & Architecture — Articles")
        self.assertIn(format_entry(self.row), new[start:new.index("\n### ", start+2)])

    def test_compare_public_fields_and_keep_contributions(self):
        extra = dict(self.row, sourceUrl="https://publisher.example.org/second", title="Community item")
        changed, unmatched = differences([self.row, extra], [dict(self.row, author="Co-authors")])
        self.assertEqual(changed[0]["liveCredit"], "Co-authors")
        self.assertEqual(unmatched, [{"title": extra["title"], "url": extra["sourceUrl"]}])
        self.assertNotIn("internalReview", changed[0])

    def test_counts_and_titles(self):
        rows = read_catalog(self.readme)
        self.assertEqual(self.readme, recount(self.readme))
        self.assertEqual(len(set(row["sourceUrl"] for row in rows)), len(rows))
        self.assertEqual(len(set(row["title"].casefold() for row in rows)), len(rows))
