"""Offline fixtures for the public reading appendix."""

import unittest

from reading_directory import reading_directory

SITE = "https://engleader.dev"
PATH = SITE + "/api/paths/leading-a-team.md"
TOPIC = SITE + "/api/topics/feedback.md"
PAGE = SITE + "/learning-paths/leading-a-team"
CATALOG = {"book": {"sourceUrl": "https://books.example/manager", "description": "Private field"}}


class DirectoryTest(unittest.TestCase):
    def test_only_titles_and_links_with_all_contexts(self):
        shared = "https://reading.example/discussions"
        path = (
            "# Leading a team\n\nPrivate paragraph\n"
            f"[Open this step]({PAGE}#learning-module-card-3)\n"
            f"- [Discussions]({shared}) by A Person — Private explanation\n"
            "- [Manager](https://books.example/manager)\n"
            f"[Open this step]({PAGE}#learning-module-card-4)\n"
            f"**Start with** [Discussions with examples]({shared}). Private introduction\n"
            "**Start with** [Workshop](https://reading.example/group). Private activity\n"
        )
        topic = (
            "# Give feedback\n"
            f"- [Example · Discussions]({shared}) — Private citation note\n"
            f"- [A local link]({SITE}/guide/feedback)\n"
            "Private directions [more](https://outside.example/prose)\n"
        )
        result = reading_directory({PATH: path, TOPIC: topic}, CATALOG)
        self.assertIn(f"[Leading a team]({PAGE})", result)
        self.assertIn("2 source links", result)
        self.assertEqual(result.count(shared), 1)
        line = next(line for line in result.splitlines() if shared in line)
        self.assertIn("[Discussions]", line)
        self.assertIn(f"({PAGE}#learning-module-card-3)", line)
        self.assertIn(f"({SITE}/guide/feedback)", line)
        self.assertIn(f"({PAGE}#learning-module-card-4)", result)
        for forbidden in ("books.example", "Private", "A Person", "outside.example", "/api/"):
            self.assertNotIn(forbidden, result)
        self.assertEqual(
            result, reading_directory({TOPIC: topic, PATH: path}, list(CATALOG.values()))
        )

    def test_exact_urls_and_escaped_markdown(self):
        first = "https://reading.example/watch?v=one&lang=en"
        other = "https://reading.example/watch?v=two&lang=en"
        parens = "https://reading.example/a_(b)#part"
        doc = (
            "# A & B\n"
            f"- [One]({first})\n- [Two]({other})\n"
            f"- [Literal \\[tag\\] *text*](<{parens}>)\n"
            "- [@person <x>](https://books.example/manager/)\n"
        )
        result = reading_directory({PATH: doc}, CATALOG)
        for url in (first, other, parens, "https://books.example/manager/"):
            self.assertEqual(result.count(url), 1)
        self.assertIn(f"](<{parens}>)", result)
        self.assertIn("[Literal \\[tag\\] \\*text\\*]", result)
        self.assertNotIn("@person", result)
        self.assertNotIn("<x>", result)

    def test_one_link_per_path_and_stable_order(self):
        second = SITE + "/api/paths/architecture.md"
        result = reading_directory({
            PATH: "# Leading a team\n- [Zulu](https://read.example/z)\n",
            second: "# Architecture\n- [Zoo](https://read.example/z)\n- [Alpha](https://read.example/a)\n",
        }, CATALOG)
        self.assertLess(result.index("[Architecture]"), result.index("[Leading a team]"))
        self.assertLess(result.index("[Alpha]"), result.index("[Zoo]"))
        shared = next(line for line in result.splitlines() if "[Zoo]" in line)
        self.assertIn("[Architecture]", shared)
        self.assertIn("[Leading a team]", shared)
        self.assertTrue(result.endswith("\n"))

    def test_rejects_invalid_inputs_and_unexpected_origins(self):
        for documents in (
            {}, {TOPIC: "# Topic"},
            {"https://elsewhere.example/api/paths/team.md": "# Topic"},
            {SITE + "/api/paths/../team.md": "# Bad path"},
            {PATH: "No heading"},
            {PATH: "# Team\n[Open this step](https://other.example/example)"},
            {PATH: "# Team\n[Open this step](" + PAGE + "#learning-module-card-4-injected)"},
            {PATH: "# Team\n- [Missing](broken"},
        ):
            with self.subTest(documents=documents), self.assertRaises(ValueError):
                reading_directory(documents, CATALOG)
        with self.assertRaises(ValueError):
            reading_directory({PATH: "# Team"}, {})

    def test_rejects_unsafe_source_urls(self):
        for url in (
            "http://reading.example/article", "https://127.0.0.1/path",
            "https://private.internal/example", "https://user@reading.example/",
            "https://reading.example:8443/", "javascript:alert(1)",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                reading_directory({PATH: f"# Team\n- [Source]({url})\n"}, CATALOG)

    def test_no_extra_sources(self):
        result = reading_directory({PATH: "# Team\n- [Book](https://books.example/manager)"}, CATALOG)
        self.assertNotIn("Additional readings", result)
        self.assertNotIn("books.example", result)


if __name__ == "__main__":
    unittest.main()
