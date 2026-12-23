"""Render only bibliographic fields already available on the public catalog API."""
import re
from collections import defaultdict
from sources import safe_url, normalize

GROUPS = {
    "book": "Books",
    "article": "Articles",
    "video": "Videos",
    "podcast": "Podcasts",
    "course": "Courses & Training",
    "tool": "Tools & Services",
    "community": "Communities",
}
CATEGORIES = {
    "the-leadership-path": "The Leadership Path",
    "people-and-culture": "People & Culture",
    "engineering-operations": "Engineering Operations",
    "strategy-and-architecture": "Strategy & Architecture",
    "business-and-communication": "Business & Communication",
    "delivery-and-communication": "Delivery & Communication",
}


def heading(row):
    if row["type"] == "article":
        return "### " + CATEGORIES[row["category"]] + " — Articles"
    return "## " + GROUPS[row["type"]]


def format_entry(row):
    title, author, description = (row[k].strip() for k in ("title", "author", "description"))
    url = row["sourceUrl"]
    safe_url(url)
    if (not all([title, author, description]) or any(re.search(r"[\x00-\x1f\x7f<>]|\]\(", s)
            for s in (title, author, description)) or any(c in url for c in "()")):
        raise ValueError("Catalog field needs a manual Markdown review.")
    return f"- [{title}]({url}) by *{author}* — {description}"


def additions(listed, catalog):
    """Flag changed works separately. Do not automatically delete independent contributions."""
    titles = {row["title"].casefold() for row in listed}
    urls = {normalize(row["sourceUrl"]) for row in listed}
    for row in catalog:
        key, url = row["title"].casefold(), normalize(row["sourceUrl"])
        if key in titles or url in urls:
            continue
        titles.add(key)
        urls.add(url)
        yield row


def insert_entries(readme, additions):
    buckets = defaultdict(list)
    for row in additions:
        buckets[heading(row)].append(row)
    for key, entries in buckets.items():
        start = readme.index("\n" + key + "\n\n") + len(key) + 3
        end = readme.index("\n\n", start)
        lines = readme[start:end].splitlines()
        for row in sorted(entries, key=lambda r: r["title"].casefold()):
            index = next((n for n, line in enumerate(lines)
                          if line[3:].casefold() > row["title"].casefold()), len(lines))
            lines.insert(index, format_entry(row))
        readme = readme[:start] + "\n".join(lines) + readme[end:]
    return readme


def differences(listed, catalog):
    """Return only public bibliographic differences. Never remove a community entry."""
    originals = {r["sourceUrl"]: r for r in catalog}
    titles = {r["title"].casefold() for r in catalog}
    changed, only_here = [], []
    for prior in listed:
        current = originals.get(prior["sourceUrl"])
        if current:
            if any(prior[key] != current[key] for key in ("title", "author")):
                changed.append({
                    "url": prior["sourceUrl"],
                    "publicTitle": prior["title"], "liveTitle": current["title"],
                    "publicCredit": prior["author"], "liveCredit": current["author"],
                })
        elif prior["title"].casefold() not in titles:
            only_here.append({"url": prior["sourceUrl"], "title": prior["title"]})
    return changed, only_here
