"""One CSV row per unique professor, with ratings and a match stoplight.

Run from this folder (no Scrapy project required):
    cd ratemycoursesdsu/api/scrappers/sdsu_scraper
    uv run scrapy runspider .\sdsu_rpm_scrapper\rate_my_professors.py -a "input=.\output\sdsu_courses.csv" -O .\output\rmp_professors.csv

Requires Python 3.10+, Scrapy 2.13+, scrapy-playwright, and Playwright Firefox.
See README.md for installation and the meaning of rmp_stoplight.
"""

from __future__ import annotations

import asyncio
import sys
import base64
import binascii
import csv
import logging
import re
import sqlite3
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlparse

import scrapy
from scrapy_playwright.page import PageMethod


BASE_URL = "https://www.ratemyprofessors.com"
SCHOOL_ID = "877"
SCHOOL_NAME = "San Diego State University"
RESULTS_PER_SEARCH = 5  # Five SDSU results plus five search-engine results per name.
ENGINE_SELECTORS = {"bing": "#b_results > li.b_algo h2 a", "google": "#search a:has(h3)"}
ENGINE_EMPTY_PATTERN = r"no results|did not match any documents|there are no results|we did not find any results"
CARD_SELECTOR = 'a[class*="TeacherCard__StyledTeacherCard"][href*="/professor/"]'
PROFILE_SELECTOR = '[class*="TeacherInfo__StyledTeacher-"]'
FIELDS = [
    "professor_name", "quality", "difficulty", "would_take_again",
    "rmp_stoplight", "rmp_url",
]
PLACEHOLDERS = {
    "", "tba", "tbd", "tobeannounced", "tobedetermined", "tobeassigned",
    "staff", "arranged", "none", "null", "nan", "na", "unknown",
    "instructor", "unassigned", "notavailable", "notassigned",
}
BLOCK_PATTERN = re.compile(
    r"access denied|403 forbidden|too many requests|verify (?:that )?you are human|"
    r"verify you(?:'|’)re (?:a )?human|checking your browser|"
    r"unusual traffic|automated (?:traffic|requests)|just a moment|"
    r"enable javascript and cookies to continue", re.I,
)
NO_RESULTS_PATTERN = (
    r"no results|no professors|\b0\s+professors|couldn['’]t find|"
    r"didn['’]t find|did not find"
)
LOG = logging.getLogger("rate_my_professors")


def text_of(selector, css: str | None = None) -> str:
    """Keep spaces between text nodes; HTML comments often split RMP names."""
    nodes = selector.css(css) if css else [selector]
    return " ".join(" ".join(" ".join(node.xpath(".//text()").getall()) for node in nodes).split())


def clean_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "")
    value = " ".join(value.split()).strip(" ,;|")
    value = re.sub(r"^(?:(?:dr|professor|prof|mr|mrs|ms|mx)\.?\s+)+", "", value, flags=re.I)
    # A single comma means Last, First. Lists of full names are split earlier.
    parts = [p.strip() for p in value.split(",")]
    if len(parts) == 2 and all(parts) and parts[1].casefold().strip(".") not in {"jr", "sr", "ii", "iii", "iv"}:
        value = f"{parts[1]} {parts[0]}"
    return " ".join(value.split())


def name_tokens(value: str) -> tuple[str, ...]:
    value = unicodedata.normalize("NFKD", clean_name(value)).casefold()
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = re.sub(r"['’`.]", "", value)
    tokens = tuple(re.findall(r"[^\W\d_]+", value, flags=re.UNICODE))
    # FNU is a registrar placeholder, not part of the professor's given name.
    return tokens[1:] if tokens[:1] == ("fnu",) else tokens


def name_key(value: str) -> str:
    return " ".join(name_tokens(value))


def split_professors(value: str):
    for part in re.split(r"[;|\r\n]+|\s+&\s+|\s+and\s+", value or "", flags=re.I):
        chunks = [p.strip(" ,") for p in part.split(",") if p.strip(" ,")]
        # Support Jane Smith, John Jones while preserving Smith, Jane.
        pieces = chunks if len(chunks) > 1 and all(len(name_tokens(p)) >= 2 for p in chunks) else [part]
        for piece in pieces:
            name = clean_name(piece)
            if name_key(name).replace(" ", "") not in PLACEHOLDERS:
                yield name


def normalized_header(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (value or "").strip().casefold()).strip("_")


def load_professors(path: Path, name_columns: str | None = None):
    """Stream CSV rows and deduplicate on disk, so course-row count is unbounded."""
    if not path.is_file():
        raise ValueError(f"Input CSV does not exist: {path.resolve()}")
    # An empty SQLite filename creates a temporary disk database, deleted on close.
    db = sqlite3.connect("")
    db.execute("CREATE TABLE professors (name_key TEXT PRIMARY KEY, name TEXT NOT NULL)")
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            sample = handle.read(8192)
            handle.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(handle, dialect=dialect)
            headers = reader.fieldnames or []
            if name_columns:
                wanted = {normalized_header(x) for x in name_columns.split(",")}
                columns = [h for h in headers if normalized_header(h) in wanted]
                if {normalized_header(h) for h in columns} != wanted:
                    raise ValueError(f"Some name_columns were not found. Available headers: {headers}")
            else:
                pattern = r"(?:(?:additional|primary)_)?(?:professors?|instructors?)(?:_names?)?(?:_\d+)?"
                columns = [h for h in headers if re.fullmatch(pattern, normalized_header(h))]
            if not columns:
                raise ValueError(
                    "No professor columns found. Expected professor_name and/or "
                    "additional_professor_name (spaces also work), or pass -a name_columns=..."
                )
            rows = 0
            for rows, row in enumerate(reader, 1):
                for column in columns:
                    for name in split_professors(row.get(column) or ""):
                        db.execute("INSERT OR IGNORE INTO professors VALUES (?, ?)", (name_key(name), name))
                if rows % 10000 == 0:
                    db.commit()
                    LOG.info("Read %s course rows", rows)
        db.commit()
        count = db.execute("SELECT count(*) FROM professors").fetchone()[0]
        return db, count, rows, columns
    except Exception:
        db.close()
        raise


def name_match(expected: str, actual: str) -> str | None:
    """No fuzzy or nickname acceptance; conflicting middle names are rejected."""
    left, right = name_tokens(expected), name_tokens(actual)
    if min(len(left), len(right)) < 2:
        return None
    if min(len(left[0]), len(right[0]), len(left[-1]), len(right[-1])) < 2:
        return None  # Initial-only names cannot establish identity.
    if left == right:
        return "normalized full name"
    if left[0] != right[0] or left[-1] != right[-1]:
        return None
    lm, rm = left[1:-1], right[1:-1]
    if not lm or not rm:
        return "full first and last name; middle name omitted on one side"
    if len(lm) == len(rm) and all(
        a == b or (min(len(a), len(b)) == 1 and a[0] == b[0]) for a, b in zip(lm, rm)
    ):
        return "full first and last name; compatible middle initials"
    return None


def similar_name(expected: str, actual: str) -> bool:
    """Possible spelling, nickname, or initial match; it can only earn yellow."""
    left, right = name_tokens(expected), name_tokens(actual)
    if min(len(left), len(right)) < 2:
        return bool(left and left == right)
    if left == right:
        return True
    if "".join(left) == "".join(right):
        return True
    first_a, first_b, last_a, last_b = left[0], right[0], left[-1], right[-1]
    last_score = SequenceMatcher(None, last_a, last_b).ratio()
    if last_score < 0.8 and not (first_a == first_b and min(len(last_a), len(last_b)) >= 4 and last_score >= 0.75):
        return False
    if min(len(first_a), len(first_b)) == 1:
        return last_a == last_b and first_a[0] == first_b[0]
    first_score = SequenceMatcher(None, first_a, first_b).ratio()
    prefix = min(len(first_a), len(first_b)) >= 3 and (first_a.startswith(first_b) or first_b.startswith(first_a))
    full_score = SequenceMatcher(None, " ".join(left), " ".join(right)).ratio()
    return first_score >= 0.8 or prefix or (first_a[0] == first_b[0] and full_score >= 0.9)


def is_sdsu(name: str, href: str | None = None) -> bool:
    if normalized_header(name) != normalized_header(SCHOOL_NAME):
        return False
    return href is None or urlparse(href).path.rstrip("/") == f"/school/{SCHOOL_ID}"


def professor_url(href: str) -> str | None:
    url = urljoin(BASE_URL, href)
    parsed = urlparse(url)
    if parsed.hostname not in {"www.ratemyprofessors.com", "ratemyprofessors.com"}:
        return None
    match = re.fullmatch(r"/professor/(\d+)/?", parsed.path)
    return f"{BASE_URL}/professor/{match[1]}" if match else None


def extract_candidates(response, limit=RESULTS_PER_SEARCH):
    found = {}
    for card in response.css(CARD_SELECTOR)[:limit]:
        name = text_of(card, '[class*="CardName__StyledCardName"]')
        school = text_of(card, '[class*="CardSchool__School-"]')
        url = professor_url(card.attrib.get("href", ""))
        if not all((name, school, url)):
            raise ValueError("A search card has no readable name, school, or profile URL; check RMP's layout.")
        found[url] = {"name": name, "school": school, "url": url}
    return found


def search_engine_url(name: str, engine: str) -> str:
    query = "site:ratemyprofessors.com/professor/ " + name
    if engine == "google":
        return "https://www.google.com/search?" + urlencode({"q": query, "num": RESULTS_PER_SEARCH, "hl": "en"})
    return "https://www.bing.com/search?" + urlencode({"q": query, "count": RESULTS_PER_SEARCH, "setlang": "en-US"})


def engine_result_nodes(response, engine: str):
    if engine == "bing":
        return response.css("#b_results > li.b_algo")
    return response.xpath('//*[@id="search"]//a[.//h3][not(ancestor::*[@data-text-ad])]')


def unwrap_profile_link(href: str, engine: str) -> str | None:
    base = "https://www.bing.com" if engine == "bing" else "https://www.google.com"
    url = urljoin(base, href)
    parsed = urlparse(url)
    values = parse_qs(parsed.query)
    if parsed.hostname in {"www.bing.com", "bing.com"} and parsed.path.rstrip("/") == "/ck/a":
        encoded = values.get("u", [""])[0]
        if encoded.startswith("a1"):
            encoded = encoded[2:]
            try:
                url = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8")
            except (ValueError, UnicodeError, binascii.Error):
                return None
        else:
            url = encoded
    elif parsed.hostname in {"www.google.com", "google.com"} and parsed.path == "/url":
        url = values.get("q", values.get("url", [""]))[0]
    # Resolve only public RMP profiles. Never visit arbitrary search-result URLs.
    return professor_url(url) if urlparse(url).hostname in {"www.ratemyprofessors.com", "ratemyprofessors.com"} else None


def extract_engine_links(response, engine: str, limit=RESULTS_PER_SEARCH):
    nodes = engine_result_nodes(response, engine)[:min(limit, RESULTS_PER_SEARCH)]
    links = []
    for node in nodes:
        href = node.css("h2 a::attr(href)").get() if engine == "bing" else node.attrib.get("href")
        if not href:
            raise ValueError("A search result has no readable result link.")
        url = unwrap_profile_link(href, engine)
        if url and url not in links:
            links.append(url)
    return links, len(nodes)


def choose_candidate(name: str, candidates: dict):
    ranked = []
    for candidate in candidates.values():
        exact = bool(name_match(name, candidate["name"]))
        if exact or similar_name(name, candidate["name"]):
            rank = (exact, is_sdsu(candidate["school"]))
            ranked.append((rank, candidate))
    if not ranked:
        return "not_found", None
    best = max(rank for rank, _ in ranked)
    matches = [candidate for rank, candidate in ranked if rank == best]
    if len(matches) != 1:
        return "ambiguous", None
    return ("green" if all(best) else "yellow"), matches[0]


def number(value: str, maximum: float):
    value = value.strip().rstrip("%").strip()
    if not re.fullmatch(r"\d+(?:\.\d+)?", value):
        return ""
    parsed = float(value)
    return parsed if 0 <= parsed <= maximum else ""


def extract_profile(response):
    header = response.css(PROFILE_SELECTOR)
    if len(header) != 1:
        raise ValueError("The professor's main information panel was not found uniquely.")
    header = header[0]
    school_links = header.css('a[href*="/school/"]')
    if len(school_links) != 1:
        raise ValueError("The profile's school link was not found uniquely.")
    profile = {
        "name": text_of(header, "h1"),
        "school": text_of(school_links[0]),
        "school_href": school_links[0].attrib["href"],
        "quality": number(text_of(header, '[class*="RatingValue__Numerator"]'), 5),
        "difficulty": "", "would_take_again": "", "num_ratings": "",
    }
    ratings_text = text_of(header, '[class*="RatingValue__NumRatings"]')
    match = re.search(r"([\d,]+)\s+ratings?\b", ratings_text, re.I)
    if match:
        profile["num_ratings"] = int(match[1].replace(",", ""))
    elif re.search(r"no ratings", text_of(header), re.I):
        profile["num_ratings"] = 0
    for feedback in header.css('[class*="FeedbackItem__StyledFeedbackItem"]'):
        description = text_of(feedback, '[class*="FeedbackItem__FeedbackDescription"]').casefold()
        value = text_of(feedback, '[class*="FeedbackItem__FeedbackNumber"]')
        if description == "would take again":
            profile["would_take_again"] = number(value, 100)
        elif description == "level of difficulty":
            profile["difficulty"] = number(value, 5)
    if not profile["name"]:
        raise ValueError("The profile name could not be read.")
    if profile["num_ratings"] == 0:
        for field in ("quality", "difficulty", "would_take_again"):
            profile[field] = ""
    elif profile["quality"] == 0:
        profile["quality"] = ""
    return profile


class ProfessorResult(dict):
    """Only the six public columns are dictionary keys; diagnostics stay in logs."""
    def __init__(self, name, status, note):
        super().__init__(dict.fromkeys(FIELDS, ""))
        self.update(professor_name=name, rmp_stoplight="red" if status == "not_found" else "yellow")
        self.status, self.note = status, note


def blank_result(name: str, status: str, note: str, candidates=()):
    row = ProfessorResult(name, status, note)
    return row


def profile_result(name: str, candidate: dict, response):
    profile = extract_profile(response)
    return checked_profile_result(name, candidate, profile, response.url)


def checked_profile_result(name: str, candidate: dict, profile: dict, actual_url: str):
    if professor_url(actual_url) != candidate["url"]:
        return blank_result(name, "needs_review", "The profile redirected to a different URL.", [candidate["url"]])
    if name_key(candidate["name"]) != name_key(profile["name"]) or normalized_header(candidate["school"]) != normalized_header(profile["school"]):
        return blank_result(name, "needs_review", "The profile name or school differed from its search card.")
    if not re.fullmatch(r"/school/\d+/?", urlparse(profile["school_href"]).path):
        return blank_result(name, "needs_review", "The profile has no readable school-ID link.")
    if is_sdsu(profile["school"]) and not is_sdsu(profile["school"], profile["school_href"]):
        return blank_result(name, "needs_review", "The profile's SDSU school ID did not match.")
    strong_name = bool(name_match(name, profile["name"]))
    if not strong_name and not similar_name(name, profile["name"]):
        return blank_result(name, "needs_review", "The opened profile did not pass the name check.")
    green = strong_name and is_sdsu(profile["school"], profile["school_href"])
    row = blank_result(name, "matched" if green else "possible_match", "Profile name and school checked.")
    row["rmp_stoplight"] = "green" if green else "yellow"
    for key in ("quality", "difficulty", "would_take_again"):
        row[key] = profile[key]
    row["rmp_url"] = candidate["url"]
    return row


async def dismiss_cookie_banner(page):
    button = page.locator("#onetrust-accept-btn-handler")
    if await button.is_visible():
        await button.click(timeout=2000)


async def wait_for_content(page, kind: str, timeout_ms: int):
    if kind == "search":
        selector, empty_pattern = CARD_SELECTOR, NO_RESULTS_PATTERN
    elif kind.startswith("engine:"):
        selector = ENGINE_SELECTORS[kind.split(":", 1)[1]]
        empty_pattern = ENGINE_EMPTY_PATTERN
    else:
        selector, empty_pattern = PROFILE_SELECTOR + " h1", r"professor not found|page not found"
    await page.wait_for_function(
        """({selector, empty, blocked}) =>
            !!document.querySelector(selector) ||
            new RegExp(empty, 'i').test(document.body?.innerText || '') ||
            new RegExp(blocked, 'i').test(document.body?.innerText || '') ||
            !!document.querySelector('#b_captcha, form[action*="/sorry/"], iframe[src*="recaptcha"]')""",
        arg={"selector": selector, "empty": empty_pattern, "blocked": BLOCK_PATTERN.pattern},
        timeout=timeout_ms,
    )


async def prepare_page(page, kind: str, timeout: float, search_timeout: float, page_delay: float,
                       result_limit: int = RESULTS_PER_SEARCH):
    """Run inside the download handler's browser loop, including on Windows."""
    async def prepare():
        await wait_for_content(page, kind, int(timeout * 1000))
        body = await page.locator("body").inner_text(timeout=int(timeout * 1000))
        if BLOCK_PATTERN.search(body):
            return {"complete": False, "blocked": True, "note": "RMP displayed an access or human-verification check."}
        if kind.startswith("engine:"):
            if "/sorry/" in page.url or await page.locator('#b_captcha, iframe[src*="recaptcha"]').count():
                return {"complete": False, "blocked": True, "note": "The search engine requires human verification."}
            return {"complete": True}  # Never paginate or scroll for more engine results.
        if kind in {"profile", "engine_profile"}:
            return {"complete": True}
        pages = 1
        while True:
            before = await page.locator(CARD_SELECTOR).count()
            if before >= result_limit:
                return {"complete": True, "pages": pages, "capped": True}
            await dismiss_cookie_banner(page)
            more = page.get_by_role("button", name="Show More", exact=True)
            if not await more.count() or not await more.is_visible():
                return {"complete": True, "pages": pages}
            await asyncio.sleep(page_delay)  # Pace the site's in-page pagination requests.
            await more.click(timeout=int(timeout * 1000))
            await page.wait_for_function(
                """({selector, before, blocked}) =>
                    document.querySelectorAll(selector).length > before ||
                    new RegExp(blocked, 'i').test(document.body?.innerText || '')""",
                arg={"selector": CARD_SELECTOR, "before": before, "blocked": BLOCK_PATTERN.pattern},
                timeout=int(timeout * 1000),
            )
            body = await page.locator("body").inner_text(timeout=int(timeout * 1000))
            if BLOCK_PATTERN.search(body):
                return {"complete": False, "blocked": True, "note": "RMP refused a pagination request or displayed a verification check."}
            pages += 1

    try:
        return await asyncio.wait_for(prepare(), timeout=search_timeout if kind == "search" or kind.startswith("engine:") else timeout + 5)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        return {"complete": False, "note": f"{type(exc).__name__}: page did not finish loading or paginating."}


def as_bool(value: str) -> bool:
    if str(value).lower() not in {"true", "false", "1", "0", "yes", "no"}:
        raise ValueError("headless must be true or false")
    return str(value).lower() in {"true", "1", "yes"}


class RateMyProfessorsSpider(scrapy.Spider):
    name = "rate_my_professors"
    custom_settings = {
        "DOWNLOAD_HANDLERS": {
            "http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
            "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
        },
        "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
        "PLAYWRIGHT_BROWSER_TYPE": "firefox",
        "PLAYWRIGHT_MAX_CONTEXTS": 1,
        "PLAYWRIGHT_MAX_PAGES_PER_CONTEXT": 1,
        "PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT": 30000,
        "CONCURRENT_REQUESTS": 1,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
        "DOWNLOAD_DELAY": 1.5,
        "DOWNLOAD_TIMEOUT": 180,
        "RETRY_ENABLED": False,
        "ROBOTSTXT_OBEY": False,
        "USER_AGENT": None,
        "FEED_EXPORT_FIELDS": FIELDS,
        "FEED_EXPORT_ENCODING": "utf-8-sig",
        "LOG_LEVEL": "INFO",
        "LOGSTATS_INTERVAL": 30,
        "TELNETCONSOLE_ENABLED": False,
    }

    def __init__(self, input="../sdsu_course_scrapper/output/sdsu_courses.csv", input_file=None, headless="true", browser="firefox",
                 name_columns=None, search_engine="bing", limit="0", timeout="30", search_timeout="120", delay="1.5", **kwargs):
        super().__init__(**kwargs)
        self.input_path = Path(input_file or input).expanduser()
        self.headless = as_bool(headless)
        if browser not in {"firefox", "chromium", "webkit"}:
            raise ValueError("browser must be firefox, chromium, or webkit")
        self.browser_type, self.name_columns = browser, name_columns
        if search_engine not in {"bing", "google"}:
            raise ValueError("search_engine must be bing or google")
        self.search_engine, self.engine_disabled = search_engine, False
        self.limit, self.timeout, self.search_timeout, self.delay = int(limit), float(timeout), float(search_timeout), float(delay)
        if self.limit < 0 or min(self.timeout, self.search_timeout) <= 0 or self.delay < 0:
            raise ValueError("limit and delay must be nonnegative; timeouts must be positive")
        self.db = None
        self.pending = iter(())
        self.done = self.total = 0

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super().from_crawler(crawler, *args, **kwargs)
        crawler.settings.set("PLAYWRIGHT_BROWSER_TYPE", spider.browser_type, priority="spider")
        crawler.settings.set("PLAYWRIGHT_LAUNCH_OPTIONS", {"headless": spider.headless}, priority="spider")
        crawler.settings.set("DOWNLOAD_DELAY", spider.delay, priority="spider")
        crawler.settings.set("PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT", int(spider.timeout * 1000), priority="spider")
        crawler.settings.set("DOWNLOAD_TIMEOUT", spider.search_timeout + spider.timeout + 30, priority="spider")
        return spider

    async def start(self):
        self.db, count, rows, columns = load_professors(self.input_path, self.name_columns)
        self.total = min(count, self.limit) if self.limit else count
        self.pending = iter(self.db.execute("SELECT name FROM professors ORDER BY rowid LIMIT ?", (self.total,)))
        self.logger.info("Read %s course rows; found %s unique professors in %s; processing %s.", rows, count, columns, self.total)
        self.crawler.stats.set_value("professors/unique_input", count)
        request = self.next_professor()
        if request:
            yield request
        else:
            self.logger.warning("No professor names to process. Empty and TBA values were ignored.")

    def next_professor(self):
        entry = next(self.pending, None)
        if entry is None:
            return None
        name = entry[0]
        query = re.sub(r"^fnu\s+", "", name, flags=re.I)
        queries = [query]
        tokens = query.split()
        if len(tokens) > 2:
            short = f"{tokens[0]} {tokens[-1]}"
            if name_key(short) != name_key(query):
                queries.append(short)
        person = {"name": name, "scope": "sdsu",
                  "queries": queries, "query_index": 0, "candidates": {},
                  "results_checked": {"sdsu": 0, "engine": 0}, "engine_incomplete": False}
        return self.search_request(person)

    @staticmethod
    def remaining_results(person):
        return max(0, RESULTS_PER_SEARCH - person.get("results_checked", {}).get(person["scope"], 0))

    def request(self, url, person, kind, candidate=None):
        # include_page is intentionally omitted: the handler closes every tab,
        # including failures, and all browser work stays in the correct loop.
        result_limit = self.remaining_results(person) if kind in {"search", "engine"} else RESULTS_PER_SEARCH
        callbacks = {"search": self.parse_search, "profile": self.parse_profile,
                     "engine": self.parse_engine_search, "engine_profile": self.parse_engine_profile}
        preparation = "engine:" + self.search_engine if kind == "engine" else kind
        return scrapy.Request(
            url, callback=callbacks[kind],
            errback=self.request_failed, dont_filter=True,
            meta={
                "playwright": True, "handle_httpstatus_all": True, "person": person,
                "kind": kind, "candidate": candidate,
                "result_limit": result_limit,
                "playwright_page_goto_kwargs": {"wait_until": "domcontentloaded"},
                "playwright_page_methods": [PageMethod(prepare_page, preparation, self.timeout, self.search_timeout, self.delay, result_limit)],
            },
        )

    def search_request(self, person):
        query = person["queries"][person["query_index"]]
        if person["scope"] == "engine":
            self.logger.info("[%s/%s] Searching %s: %s", self.done + 1, self.total, self.search_engine, query)
            return self.request(search_engine_url(query, self.search_engine), person, "engine")
        self.logger.info("[%s/%s] Searching SDSU: %s", self.done + 1, self.total, query)
        return self.request(f"{BASE_URL}/search/professors/{SCHOOL_ID}?q={quote(query, safe='')}", person, "search")

    def page_failure(self, response):
        person = response.meta["person"]
        progress = response.meta["playwright_page_methods"][0].result or {}
        if response.status in {403, 429} or progress.get("blocked"):
            engine = response.meta["kind"] == "engine"
            if engine:
                self.engine_disabled = True
                self.logger.warning("%s fallback is unavailable after an access check; SDSU lookups will continue.", self.search_engine)
            service = self.search_engine if engine else "RMP"
            return blank_result(person["name"], "blocked", f"{service} access was refused or verification was required (HTTP {response.status})."), not engine
        if response.status != 200:
            return blank_result(person["name"], "error", f"HTTP {response.status}; no ratings assigned."), False
        if not progress.get("complete"):
            status = "search_incomplete" if response.meta["kind"] in {"search", "engine"} else "profile_incomplete"
            return blank_result(person["name"], status, progress.get("note", "Page did not finish loading."), person["candidates"]), False
        return None

    def parse_search(self, response):
        failure = self.page_failure(response)
        if failure:
            yield from self.finish(*failure)
            return
        person = response.meta["person"]
        result_limit = response.meta["result_limit"]
        try:
            candidates = extract_candidates(response, result_limit)
        except ValueError as exc:
            yield from self.finish(blank_result(person["name"], "parse_error", str(exc)))
            return
        if not candidates and not re.search(NO_RESULTS_PATTERN, text_of(response.css("body")[0]), re.I):
            yield from self.finish(blank_result(person["name"], "parse_error", "Search cards could not be read; no ratings assigned."))
            return
        person["candidates"].update(candidates)
        checked = person.setdefault("results_checked", {"sdsu": 0, "engine": 0})
        checked[person["scope"]] += min(len(response.css(CARD_SELECTOR)), result_limit)
        status, candidate = choose_candidate(person["name"], person["candidates"])
        if status == "green":
            yield self.request(candidate["url"], person, "profile", candidate)
        elif person["query_index"] + 1 < len(person["queries"]) and self.remaining_results(person) > 0:
            person["query_index"] += 1
            yield self.search_request(person)
        elif person["scope"] == "sdsu" and not any(
            is_sdsu(c["school"]) and name_match(person["name"], c["name"])
            for c in person["candidates"].values()
        ):
            if self.engine_disabled:
                yield from self.finish(blank_result(person["name"], "search_incomplete", "Search-engine fallback is unavailable after an earlier access check."))
            else:
                person["scope"], person["query_index"] = "engine", 0
                yield self.search_request(person)
        elif status == "ambiguous":
            yield from self.finish(blank_result(person["name"], status, "Multiple equally plausible profiles; no ratings assigned."))
        elif candidate:
            yield self.request(candidate["url"], person, "profile", candidate)
        else:
            yield from self.finish(blank_result(person["name"], "not_found", ""))

    def parse_engine_search(self, response):
        failure = self.page_failure(response)
        if failure:
            yield from self.finish(*failure)
            return
        person = response.meta["person"]
        try:
            links, count = extract_engine_links(response, self.search_engine, response.meta["result_limit"])
        except ValueError as exc:
            yield from self.finish(blank_result(person["name"], "parse_error", str(exc)))
            return
        if not count and not re.search(ENGINE_EMPTY_PATTERN, text_of(response.css("body")[0]), re.I):
            yield from self.finish(blank_result(person["name"], "parse_error", "Search-engine results could not be read."))
            return
        person["results_checked"]["engine"] += count
        person["engine_queue"] = links
        yield from self.next_engine_profile(person)

    def next_engine_profile(self, person):
        queue = person.get("engine_queue", [])
        if queue:
            url = queue.pop(0)
            yield self.request(url, person, "engine_profile", {"url": url})
            return
        status, candidate = choose_candidate(person["name"], person["candidates"])
        if candidate and "profile" in candidate:
            row = checked_profile_result(person["name"], candidate, candidate["profile"], candidate["url"])
            yield from self.finish(row)
        elif candidate:
            yield self.request(candidate["url"], person, "profile", candidate)
        elif status == "ambiguous" or person.get("engine_incomplete"):
            yield from self.finish(blank_result(person["name"], "needs_review", "Ambiguous or incomplete profile checks."))
        else:
            yield from self.finish(blank_result(person["name"], "not_found", ""))

    def parse_engine_profile(self, response):
        person = response.meta["person"]
        failure = self.page_failure(response)
        if failure:
            if failure[1]:
                yield from self.finish(*failure)
            else:
                person["engine_incomplete"] = True
                yield from self.next_engine_profile(person)
            return
        expected_url = response.meta["candidate"]["url"]
        try:
            profile = extract_profile(response)
            if professor_url(response.url) != expected_url:
                raise ValueError("Search-engine profile redirected to another page.")
            person["candidates"][expected_url] = {
                "name": profile["name"], "school": profile["school"],
                "url": expected_url, "profile": profile,
            }
        except ValueError:
            person["engine_incomplete"] = True
        yield from self.next_engine_profile(person)

    def parse_profile(self, response):
        failure = self.page_failure(response)
        if failure:
            yield from self.finish(*failure)
            return
        person, candidate = response.meta["person"], response.meta["candidate"]
        try:
            result = profile_result(person["name"], candidate, response)
        except ValueError as exc:
            result = blank_result(person["name"], "parse_error", str(exc), [candidate["url"]])
        yield from self.finish(result)

    def request_failed(self, failure):
        request = failure.request
        name = request.meta["person"]["name"]
        detail = str(failure.value).replace("\n", " ")[:240]
        result = blank_result(name, "error", f"{type(failure.value).__name__}: {detail}")
        # Installation and certificate-trust failures affect the whole run.
        stop = any(x in detail.lower() for x in (
            "executable doesn't exist", "browser has been closed", "missing dependencies",
            "sec_error_unknown_issuer", "err_cert_authority_invalid", "certificate_verify_failed",
        ))
        if request.meta.get("kind") == "engine_profile" and not stop:
            person = request.meta["person"]
            person["engine_incomplete"] = True
            yield from self.next_engine_profile(person)
            return
        yield from self.finish(result, stop)

    def finish(self, row, stop=False):
        self.done += 1
        color = row["rmp_stoplight"]
        self.crawler.stats.inc_value("professors/" + color)
        self.logger.info("[%s/%s] %s: %s", self.done, self.total, row["professor_name"], color)
        if color == "red":
            # Red never carries ratings, source links, or extra explanation.
            yield dict(blank_result(row["professor_name"], "not_found", ""))
        else:
            yield {field: row[field] for field in FIELDS}
        if stop:
            self.logger.error("Stopping network requests: %s Remaining names will have blank ratings and yellow.", row.note)
            for (name,) in self.pending:
                self.done += 1
                self.crawler.stats.inc_value("professors/yellow")
                yield dict(blank_result(name, row.status, ""))
        else:
            request = self.next_professor()
            if request:
                yield request

    def closed(self, reason):
        if self.db is not None:
            self.db.close()
        self.logger.info("Finished: %s/%s professors processed (%s).", self.done, self.total, reason)
