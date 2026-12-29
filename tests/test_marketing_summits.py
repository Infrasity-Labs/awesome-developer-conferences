import os
import sys
from datetime import date

import pytest

# Fetchers import each other as top-level modules (they are run as scripts).
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "fetchers"))

import config  # noqa: E402
import countries  # noqa: E402
import marketing_summits as ms  # noqa: E402


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bengaluru, 22–23 Jan 2027.", (date(2027, 1, 22), date(2027, 1, 23))),
        ("22-24 April 2027, Karon Beach, Phuket.", (date(2027, 4, 22), date(2027, 4, 24))),
        ("summit in Bangkok on 20 March 2027. Standard $500", (date(2027, 3, 20), date(2027, 3, 20))),
        ("workshop-led gathering in Cebu, Philippines, October 2, 2027.", (date(2027, 10, 2), date(2027, 10, 2))),
        ("October 2-3, 2027 in Cebu", (date(2027, 10, 2), date(2027, 10, 3))),
        ("30 Apr - 2 May 2027", (date(2027, 4, 30), date(2027, 5, 2))),
        ("no date here", None),
        ("31 Feb 2027", None),
    ],
)
def test_find_date_range(text, expected):
    assert ms.find_date_range(text) == expected


def test_earliest_date_wins_over_later_deadlines():
    text = "Taking place on 5 May 2027. Early bird until 8 April 2027."
    assert ms.find_date_range(text)[0] == date(2027, 5, 5)


PAGE_WITH_EVENT_JSONLD = """<html><head><title>APAC Marketing Summit | AdSummits</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Event","name":"APAC Marketing Summit 2027",
"startDate":"2027-01-22","endDate":"2027-01-23","eventAttendanceMode":"https://schema.org/OfflineEventAttendanceMode",
"location":{"@type":"Place","name":"Bengaluru, India","address":{"@type":"PostalAddress","addressLocality":"Bengaluru","addressRegion":"Karnataka","addressCountry":"IN"}}}
</script></head><body></body></html>"""

PAGE_WITHOUT_JSONLD = """<html><head><title>Phuket AI Marketing Summit 2027 | 22-24 April, Centara Grand Beach Resort</title>
<meta name="description" content="Agentic marketing workshops at the Phuket AI Marketing Summit, 22-24 April 2027, Karon Beach, Phuket."></head></html>"""


def test_adsummits_reads_event_jsonld_and_spells_out_the_country():
    ev, end = ms.parse_adsummits("https://adsummits.org/APACMarketingSummit", PAGE_WITH_EVENT_JSONLD)
    assert ev["name"] == "APAC Marketing Summit 2027"
    assert ev["date"] == "2027-01-22 to 2027-01-23"
    # "IN" would be read as Indiana downstream; it must come out as India.
    assert ev["location"] == "Bengaluru, India"
    assert countries.determine_country(ev["location"]) == "India"
    assert config.determine_region(ev["location"]) == "Asia"


def test_adsummits_falls_back_to_title_and_description():
    ev, end = ms.parse_adsummits("https://adsummits.org/PhuketSummit", PAGE_WITHOUT_JSONLD)
    assert ev["name"] == "Phuket AI Marketing Summit 2027"
    assert ev["date"] == "2027-04-22 to 2027-04-24"
    assert ev["location"] == "Phuket, Thailand"
    assert end == date(2027, 4, 24)


def test_adsummits_name_has_no_stray_escape_from_the_pipe_separator():
    page = '<html><head><title>Future of Agencies Summit 2027 | Cebu, October 2</title><meta name="description" content="Gathering in Cebu, Philippines, October 2, 2027."></head></html>'
    ev, _ = ms.parse_adsummits("https://adsummits.org/CebuSummit", page)
    assert ev["name"] == "Future of Agencies Summit 2027"


MARKETECH_PAGE = """<html><head><meta property="og:title" content="What’s NEXT in Marketing: Singapore 2027 - MARKETECH APAC"></head><body>
<div>Register 5 MAY 2027 ONE FARRER HOTEL May 5, 2027 12:00 am 100 days 24 hours 60 minutes 60 seconds Register
Venue: One Farrer Hotel Four editions in. Early bird until 8 April 2027.</div></body></html>"""

MARKETECH_NO_DATE = """<html><head><meta property="og:title" content="Retail Summit Malaysia 2027 - MARKETECH APAC"></head><body>Coming soon</body></html>"""


def test_marketech_reads_hero_date_and_venue_not_the_early_bird_deadline():
    ev, start = ms.parse_marketech("https://marketech-apac.com/conference/x/", MARKETECH_PAGE)
    assert ev["name"] == "What’s NEXT in Marketing: Singapore 2027"
    assert ev["date"] == "2027-05-05"
    assert ev["location"] == "One Farrer Hotel, Singapore"
    assert config.determine_region(ev["location"]) == "Asia"


def test_marketech_page_without_a_published_date_is_skipped():
    assert ms.parse_marketech("https://marketech-apac.com/conference/y/", MARKETECH_NO_DATE) is None


@pytest.mark.parametrize(
    "text",
    [
        "APAC Marketing Summit 2027 Bengaluru, India",
        "What’s NEXT in Marketing: Singapore 2027",
        "Ad-tech and advertising leaders summit",
        "Future of Agencies Summit",
        "SEO Week",
    ],
)
def test_marketing_summits_pass_the_relevance_gate(text):
    assert config.is_event_relevant(text)


@pytest.mark.parametrize("text", ["Yoga retreat in Goa", "Wine tasting night", "Charity gala dinner"])
def test_unrelated_events_still_filtered_out(text):
    assert not config.is_event_relevant(text)


def test_hong_kong_is_asia():
    assert config.determine_region("Cordis Hotel Hong Kong, Hong Kong") == "Asia"


def test_find_place_reads_a_city_out_of_prose():
    assert countries.find_place("Karon Beach, Phuket.") == ("Phuket", "Thailand")
    assert countries.find_place("held in the Netherlands") == ("", "Netherlands")
    assert countries.find_place("nothing here") == ("", "")
