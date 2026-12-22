"""Bounded public reading checks. Never treat access controls as evidence of removal."""
import concurrent.futures
import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
import urllib.request
from collections import defaultdict
from contextlib import closing
from html import unescape
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

SITE = "https://engleader.dev"
AGENT = "engleader.dev library maintenance (+https://engleader.dev/llms.txt)"
REDIRECTS = {301, 302, 303, 307, 308}
UNAVAILABLE = {401, 402, 403, 429, 451}
DELETED = {404, 410}


MAX_BODY = 4_000_000
SAMPLE = 131072
TLS = ssl.create_default_context()
# getaddrinfo has no timeout argument. Bound outstanding lookups even if a
# resolver hangs and the scanner moves on to another publisher.
LOOKUPS = concurrent.futures.ThreadPoolExecutor(max_workers=8)
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")


def safe_url(url):
    if not isinstance(url, str) or len(url) > 2048 or re.search(r'[\s\\<>"\x00-\x1f\x7f]', url):
        raise ValueError("Unsupported URL")
    obj = urlsplit(url)
    host = obj.hostname or ""
    if (obj.scheme != "https" or obj.netloc.lower() not in (host, host + ":443")
            or not obj.netloc.isascii() or len(host) > 253 or not HOST.fullmatch(host)
            or host.endswith((".internal", ".test", ".local", ".localhost", ".invalid", ".home.arpa"))):
        raise ValueError("Expected a public HTTPS URL")
    return obj


def public_addresses(host):
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses:
        raise OSError("No addresses returned")
    for family, _, _, _, peer in addresses:
        ip = ipaddress.ip_address(peer[0])
        if (family not in (socket.AF_INET, socket.AF_INET6) or not ip.is_global
                or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local
                or (ip.version == 6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or ip.scope_id))):
            raise ValueError("Refusing non-public destination")
    return sorted(addresses, key=lambda row: row[0] != socket.AF_INET)


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError("Reading deadline exceeded")
    return seconds


def _connect(host, deadline):
    lookup = LOOKUPS.submit(public_addresses, host)
    try:
        addresses = lookup.result(timeout=_remaining(deadline))
    finally:
        lookup.cancel()

    # The proxy is runner configuration, never a redirect destination. CONNECT
    # a numeric address so the proxy cannot re-resolve the publisher hostname.
    proxies = urllib.request.getproxies_environment()
    proxy = proxies.get("https")
    if proxy and not urllib.request.proxy_bypass_environment(host, proxies):
        p = urlsplit(proxy)
        if p.scheme != "http" or not p.hostname or p.username is not None:
            raise ValueError("Expected an unauthenticated HTTP CONNECT proxy")
        with closing(http.client.HTTPConnection(
                p.hostname, p.port or 80, timeout=_remaining(deadline))) as tunnel:
            tunnel.set_tunnel(addresses[0][4][0], 443)
            tunnel.connect()
            sock, tunnel.sock = tunnel.sock, None
            return sock

    # Use the validated resolver result directly, with no second DNS lookup.
    for family, socktype, protocol, _, peer in addresses[:3]:
        sock = socket.socket(family, socktype, protocol)
        try:
            sock.settimeout(_remaining(deadline))
            sock.connect(peer)
            return sock
        except OSError as exc:
            sock.close()
            failure = exc
    raise failure


def _interrupt(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _request(parts, limit, deadline):
    host = parts.hostname
    path = urlunsplit(("", "", parts.path or "/", parts.query, ""))
    path = quote(path, safe="/?%:@!$&'()*+,;=-._~[]")
    with _connect(host, deadline) as raw:
        raw.settimeout(_remaining(deadline))
        with TLS.wrap_socket(raw, server_hostname=host) as sock:
            # A socket timeout alone resets after every byte. Interrupt headers
            # and body together if a slow publisher exhausts the total budget.
            timer = threading.Timer(_remaining(deadline), _interrupt, args=(sock,))
            timer.start()
            try:
                with closing(http.client.HTTPSConnection(host, context=TLS)) as conn:
                    conn.auto_open = False
                    conn.sock = sock
                    conn.request("GET", path, headers={
                        "User-Agent": AGENT, "Accept-Encoding": "identity", "Connection": "close"
                    })
                    with conn.getresponse() as response:
                        status = response.status
                        kind = response.headers.get_content_type()
                        if status in REDIRECTS:
                            return status, kind, response.headers.get("Location")
                        if status != 200:
                            return status, kind, ""
                        if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                            raise OSError("Unexpected encoded response")
                        # Sample external pages. A truncated feed or library
                        # document must never be accepted as a complete file.
                        sample = limit == SAMPLE
                        size = limit if sample else limit + 1
                        expected = response.length
                        data = response.read(size)
                        if expected is not None and len(data) < min(expected, size):
                            raise OSError("Incomplete response")
                        if len(data) > limit:
                            raise ValueError("Document exceeds size limit")
                        return status, kind, data.decode("utf-8", "replace")
            finally:
                timer.cancel()


def get(url, limit=SAMPLE, timeout=10):
    """Follow up to five validated redirects within one deadline."""
    if not isinstance(limit, int) or not 0 < limit <= MAX_BODY or not 0 < timeout <= 60:
        raise ValueError("Invalid request limits")
    deadline = time.monotonic() + timeout
    seen = set()
    for hop in range(6):
        parts = safe_url(url)
        if url in seen:
            raise ValueError("Redirect loop")
        seen.add(url)
        try:
            status, kind, payload = _request(parts, limit, deadline)
        except http.client.HTTPException as exc:
            raise OSError("Incomplete HTTP exchange") from exc
        _remaining(deadline)
        if status not in REDIRECTS:
            return status, kind, url, payload
        if not payload or hop == 5 or len(payload) > 2048 or re.search(r"[\x00-\x1f\x7f\\]", payload):
            raise ValueError("Invalid redirect or redirect limit exceeded")
        url = urljoin(url, payload)
    raise ValueError("Too many redirects")


def document(url, content_type):
    if not url.startswith(SITE + "/"):
        raise ValueError("Unexpected document origin")
    for attempt in range(3):
        try:
            status, kind, final, text = get(url, 4_000_000, 20)
            if status == 200 and kind == content_type and final == url and text:
                return text
            if status < 500 and status != 429:
                raise ValueError(f"Invalid library document at {url} (HTTP {status}, {kind})")
        except (OSError, http.client.HTTPException, concurrent.futures.TimeoutError):
            if attempt == 2:
                raise
        if attempt < 2:
            time.sleep(2 ** attempt)
    raise RuntimeError("Could not retrieve " + url)


def normalize(url):
    """Preserve query strings, e.g. YouTube video IDs."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), parts.query, ""))


def observe(url):
    try:
        try:
            status, kind, final, body = get(url)
        except (OSError, http.client.HTTPException, concurrent.futures.TimeoutError):
            time.sleep(1)
            status, kind, final, body = get(url)
        if status in DELETED:
            # Do not request a change on the basis of one missing response.
            time.sleep(1)
            status, kind, final, body = get(url)
        if status in DELETED:
            return "missing", status
        if status in UNAVAILABLE:
            return "restricted", status
        if not 200 <= status < 300:
            return "retry", status
        if kind == "text/html":
            title = re.search(r"(?is)<title[^>]*>(.{1,600}?)</title>", body)
            if title:
                value = unescape(title[1]).strip()
                if re.search(r"(?i)^(just a moment|access denied|security check|sign in|verify you|request rejected|client challenge)", value):
                    return "restricted", status
                if re.search(r"(?i)\b(404|page not found|deactivated|retirement faq|no longer available)\b", value):
                    return "review-title", status
        if normalize(url) != normalize(final):
            if urlsplit(url).path.strip("/") and not urlsplit(final).path.strip("/"):
                return "review-landing-page", status
            return "redirect", status
        return "available", status
    except (OSError, ValueError, OverflowError, http.client.HTTPException, concurrent.futures.TimeoutError):
        return "unverified", None


def scan(urls, workers=8):
    """Process hosts in parallel, one request at a time per publisher."""
    grouped = defaultdict(list)
    results = {}
    for url in dict.fromkeys(urls):
        try:
            grouped[safe_url(url).hostname].append(url)
        except ValueError:
            results[url] = ("unverified", None)

    def check_host(items):
        out, pause, failures = {}, False, 0
        for url in items:
            if pause:
                out[url] = ("deferred", None)
                continue
            if out:
                time.sleep(0.35)
            out[url] = observe(url)
            status, _ = out[url]
            failures = failures + 1 if status in ("retry", "unverified") else 0
            pause = status == "restricted" or failures >= 2
        return out

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(16, max(1, workers))) as executor:
        for batch in executor.map(check_host, sorted(grouped.values(), key=len, reverse=True)):
            results.update(batch)
    return results
