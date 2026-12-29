"""Marketing, advertising and agentic-marketing summits.

Developer-tool and AI-infra teams sponsor, exhibit and speak at these too, but
they rarely mention "developer" anywhere, so the generic aggregators and the
relevance filter miss them. This fetcher reads the organisers' own event pages
instead. Add an organiser by writing a `discover_*` (list of event page URLs)
and a `parse_*` (one page -> event) pair and registering it in ORGANISERS.

Organisers covered:
  * AdSummits (adsummits.org): APAC Marketing Summit, Phuket AI Marketing
    Summit, Agents Remastered, Future of Agencies. Event roots come from the
    site's sitemap. Pages carry schema.org Event JSON-LD when the organiser
    filled it in; otherwise the dates and city are read from the page title and
    meta description, which they always write out.
  * MARKETECH APAC (marketech-apac.com): What's NEXT in Marketing, Digital
    Experience Asia, and similar editions across APAC. Event pages come from
    the conferences listing; date and venue come from the hero block.
"""
import json
import re
import sys
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

import countries
from generic_common import build_event, clean, finalize, http_get, parse_iso_date
from jsonld_generic import iter_ld_nodes

OUT_FILE = "events_marketing_summits.json"

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
ORD = r"(?:st|nd|rd|th)?"
DASH = r"\s*(?:-|–|—|to)\s*"

# Most specific first; the earliest match in the text wins among all of them.
DATE_PATTERNS = [
    # 30 Apr - 2 May 2027
    (re.compile(rf"\b(\d{{1,2}}){ORD}\s+{MON}{DASH}(\d{{1,2}}){ORD}\s+{MON},?\s*(20\d{{2}})\b", re.I), "cross"),
    # 22-23 Jan 2027 / 22 – 24 April 2027
    (re.compile(rf"\b(\d{{1,2}}){ORD}{DASH}(\d{{1,2}}){ORD}\s+{MON},?\s*(20\d{{2}})\b", re.I), "range_dmy"),
    # October 2-3, 2027
    (re.compile(rf"\b{MON}\s+(\d{{1,2}}){ORD}{DASH}(\d{{1,2}}){ORD},?\s*(20\d{{2}})\b", re.I), "range_mdy"),
    # 20 March 2027
    (re.compile(rf"\b(\d{{1,2}}){ORD}\s+{MON},?\s*(20\d{{2}})\b", re.I), "dmy"),
    # October 2, 2027
    (re.compile(rf"\b{MON}\s+(\d{{1,2}}){ORD},?\s*(20\d{{2}})\b", re.I), "mdy"),
]


def _date(y, m, d):
    try:
        return datetime(int(y), m, int(d)).date()
    except ValueError:
        return None


def find_date_range(text):
    """First event date in `text` as (start, end), or None. Understands the
    shapes organisers actually write: '22-23 Jan 2027', 'October 2, 2027',
    '20 March 2027', '30 Apr - 2 May 2027'."""
    best = None
    for rx, kind in DATE_PATTERNS:
        m = rx.search(text or "")
        if not m or (best and m.start() >= best[0]):
            continue
        g = m.groups()
        if kind == "cross":
            start, end = _date(g[4], MONTHS[g[1].lower()[:3]], g[0]), _date(g[4], MONTHS[g[3].lower()[:3]], g[2])
        elif kind == "range_dmy":
            mo = MONTHS[g[2].lower()[:3]]
            start, end = _date(g[3], mo, g[0]), _date(g[3], mo, g[1])
        elif kind == "range_mdy":
            mo = MONTHS[g[0].lower()[:3]]
            start, end = _date(g[3], mo, g[1]), _date(g[3], mo, g[2])
        elif kind == "dmy":
            start = end = _date(g[2], MONTHS[g[1].lower()[:3]], g[0])
        else:
            start = end = _date(g[2], MONTHS[g[0].lower()[:3]], g[1])
        if start and end and end >= start:
            best = (m.start(), start, end)
    return (best[1], best[2]) if best else None


def meta(soup, *names):
    for n in names:
        tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
        if tag and tag.get("content"):
            return clean(tag["content"])
    return ""


def place_string(city, country):
    return ", ".join(p for p in (city, country) if p)


# ---------------------------------------------------------------- AdSummits --

ADSUMMITS = "https://adsummits.org"
# Single-segment pages on the organiser's site that are not events.
ADSUMMITS_SKIP = {"contact", "gallery", "membership", "privacy", "refund", "shipping", "terms",
                  "sitemap", "sponsor", "speaker-application"}


def discover_adsummits():
    resp = http_get(f"{ADSUMMITS}/sitemap.xml")
    if not resp:
        return []
    paths = re.findall(r"<loc>https?://(?:www\.)?adsummits\.org(/[^<]*)</loc>", resp.text)
    have_root, subpages = set(), {}
    for p in paths:
        parts = [x for x in p.split("/") if x]
        if len(parts) == 1:
            have_root.add(parts[0])
        elif len(parts) > 1:
            subpages[parts[0]] = subpages.get(parts[0], 0) + 1  # event microsites have sub-pages (tickets, speak, ...)
    # An event root has its own page AND sub-pages. "/Dubai" only has a trip guide
    # (no root page) and one-off "speaker-..." pages have no sub-pages.
    return [f"{ADSUMMITS}/{r}" for r in sorted(have_root) if subpages.get(r) and r.lower() not in ADSUMMITS_SKIP]


def adsummits_location_from_ld(node):
    loc = node.get("location")
    if isinstance(loc, list):
        loc = loc[0] if loc else None
    if not isinstance(loc, dict):
        return ""
    addr = loc.get("address") if isinstance(loc.get("address"), dict) else {}
    city = addr.get("addressLocality") or ""
    country = addr.get("addressCountry")
    country = country.get("name") if isinstance(country, dict) else country
    # "IN" must become "India": a trailing "IN" is read as Indiana downstream.
    country = countries.country_from_iso(country) or (country if country and len(country) > 2 else "")
    if city or country:
        return place_string(city, country)
    return loc.get("name") or ""


def parse_adsummits(url, html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or tag.get_text() or "")
        except Exception:
            continue
        for node in iter_ld_nodes(data):
            start = parse_iso_date(node.get("startDate"))
            if node.get("name") and start and "Online" not in str(node.get("eventAttendanceMode", "")):
                end = parse_iso_date(node.get("endDate")) or start
                return build_event(node["name"], start, end, adsummits_location_from_ld(node), url), end

    # No Event markup: the title and description always spell it out.
    title = meta(soup, "og:title") or clean(soup.title.get_text()) if soup.title else meta(soup, "og:title")
    desc = meta(soup, "og:description", "description")
    # clean() escapes pipes for the README table, so split on the escaped form too.
    name = re.split(r"\s*\\?\|", title)[0].strip()
    dates = find_date_range(desc) or find_date_range(title)
    if not name or not dates:
        return None
    city, country = countries.find_place(f"{desc} {title}")
    return build_event(name, dates[0], dates[1], place_string(city, country), url), dates[1]


# ----------------------------------------------------------------- MARKETECH --

MARKETECH = "https://marketech-apac.com"
HERO_DATE = re.compile(r"\b((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)\s+(\d{1,2}),\s*(20\d{2})\s+\d{1,2}:\d{2}\s*[ap]m\s+\d+\s+days", re.I)
HERO_VENUE = re.compile(r"(?:\b\d{1,2}\s+)?[A-Z]{3,9}\s+20\d{2}\s+([A-Z0-9][A-Z0-9 ,&.'’\-]{3,80}?)\s+[A-Z][a-z]+\s+\d{1,2},\s*20\d{2}\s+\d{1,2}:\d{2}")


def discover_marketech():
    resp = http_get(f"{MARKETECH}/conferences-events/")
    if not resp:
        return []
    links = re.findall(r'href="(https://marketech-apac\.com/conference/[a-z0-9\-]+/)"', resp.text)
    return sorted(set(links))


def parse_marketech(url, html):
    soup = BeautifulSoup(html, "html.parser")
    title = meta(soup, "og:title") or (clean(soup.title.get_text()) if soup.title else "")
    name = re.sub(r"\s*[-–|]\s*MARKETECH APAC\s*$", "", title, flags=re.I).strip()
    for t in soup(["script", "style"]):
        t.decompose()
    text = clean(soup.get_text(" ", strip=True)).replace("\\|", "|")
    m = HERO_DATE.search(text)
    if not (name and m):
        return None
    start = _date(m.group(3), MONTHS[m.group(1).lower()[:3]], m.group(2))
    if not start:
        return None
    # "What's NEXT in Marketing: Singapore 2027" -> Singapore
    pm = re.search(r":\s*([A-Za-z .]+?)\s+20\d{2}\s*$", name)
    place = pm.group(1).strip() if pm else ""
    vm = HERO_VENUE.search(text)
    venue = vm.group(1).title() if vm else ""
    location = ", ".join(p for p in (venue, place) if p)
    return build_event(name, start, start, location, url), start


ORGANISERS = [
    ("AdSummits", discover_adsummits, parse_adsummits),
    ("MARKETECH APAC", discover_marketech, parse_marketech),
]


def main():
    events, raw = [], 0
    for label, discover, parse in ORGANISERS:
        urls = discover()
        print(f"[{label}] {len(urls)} event pages")
        for url in urls:
            resp = http_get(url)
            raw += 1
            if not resp:
                continue
            try:
                parsed = parse(url, resp.text)
            except Exception as e:  # one odd page must not sink the organiser
                print(f"  ! could not read {url}: {e}")
                continue
            if parsed:
                print(f"  + {parsed[0]['name']} | {parsed[0]['date']} | {parsed[0]['location']}")
                events.append(parsed)
            else:
                print(f"  - no event found at {url}")
            time.sleep(0.5)
    # Organiser-scoped sources, so no keyword relevance filter.
    finalize(events, "Marketing", OUT_FILE, raw, relevance=False)


if __name__ == "__main__":
    main()
