"""Downloads. Every page is untrusted: public addresses only, polite, size-limited, never a login or bot check."""
import hashlib
import io
import logging
import re
import socket
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from ipaddress import IPv6Address, ip_address, ip_network
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit, urlunsplit

import httpx
from pypdf import PdfReader
from selectolax.lexbor import LexborHTMLParser

from . import config

logging.getLogger("pypdf").setLevel(logging.CRITICAL)  # it reports every odd font; a PDF we cannot read raises instead
AGENT = "Fullride"
USER_AGENT = f"{AGENT}/1.0 (personal scholarship finder, runs on one person's computer)"
NAT64 = ip_network("64:ff9b::/96")
BLOCKS = "p,div,li,ul,ol,tr,br,h1,h2,h3,h4,h5,h6,section,article,table,dt,dd,summary,details,header,option"
NOISE = "script,style,noscript,template,svg,iframe,nav,footer,form select"


class FetchError(Exception):
    """The page could not be read. The message is shown to the user."""


@dataclass
class Link:
    url: str
    text: str
    context: str = ""
    menu: bool = False


@dataclass
class Page:
    url: str
    title: str = ""
    text: str = ""
    links: list[Link] = field(default_factory=list)

    @property
    def hash(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()


# ---------- addresses ----------

def is_public(address: str) -> bool:
    ip = ip_address(address.split("%")[0])
    if isinstance(ip, IPv6Address):
        if ip.ipv4_mapped:
            return is_public(str(ip.ipv4_mapped))
        if ip in NAT64:
            return is_public(str(ip_address(int(ip) & 0xFFFFFFFF)))
        if ip.sixtofour or ip.teredo:
            return False
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified)


def safe_address(url: str) -> tuple[str, str, int, str]:
    """Check a URL and resolve it. Returns scheme, host, port and the one address we may connect to."""
    try:
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
        host = (parts.hostname or "").encode("idna").decode()
    except ValueError:
        raise FetchError("The address is not valid.")
    if parts.scheme not in ("http", "https") or not host:
        raise FetchError("Only http and https addresses are allowed.")
    if parts.username is not None or port not in (80, 443):
        raise FetchError("Addresses with a login or an unusual port are not allowed.")
    try:
        found = [info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    except OSError:
        raise FetchError("The site address could not be found.")
    if not found or not all(is_public(a) for a in found):
        raise FetchError("The address points to a private or reserved network, so it was refused.")
    return parts.scheme, host, port, sorted(found, key=lambda a: ":" in a)[0]  # IPv4 first


def _transport():
    return None  # tests replace this with a fake network


def _request(url: str, deadline: float) -> tuple[int, httpx.Headers, bytes]:
    """One request, sent to the exact address that was checked. Redirects are not followed here."""
    scheme, host, port, ip = safe_address(url)
    parts = urlsplit(url)
    default = port == (443 if scheme == "https" else 80)
    netloc = (f"[{ip}]" if ":" in ip else ip) + ("" if default else f":{port}")
    target = urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))
    headers = {"Host": host if default else f"{host}:{port}", "User-Agent": USER_AGENT,
               "Accept": "text/html,application/pdf;q=0.9,*/*;q=0.5", "Accept-Language": "en,*;q=0.5"}
    try:
        with httpx.Client(timeout=config.FETCH_TIMEOUT_S, trust_env=False, transport=_transport()) as client:
            with client.stream("GET", target, headers=headers, extensions={"sni_hostname": host}) as reply:
                body = bytearray()
                for chunk in reply.iter_bytes():
                    body += chunk
                    if len(body) > config.FETCH_MAX_BYTES:
                        raise FetchError("The page is larger than 10 MB.")
                    if time.monotonic() > deadline:
                        raise FetchError("The site took too long to answer.")
                return reply.status_code, reply.headers, bytes(body)
    except httpx.TimeoutException:
        raise FetchError("The site took too long to answer.")
    except (httpx.HTTPError, httpx.InvalidURL, UnicodeError, ValueError) as error:
        raise FetchError(f"The site could not be reached ({type(error).__name__}).")


# ---------- politeness ----------

_slots = threading.BoundedSemaphore(config.FETCHES_AT_ONCE)
_guard = threading.Lock()
_sites: dict[str, dict] = {}


def _site(origin: str) -> dict:
    with _guard:
        return _sites.setdefault(origin, {"lock": threading.Lock(), "last": 0.0, "rules": None})


def _polite(url: str) -> tuple[int, httpx.Headers, bytes]:
    parts = urlsplit(url)
    site = _site(parts.netloc.lower())
    with site["lock"], _slots:  # one download at a time per site, four in total
        if site["rules"] is None:
            site["rules"] = _load_robots(f"{parts.scheme}://{parts.netloc}/robots.txt")
            site["last"] = time.monotonic()
        if not allowed(site["rules"], (parts.path or "/") + (f"?{parts.query}" if parts.query else "")):
            raise FetchError("The site asks automated readers not to open this page.")
        time.sleep(max(0.0, site["last"] + config.FETCH_DELAY_S - time.monotonic()))
        try:
            return _request(url, time.monotonic() + config.FETCH_TIMEOUT_S)
        finally:
            site["last"] = time.monotonic()


def _load_robots(url: str) -> list[tuple[str, bool]]:
    for _ in range(4):
        status, headers, body = _request(url, time.monotonic() + config.FETCH_TIMEOUT_S)
        if status in (301, 302, 303, 307, 308) and headers.get("location"):
            url = urljoin(url, headers["location"])
            continue
        if status >= 500:
            return [("/", False)]  # RFC 9309: an unreachable robots file means stay out
        return parse_robots(body.decode("utf-8", "replace")) if status == 200 else []
    return []


def parse_robots(text: str) -> list[tuple[str, bool]]:
    """The rules that apply to us. The standard library ignores wildcards and rule length, so this does not."""
    groups: dict[str, list] = {}
    agents, in_rules = [], False
    for line in text.splitlines():
        key, _, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            agents.append(value.lower())
            groups.setdefault(value.lower(), [])
        elif key in ("allow", "disallow"):
            in_rules = True
            if value:
                for agent in agents:
                    groups[agent].append((value, key == "allow"))
    return groups.get(AGENT.lower(), groups.get("*", []))


def allowed(rules: list[tuple[str, bool]], path: str) -> bool:
    best = (-1, True)
    for pattern, allow in rules:
        regex = ".*".join(re.escape(unquote(piece)) for piece in pattern.rstrip("$").split("*"))
        if re.match(regex + ("$" if pattern.endswith("$") else ""), unquote(path)):
            best = max(best, (len(pattern), allow))
    return best[1]


# ---------- pages ----------

def fetch(url: str) -> Page:
    """Download and read one page, checking the address again on every redirect."""
    for _ in range(6):
        status, headers, body = _polite(url)
        if status in (301, 302, 303, 307, 308) and headers.get("location"):
            url = urljoin(url, headers["location"])
            continue
        if status in (404, 410):
            raise FetchError("The page no longer exists.")
        if status in (401, 402, 403, 407, 429, 503):
            raise FetchError(f"The site refused an automated visit (code {status}).")
        if status != 200:
            raise FetchError(f"The site answered with an error (code {status}).")
        page = read(url, headers.get("content-type", ""), body)
        if re.search(r"not[-_]?found|/404", urlsplit(url).path) or \
                re.search(r"\b404\b|(page|site)( was| is|)? not found|(can.?t|cannot) (find|be found)", page.title + page.text[:300], re.I):
            raise FetchError("The page no longer exists.")
        if len(page.text) < config.MIN_PAGE_CHARS:
            raise FetchError("The page has almost no readable text. It may only work in a normal browser.")
        return page
    raise FetchError("The page redirects too many times.")


def pdf_text(body: bytes) -> str:
    try:
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(body)).pages[:config.PDF_MAX_PAGES])
    except Exception as error:  # pypdf raises many kinds of error on damaged files
        raise FetchError(f"The PDF could not be read ({type(error).__name__}).")


def read(url: str, content_type: str, body: bytes) -> Page:
    if body[:5] == b"%PDF-":
        return Page(url, urlsplit(url).path.rsplit("/", 1)[-1], tidy(pdf_text(body)))
    if "html" not in content_type and b"<html" not in body[:2000].lower():
        raise FetchError("The file is not a web page or a PDF.")
    charset = re.search(rb"charset=[\"']?([\w-]+)", content_type.encode() + b" " + body[:3000], re.I)
    try:
        html = body.decode(charset[1].decode() if charset else "utf-8", "replace")
    except LookupError:
        html = body.decode("utf-8", "replace")
    tree = LexborHTMLParser(html)
    title = tree.css_first("title")
    title = tidy(title.text()) if title else ""
    if tree.body is None:
        return Page(url, title)
    links = [link for a in tree.css("a[href]") if (link := _link(url, a))]
    for node in tree.css(NOISE):
        node.decompose()
    for node in tree.css("td,th"):
        node.insert_after(" | ")
    for node in tree.css(BLOCKS):
        node.insert_before("\n")
        node.insert_after("\n")
    return Page(url, title, tidy(tree.body.text()), links)


def _link(base: str, a) -> Link | None:
    try:
        url = urljoin(base, a.attributes.get("href") or "").split("#")[0]
        if urlsplit(url).scheme not in ("http", "https"):
            return None
    except ValueError:
        return None
    text = " ".join(a.text(separator=" ").split())
    context, node = text, a.parent
    while node is not None and len(context) <= len(text) + 3:
        context, node = " ".join(node.text(separator=" ").split()), node.parent
    menu, node = False, a
    while node is not None and not menu:
        about = f"{node.tag} {node.attributes.get('class') or ''} {node.attributes.get('id') or ''}"
        menu, node = bool(re.search(r"\b(nav|header|footer|menu|navbar|megamenu|breadcrumb)", about)), node.parent
    return Link(url, text[:200], context[:260], menu)


def tidy(text: str) -> str:
    lines = (re.sub(r"[^\S\n]+", " ", line).strip(" ") for line in text.split("\n"))
    return "\n".join(line for line in lines if line.strip(" |"))


def site_of(url: str) -> str:
    """The part of a host name that one owner controls, e.g. www.a.example.ac.uk -> example.ac.uk"""
    labels = (urlsplit(url).hostname or "").lower().split(".")
    second_level = {"ac", "co", "com", "edu", "gob", "gouv", "gov", "go", "govt", "mil", "ne", "net", "or", "org"}
    keep = 3 if len(labels) > 2 and len(labels[-1]) == 2 and labels[-2] in second_level else 2
    return ".".join(labels[-keep:])


# ---------- links worth following ----------

TOPICS = {  # what a result needs answered, and the words sites use in links about it
    "who": r"eligib|who can|requirement|criteria|condition|rules|regulation|qualif|(work|professional) experience|candidate profile",
    "money": r"\bcover|benefit|scholarship|funding|financ|stipend|tuition|\bfees?\b|value|allowance",
    "dates": r"deadline|\bdates?\b|calendar|timeline|when to|schedule|\bcall\b|open now",
    "how": r"how to apply|application|admission|guideline|faq|questions|\bapply\b"}
FEES = r"\bcover|benefit|fund|financ|stipend|tuition|\bfees?\b|allowance"
CONTENT = {  # what is taught: it only matters for the personal fit, so it never takes a place from the topics above
    "content": r"curricul|\bcourses?\b|\bmodules?\b|syllabus|structure|study plan|speciali[sz]ation|research areas|learning outcomes"}
USELESS = re.compile(r"log ?in|sign ?in|register|subscri|news|press|webinar|visiting|alumni|bachelor|undergrad|ph ?d\b|doctora|postdoc|"
                     r"privacy|cookie|contact|share|facebook|twitter|linkedin|whatsapp|skip to|sitemap|"
                     r"\.(jpg|png|zip|docx?|xlsx?|mp4)$", re.I)


def same_page(url: str) -> str:
    parts = urlsplit(url)
    return (parts.hostname or "").removeprefix("www.") + parts.path.rstrip("/").lower() + "?" + parts.query


def link_words(link: Link) -> str:
    last = [part for part in unquote(urlsplit(link.url).path).split("/") if part][-1:]
    return re.sub(r"[-_\s]+", " ", " ".join([link.text, *last])).lower()


def language_of(url: str) -> str | None:
    return next((p.lower() for p in urlsplit(url).path.split("/") if re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", p, re.I)), None)


def best_link(pages: list[Page], tried: set[str], names: frozenset[str] = frozenset(), wanted: dict = TOPICS) -> Link | None:
    """The most useful unread link on the pages read so far.

    Topics nobody has covered yet, links in the text rather than in menus, and links that name the scholarship come first.
    """
    first, best, best_score = pages[0], None, 0
    covered = set()
    for page in pages:
        words = link_words(Link(page.url, page.title))
        about = {topic for topic, pattern in wanted.items() if re.search(pattern, words)}
        if len(about) > 1 and not re.search(FEES, words):  # "Who can apply for the X scholarship" says nothing about money
            about.discard("money")
        covered |= about
    home = [part for part in urlsplit(first.url).path.split("/") if part]
    names = {name for name in names if name not in urlsplit(first.url).netloc}  # on its own site every link has the name
    for link in (link for page in pages for link in page.links):
        words = link_words(link)
        if site_of(link.url) != site_of(first.url) or same_page(link.url) in tried or USELESS.search(words):
            continue
        if {language_of(first.url), language_of(link.url)} >= {"en"} and language_of(link.url) not in ("en", None):
            continue  # the same page in another language
        topics = [topic for topic, pattern in wanted.items() if re.search(pattern, words)]
        if not topics:
            continue
        near = 0  # a page in the same folder is more likely to be about the same scholarship
        for a, b in zip(home, [part for part in urlsplit(link.url).path.split("/") if part]):
            if a != b:
                break
            near += 1
        # Money first: without it no verdict is possible.
        score = sum(1 if topic in covered else 6 if topic == "money" else 4 for topic in topics) + 2 * min(near, 3) + ("master" in words) \
            + 3 * (not link.menu) + 4 * any(name in words for name in names)
        if score > best_score:
            best, best_score = link, score
    return best


# ---------- catalogues ----------

PAGE_KEYS = {"page", "paged", "p", "pg", "pagenumber", "pageno", "start", "offset"}


def page_number(url: str, first: str) -> int | None:
    """The page number if `url` is another page of the same list as `first`."""
    a, b = urlsplit(url), urlsplit(first)
    if a.netloc != b.netloc:
        return None
    base = re.sub(r"/page/\d+/?$", "", b.path).rstrip("/")
    if match := re.fullmatch(re.escape(base) + r"/page/(\d+)/?", a.path):
        return int(match[1])
    if a.path.rstrip("/") != b.path.rstrip("/"):
        return None
    return next((int(v) for k, v in parse_qsl(a.query) if k.lower() in PAGE_KEYS and v.isdigit()), None)


def read_catalogue(first: str, max_pages: int, on_page=lambda count: None) -> tuple[list[Link], int, str]:
    """Follow a list's own page links until a page repeats or is empty. Returns entries, page count, why it ended."""
    page = fetch(first)
    first = page.url
    pages, seen_urls, waiting, reason = [page.links], {link.url for link in page.links}, {}, "last page reached"
    done = {page_number(first, first) or 0}
    while True:
        for link in page.links:
            number = page_number(link.url, first)
            if number is not None and number not in done:
                waiting.setdefault(number, link.url)
        on_page(len(pages))
        if not waiting:
            break
        if len(pages) >= max_pages:
            reason = f"stopped at the cap of {max_pages} pages"
            break
        number = min(waiting)
        done.add(number)
        try:
            page = fetch(waiting.pop(number))
        except FetchError as error:
            reason = f"page {len(pages) + 1} failed: {error}"
            break
        fresh = {link.url for link in page.links if page_number(link.url, first) is None} - seen_urls
        if not fresh:
            if number <= 1:  # ?page=0 or ?page=1 is often the first page again
                continue
            reason = "a page repeated or was empty"
            break
        seen_urls |= fresh
        pages.append(page.links)
    # Menus and footers are on every page of the list; entries are not.
    often = Counter(url for links in pages for url in {link.url for link in links})
    entries = {}
    for link in (link for links in pages for link in links):
        if page_number(link.url, first) is None and (len(pages) == 1 or often[link.url] == 1) and len(link.text) > 3:
            if len(link.text) > len(entries.get(link.url, link).text) or link.url not in entries:
                entries[link.url] = link
    return list(entries.values()), len(pages), reason
