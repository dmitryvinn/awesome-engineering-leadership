"""Build a review digest from the deployed library, the public list and publisher feeds."""
import argparse
import difflib
import html
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

from library import inventory, live_catalog, read_catalog, ROW
from published import additions, differences, insert_entries
from reading_directory import reading_directory
from sources import get, normalize, safe_url, scan

FEEDS = {
    "Will Larson": "https://lethain.com/feeds/",
    "LeadDev": "https://leaddev.com/feed",
    "Martin Fowler and contributors": "https://martinfowler.com/feed.atom",
    "The Engineering Manager": "https://www.theengineeringmanager.com/feed/",
}
TOPICS = re.compile(r"(?i)\b(team\w*|manag\w*|lead\w*|tech\w*|productivity|developers?|engineer\w*|"
                    r"culture|architect\w*|platform\w*|staff|org\w*|mentor\w*|strategy|delivery|hiring|incident\w*|feedback|reliability)\b")
REPORT = Path("resource-review")


def feeds(known, today):
    fresh, warnings = [], []
    for name, url in FEEDS.items():
        try:
            status, _, _, body = get(url, 2_000_000)
            if status != 200 or "<!ENTITY" in body.upper():
                raise ValueError("Feed unavailable")
            root = ElementTree.fromstring(body)
            rows = root.findall(".//item") or root.findall("{*}entry")
            if not rows:
                raise ValueError("No entries")
            for item in rows[:30]:
                title = (item.findtext("{*}title") or "").strip()
                link = item.find("{*}link")
                if link is None:
                    continue
                href = (link.get("href") or link.text or "").strip()
                stamp = item.findtext("pubDate") or item.findtext("{*}published") or item.findtext("{*}updated")
                try:
                    dest = safe_url(href)
                    date = (parsedate_to_datetime(stamp) if item.findtext("pubDate")
                            else datetime.fromisoformat(stamp.replace("Z", "+00:00"))).date()
                except (AttributeError, ValueError, TypeError):
                    continue
                if (dest.hostname != urlsplit(url).hostname or not 0 <= (today - date).days <= 90
                        or not TOPICS.search(title) or normalize(href) in known):
                    continue
                fresh.append(dict(title=title[:200], url=href, date=str(date), publisher=name))
                known.add(normalize(href))
        except (OSError, ValueError, ElementTree.ParseError):
            warnings.append(name)
    return sorted(fresh, key=lambda r: r["date"], reverse=True), warnings


def candidates(listed, live):
    """Only propose an exact, unique title + credit match. Never infer an edition."""
    index = defaultdict(list)
    for row in live:
        index[row["title"].casefold()].append(row)
    titles = Counter(r["title"].casefold() for r in listed)
    known = {normalize(r["sourceUrl"]) for r in listed}
    for prior in listed:
        key = prior["title"].casefold()
        if titles[key] != 1 or len(index[key]) != 1:
            continue
        current = index[key][0]
        url = current["sourceUrl"]
        if (prior["author"].casefold() != current["author"].casefold()
                or normalize(url) in known or not safe_url(url).path.strip("/")
                or any(c in url for c in "()[]*'\x60") or safe_url(url).query):
            continue
        known.add(normalize(url))
        yield {"title": prior["title"], "old": prior["sourceUrl"], "new": url}


def recount(text):
    if "\n## Books\n" not in text:
        return text
    intro, rest = text.split("\n## Books\n", 1)
    counts = Counter()
    section, subgroup = "Books", None
    for line in rest.splitlines():
        if line.startswith("## "):
            section, subgroup = line[3:], None
        elif line.startswith("### "):
            subgroup = line[4:].removesuffix(" — Articles")
        elif line.startswith("- ["):
            counts[section] += 1
            if subgroup:
                counts[subgroup] += 1
    size = len(read_catalog(text))
    intro = re.sub(r"(curated list of \*\*)[\d,]+(?=\*\* resources)",
                   lambda m: m[1] + f"{size:,}", intro)
    intro = re.sub(r"^( *- \[([^]]+)\]\(#[^)]*\) )\([\d,]+\)$",
                   lambda m: m[1] + f"({counts[m[2]]})" if m[2] in counts else m[0],
                   intro, flags=re.M)
    return intro + "\n## Books\n" + rest


def updated_readme(text, proposals):
    mapping = {(item["title"], item["old"]): item["new"] for item in proposals}
    result = []
    for line in text.splitlines(keepends=True):
        match = ROW.match(line)
        if match and (new := mapping.get((match[1], match[2]))):
            line = line[:match.start(2)] + new + line[match.end(2):]
        result.append(line)
    return recount("".join(result))


def display(title):
    # External titles are plain text, never interpreted as Markdown or commands.
    return html.escape(re.sub(r"[\x00-\x1f|\x60@<>\[\]*_]", " ", title)[:150])


def report(mode, readme, output):
    today = datetime.now(timezone.utc).date()
    (output / "suggested-links.patch").unlink(missing_ok=True)
    listed = read_catalog(readme)
    catalog = live_catalog()
    live = list(catalog.values())
    docs = {}
    uses, paths, stats = inventory(catalog, docs)
    upcoming = list(additions(listed, live))
    for item in upcoming:
        uses[item["sourceUrl"]].add("New public resource")
    proposals = list(candidates(listed, live))
    metadata, independent = differences(listed, live)
    known = {normalize(r["sourceUrl"]) for r in live + listed}
    recent, warnings = feeds(known, today)
    for item in proposals:
        uses[item["new"]].add("URL candidate")
    for item in independent:
        uses[item["url"]].add(item["title"])
    if mode == "full":
        for item in live + listed:
            uses[item["sourceUrl"]].add(item["title"])
        for url in re.findall(r"^- \[.*?\]\((https://\S+?)\) by ", readme.split("\n## Agent Skills\n")[1], re.M):
            uses[url].add("Agent skills")
    observations = scan(uses)
    counts = Counter(status for status, _ in observations.values())
    approved = [p for p in proposals if observations[p["new"]][0] == "available"]
    accessible = [row for row in upcoming if observations[row["sourceUrl"]][0] == "available"]
    changed = recount(insert_entries(updated_readme(readme, approved), accessible))
    changes = {
        "README.md": (readme, changed),
        "LEARNING-PATHS.md": (Path("LEARNING-PATHS.md").read_text(), reading_directory(docs, catalog)),
    }
    patch = "".join("".join(difflib.unified_diff(
        before.splitlines(True), after.splitlines(True),
        fromfile="a/" + name, tofile="b/" + name, n=2))
        for name, (before, after) in changes.items())
    if patch:
        (output / "suggested-links.patch").write_text(patch)
    shortlist = [(url, row) for url, row in observations.items()
                 if row[0] in ("missing", "review-title", "review-landing-page")]
    summary = [
        "# Engineering leadership resource review", "",
        f"{today} · {mode} · {stats['questions']} questions · {stats['paths']} paths · "
        f"{stats['steps']} steps · {stats['resources']} live resources",
        "", f"Checked the live learning library and compared it with {len(listed)} README entries.",
        "The full monthly run also checks the original URLs of catalog entries and listed skills.",
        "", "## Publisher responses", "", "| Result | URLs |", "| --- | ---: |",
        *[f"| {label} | {count} |" for label, count in sorted(counts.items())], "",
        "A missing URL returned 404 or 410 twice. Access limits, timeouts and redirects need separate judgment.",
        "", f"{len(metadata)} title or credit differences and {len(independent)} list-only entries need comparison.",
        "", "## Review first", "",
    ]
    for url, (result, _) in sorted(shortlist, key=lambda pair: pair[1][0])[:15]:
        summary.append(f"- {result} · {display(sorted(uses[url])[0])} · {display(urlsplit(url).hostname)}")
    if not shortlist:
        summary.append("No repeated missing pages or suspected retirements in this sample.")
    summary += ["", "## Proposed updates", "",
                f"{len(approved)} accessible link alternatives match the same title and credit in the live catalog.",
                f"{len(accessible)} new published readings passed the URL check out of {len(upcoming)} candidate additions.",
        "The artifact proposes updates to reading links, additions, counts and path references. Check the edition before merging."]
    summary.extend(f"- {display(p['title'])} · {urlsplit(p['new']).hostname}" for p in approved[:6])
    summary += ["", "## Recent publisher suggestions", ""]
    for item in recent[:10]:
        summary.append(f"- {item['date']} · {item['publisher']} · {display(item['title'])}")
    if not recent:
        summary.append("No new relevant items found in the accessible feeds over the last 90 days.")
    if warnings:
        summary.append("Feeds that need a retry include " + ", ".join(warnings) + ".")
    title, path = paths[(today.toordinal() // 7) % len(paths)]
    summary += ["", "## Editorial check this week", "", f"[{display(title)}]({path})",
                "", "Compare the first reading with the advice in the lesson. Recheck numbers, product availability and dates.",
                "See the review artifact for the complete URL inventory, affected questions and candidate articles."]
    details = {
        "date": str(today), "scope": mode, "coverage": stats, "counts": counts,
        "reviewPath": path, "recent": recent, "feedWarnings": warnings,
        "suggestedLinks": approved, "changedCreditsOrTitles": metadata, "independentEntries": independent,
        "newResources": [{"title": v["title"], "url": v["sourceUrl"],
                          "result": observations[v["sourceUrl"]][0]} for v in upcoming],
        "sources": [{"url": url, "result": result, "status": code, "usedBy": sorted(uses[url])}
                    for url, (result, code) in observations.items()],
    }
    (output / "report.json").write_text(json.dumps(details, ensure_ascii=False, indent=2) + "\n")
    md = "\n".join(summary) + "\n"
    (output / "review.md").write_text(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as stream:
            stream.write(md)
    if shortlist and os.environ.get("GITHUB_ACTIONS"):
        print(f"::warning::{len(shortlist)} URLs need publisher review. See resource-review/report.json.")
    print(stats, dict(counts), len(approved), "suggested link updates,", len(recent), "recent articles")
    if len(warnings) == len(FEEDS) or counts["available"] + counts["redirect"] < len(observations) / 4:
        raise RuntimeError("Insufficient publisher coverage. Review network failures in the artifact.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scope", choices=("weekly", "full"), default="weekly")
    args = parser.parse_args()
    REPORT.mkdir(exist_ok=True)
    report(args.scope, Path("README.md").read_text(), REPORT)
