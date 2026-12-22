"""Inventory the public library, including readings outside the README."""
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from sources import SITE, document, safe_url

LINK = re.compile(r"\]\((?:<(https://[^>]+)>|(https://[^\s)]+))\)")
ROW = re.compile(r"^- \[(.*?)\]\((\S+?)\) by [*_](.+?)[*_](?= — |$)")


def read_catalog(text):
    section = text.split("\n## Books\n", 1)[1].split("\n## Agent Skills\n", 1)[0]
    entries = []
    for line in section.splitlines():
        if line.startswith("- ["):
            match = ROW.match(line)
            if not match:
                raise ValueError("Cannot parse a README resource. Check its Markdown.")
            entries.append(dict(zip(("title", "sourceUrl", "author"), match.groups())))
    if not entries:
        raise ValueError("Empty README resource directory")
    return entries


def live_catalog():
    total = None
    rows = {}
    for page in range(1, 201):
        endpoint = SITE + "/api/resources?limit=50&page=" + str(page)
        data = json.loads(document(endpoint, "application/json"))
        if total is None:
            total = data["total"]
        if data["page"] != page or data["total"] != total or not data["resources"]:
            raise ValueError("Catalog paging changed during the run")
        for item in data["resources"]:
            if item["slug"] in rows or not item["title"]:
                raise ValueError("Duplicate or unnamed catalog item")
            safe_url(item["sourceUrl"])
            rows[item["slug"]] = item
        if data["next"] is None:
            break
    if len(rows) != total or total < 1000:
        raise ValueError("Incomplete live catalog")
    return rows


def lesson_index(manifest):
    answers = manifest["questions"]
    if len(answers) != manifest["total"] or len(answers) < 100:
        raise ValueError("Incomplete question directory")
    documents, short = defaultdict(list), set()
    for item in answers:
        parts = urlsplit(item["url"])
        if not re.fullmatch(r"/(guide|learning-paths)/[a-z0-9-]+", parts.path):
            raise ValueError("Unexpected lesson address")
        if not item["url"].startswith(SITE + "/") or not re.fullmatch(
                re.escape(SITE) + r"/api/questions/[\w-]+\.md", item["answerUrl"]):
            raise ValueError("Unexpected question URL")
        short.add(item["answerUrl"])
        kind = "paths" if item["kind"] == "path" else "topics"
        documents[f"{SITE}/api/{kind}/{parts.path.split('/')[-1]}.md"].append(item)
    if len(short) != len(answers) or len(set(i["question"] for i in answers)) != len(answers):
        raise ValueError("Repeated question or answer address")
    return documents


def external_links(markdown):
    return {first or second for first, second in LINK.findall(markdown)
            if not (first or second).startswith(SITE + "/")}


def inventory(catalog, documents=None):
    index = json.loads(document(SITE + "/api/questions", "application/json"))
    groups = lesson_index(index)
    home = document(SITE + "/", "text/html")
    picks = set(re.findall(r'href="/resources/([a-z0-9-]+)"', home))
    if not picks or not picks.issubset(catalog):
        raise ValueError("Homepage picks missing from the live inventory")
    uses = defaultdict(set)
    for slug in picks:
        uses[catalog[slug]["sourceUrl"]].add("Homepage")
    paths = []
    steps = 0

    def read(url):
        return document(url, "text/markdown")

    with ThreadPoolExecutor(max_workers=3) as pool:
        for (url, questions), text in zip(groups.items(), pool.map(read, groups)):
            if documents is not None:
                documents[url] = text
            heading = questions[0]["title"]
            if "/paths/" in url:
                count = text.count("[Open this step](")
                if not count or count != text.count("**Start with**"):
                    raise ValueError("Step missing its first reading in " + url)
                paths.append((heading, url))
                steps += count
            for item in questions:
                if item["question"] not in text or item["url"] not in text:
                    raise ValueError("Question missing from its full reading at " + url)
            for source in external_links(text):
                uses[source].add(heading)
        for item, text in zip(index["questions"], pool.map(read, [i["answerUrl"] for i in index["questions"]])):
            refs = external_links(text)
            introduction = text.partition("\n## Sources")[0].strip()
            if (not introduction.startswith("# " + item["question"] + "\n\n") or len(refs) < 2
                    or len(introduction.split("\n", 1)[1].strip()) < 50
                    or item["url"] not in text):
                raise ValueError("Incomplete cited answer at " + item["answerUrl"])
            for source in refs:
                uses[source].add(item["question"])
    if len(paths) < 13 or steps < 64 or len(uses) < 300:
        raise ValueError("Learning inventory is smaller than the release baseline")
    return uses, sorted(paths), dict(resources=len(catalog), questions=index["total"],
                                    paths=len(paths), steps=steps, featured=len(picks),
                                    priority_sources=len(uses))
