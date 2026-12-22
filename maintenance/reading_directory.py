"""Render LEARNING-PATHS.md from the public library responses, without network or file I/O."""

import re
from collections import defaultdict
from collections.abc import Mapping
from html import escape
from urllib.parse import urlsplit

from sources import SITE, safe_url

_DOCUMENT = re.compile(re.escape(SITE) + r"/api/(paths|topics)/([a-z0-9-]+)\.md")
_STEP = re.compile(r"\[Open this step\]\((https://[^)]+)\)")
# Only the first link in an explicit source row is a reading. Ignore prose,
# exercises, navigation and any other links embedded in editorial guidance.
_SOURCE = re.compile(
    r"(?:- |\*\*Start with\*\* )\[((?:\\[\\\[\]]|[^\[\]\\])+)\]"
    r"\((?:<([^<>]+)>|([^\s()]+))\)"
)


def _label(text):
    if not text.strip() or len(text) > 300 or re.search(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", text):
        raise ValueError("Invalid public reading title")
    text = re.sub(r"\\([\\\[\]])", r"\1", text.strip())
    text = escape(text, quote=False).replace("@", "&#64;")
    return re.sub(r"([\\\[\]_*~|\x60])", r"\\\1", text)


def _link(title, url):
    # Preserve query strings and fragments, including YouTube video IDs.
    target = f"<{url}>" if "(" in url or ")" in url else url
    return f"[{title}]({target})"


def reading_directory(documents, catalog):
    """Return Markdown for a mapping of public path/topic .md URLs to text.

    catalog accepts live_catalog()'s slug mapping or an iterable of public rows.
    A source occurs once by exact URL. Within each path, link its first step.
    """
    rows = catalog.values() if isinstance(catalog, Mapping) else catalog
    listed = {row["sourceUrl"] for row in rows}
    if not listed or not all(isinstance(url, str) and url for url in listed):
        raise ValueError("Expected public catalog sources")

    paths = {}
    titles = {}
    mentions = defaultdict(dict)
    for address, markdown in documents.items():
        match = _DOCUMENT.fullmatch(address)
        if not match or not markdown.startswith("# "):
            raise ValueError("Expected a public learning path or topic")
        kind, slug = match.groups()
        is_path = kind == "paths"
        page = SITE + ("/learning-paths/" if is_path else "/guide/") + slug
        heading, *lines = markdown.splitlines()
        name = _label(heading[2:])
        if is_path:
            paths[page] = name
        target = page
        for line in lines:
            if line.startswith("[Open this step]"):
                step = _STEP.fullmatch(line)
                if not is_path or not step or not re.fullmatch(
                    re.escape(page) + r"#learning-module-card-\d+", step[1]
                ):
                    raise ValueError("Invalid step destination in " + address)
                target = step[1]
                continue
            if not line.startswith(("- [", "**Start with** [")):
                continue
            source = _SOURCE.match(line)
            if not source:
                raise ValueError("Unreadable source link in " + address)
            title, wrapped, bare = source.groups()
            url = wrapped or bare
            if url in listed or url.startswith(SITE + "/"):
                continue
            safe_url(url)
            if urlsplit(url).hostname == urlsplit(SITE).hostname:
                continue
            label = _label(title)
            # A citation can include an author prefix or book subtitle that
            # the same source's shorter reading-list title omits.
            titles[url] = min(label, titles.get(url, label), key=lambda t: (len(t), t.casefold(), t))
            mentions[url].setdefault(page, (name, target))

    if not paths:
        raise ValueError("No public learning paths")
    output = ["# Engineering leadership learning paths", "",
              f"Choose one of [these {len(paths)} paths]({SITE}/learning-paths) or browse the additional readings below.", ""]
    for page in sorted(paths, key=lambda p: (paths[p].casefold(), p)):
        output.append("- " + _link(paths[page], page))

    if titles:
        output.extend(["", "## Additional readings", "",
                       f"These {len(titles)} source links supplement the main list. "
                       "Open a title for the original or follow a path or topic for context."])
    previous = None
    for url in sorted(titles, key=lambda u: (titles[u].casefold(), u)):
        title = titles[url]
        initial = title[0].upper()
        group = initial if "A" <= initial <= "Z" else "Numbers and symbols"
        if group != previous:
            output.extend(["", "### " + group, ""])
            previous = group
        context = sorted(mentions[url].values(), key=lambda pair: (pair[0].casefold(), pair[1]))
        output.append("- " + _link(title, url) + " — " + " · ".join(_link(*item) for item in context))
    return "\n".join(output) + "\n"
