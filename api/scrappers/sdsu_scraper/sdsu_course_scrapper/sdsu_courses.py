"""SDSU public class schedule, using Scrapy and Playwright Firefox.

Run from this folder:
    cd ratemycoursesdsu/api/scrappers/sdsu_scraper
    uv run scrapy runspider .\sdsu_course_scrapper\sdsu_courses.py -a "term=Spring 2027" -a "departments=all" -O .\output\sdsu_courses.csv


Defaults: CS,MATH,STAT,BIOL,CHEM; term from Coursesettings.csv; both filters.
All browser operations run in PageMethod callbacks, including on Windows.
"""

import asyncio
import csv
import html
import re
import time
from collections import deque
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import scrapy
from scrapy_playwright.page import PageMethod


ROOT = Path(__file__).resolve().parent
# The component URL works without a trailing slash; a slash redirects to a cookie error.
ENTRY_URL = (
    "https://cmsweb.cms.sdsu.edu/psc/CSDPRD/EMPLOYEE/SA/c/"
    "SSR_STUDENT_FL.SSR_CLSRCH_MAIN_FL.GBL"
)
COURSE_LINKS = 'a[id^="PTS_LIST_TITLE$"]'
OPTION_ROWS = 'tr[id^="SSR_CLS_DTLS_VW$"][id*="_row_"]'
SUBJECT_SELECT = 'select[id="SSR_CLSRCH_ADV_SSR_ADVSRCH_OP2$0"]'
DEFAULT_DEPARTMENTS = "all"
# Match the requested column labels, including their two embedded spaces.
FIELDS = [
    "prefix", "code", "full_code", "course_name", "professor_name", "days", "time",
    "additional_professor name", "additional_days", "additional_times",
    "open_or_waitlisted", "term", "location", "additional location", "sdsu_course_url",
]


def clean(value):
    return " ".join(html.unescape(value or "").split())


def lines(node):
    marked = re.sub(r"<br\s*/?>", "\n", node.get(), flags=re.I)
    value = scrapy.Selector(text=marked).xpath("string(.)").get() or ""
    return [clean(line) for line in value.splitlines() if clean(line)]


def schedule_parts(node):
    days, times = [], []
    for line in lines(node):
        if re.search(r"\d{1,2}:\d{2}\s*[AP]M", line, re.I):
            times.append(line)
        elif re.search(r"to be announced|^tba$|^arranged$", line, re.I):
            days.append(line)
            times.append(line)
        else:
            days.append(line)
    return {"days": " | ".join(days), "time": " | ".join(times)}


def status_name(value):
    value = clean(value)
    if re.search(r"wait\s*list", value, re.I):
        return "Waitlisted"
    if value.lower() == "open":
        return "Open"
    if re.search(r"closed|full", value, re.I):
        return "Closed"
    return value or "Unknown"


def course_identity(url):
    query = parse_qs(urlsplit(url).query)
    return tuple(query.get(key, [""])[0] for key in (
        "INSTITUTION", "STRM", "CRSE_ID", "CRSE_OFFER_NBR", "ACAD_CAREER",
    ))


def extract_course_links(source):
    courses = {}
    for anchor in scrapy.Selector(text=source).css(COURSE_LINKS):
        href = html.unescape(anchor.attrib.get("href", ""))
        match = re.search(r"openSrchRsltURL\(\s*(['\"])(.*?)\1\s*\)", href)
        url = match.group(2) if match else href
        if not url.startswith("https://cmsweb.cms.sdsu.edu/"):
            raise ValueError(f"Unrecognized course link: {href[:150]}")
        full_code = clean(anchor.xpath("string(.)").get())
        if not re.fullmatch(r".+?\s+\d+[A-Z0-9-]*", full_code, re.I):
            raise ValueError(f"Unrecognized course code: {full_code!r}")
        container = anchor.xpath(
            'ancestor::div[contains(@id,"PTS_RSLT_LIST_PTS_GROUPBOX3")][1]'
        )
        summary = container.css('[id*="PTS_LIST_SUMMARY$"]')
        text = " ".join(clean(t) for t in summary.xpath('.//text()').getall())
        name = clean(re.sub(r"\s*\d+\s+Class\s+Options?\s+Available.*$", "", text, flags=re.I))
        key = course_identity(url)
        if not key[2] or not name:
            raise ValueError(f"Missing course identifier/title: {full_code}")
        courses[key] = {"url": url, "full_code": full_code, "course_name": name}
    return courses


def component_groups(row, column, component_count):
    cell = row.css(f"td.{column}")
    # PeopleSoft can append a Time Conflict link beside the actual fields.
    # Keep value/empty edit fields in place, while excluding such decorations.
    groups = [group for group in cell.css("td > div > div")
              if group.css("span.ps_box-value")
              or {"ps_box-longedit", "ps_box-edit"}.intersection(group.attrib.get("class", "").split())]
    if groups:
        return [list(group.css("span.ps_box-value")) for group in groups]
    values = list(cell.css("span.ps_box-value"))
    return [values] if component_count == 1 else [[node] for node in values]


def extract_options(source, course, term):
    """Each enrollment option is a row; keep all linked components and meetings."""
    records = []
    prefix, code = course["full_code"].rsplit(" ", 1)
    query = parse_qs(urlsplit(course["url"]).query)
    for row in scrapy.Selector(text=source).css(OPTION_ROWS):
        class_numbers = []
        for anchor in row.css("td.CMPNT_CLASS_NBR a"):
            label = clean(anchor.xpath("string(.)").get())
            match = re.fullmatch(r"(.+?)\s*-\s*(\d+)", label)
            if not match:
                raise ValueError(f"Unrecognized class component: {label!r}")
            class_numbers.append(match.group(2))
        if not class_numbers:
            continue
        grouped = {column: component_groups(row, column, len(class_numbers))
                   for column in ("DAYS_TIMES", "INSTRUCTOR", "ROOM")}
        if any(len(groups) > len(class_numbers) for groups in grouped.values()):
            raise ValueError("Component layout changed; cannot align meeting fields")
        meetings = []
        for index in range(len(class_numbers)):
            cells = {column: groups[index] if index < len(groups) else []
                     for column, groups in grouped.items()}
            for meeting_index in range(max(1, *(len(nodes) for nodes in cells.values()))):
                def value(column):
                    nodes = cells[column]
                    if len(nodes) == 1:
                        return nodes[0]
                    return nodes[meeting_index] if meeting_index < len(nodes) else None
                instructor, schedule, room = (value(c) for c in ("INSTRUCTOR", "DAYS_TIMES", "ROOM"))
                meetings.append({
                    "professor_name": "; ".join(lines(instructor)) if instructor is not None else "",
                    **(schedule_parts(schedule) if schedule is not None else {"days": "", "time": ""}),
                    "location": " | ".join(lines(room)) if room is not None else "",
                })
        primary, additional = meetings[0], meetings[1:]
        extra = lambda field: " | ".join(part[field] for part in additional)
        raw_status = row.css('span[id^="SSR_DER_CS_GRP_SSR_DESCR$"]').xpath("string(.)").get()
        records.append({
            "prefix": prefix, "code": code, "full_code": course["full_code"],
            "course_name": course["course_name"], **primary,
            "additional_professor name": extra("professor_name"),
            "additional_days": extra("days"), "additional_times": extra("time"),
            "additional location": extra("location"), "term": term,
            "open_or_waitlisted": status_name(raw_status), "sdsu_course_url": course["url"],
            # Hidden identity keeps distinct sections with identical visible schedules.
            "_key": ":".join((query.get("INSTITUTION", [""])[0],
                              query.get("STRM", [""])[0], course["full_code"],
                              "+".join(class_numbers))),
        })
    return records


def load_department_codes(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = [row for row in csv.reader(stream) if any(clean(v) for v in row)]
    if not rows:
        raise ValueError(f"Empty departments CSV: {path}")
    headers = [clean(v).lower().replace(" ", "_") for v in rows[0]]
    known = {"course_code", "course_codes", "prefix", "department", "department_code",
             "subject", "subject_code", "code"}
    column = next((i for i, header in enumerate(headers) if header in known), None)
    if column is None:
        column = 0
    else:
        rows = rows[1:]
    codes = list(dict.fromkeys(clean(row[column]).upper() for row in rows
                              if len(row) > column and clean(row[column])))
    if not codes:
        raise ValueError(f"No departments in CSV: {path}")
    return codes


def load_term(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    terms = [clean(row.get("Term", "")) for row in rows if clean(row.get("Term", ""))]
    if len(terms) != 1:
        raise ValueError(f"{path} must have a Term column and exactly one nonempty term")
    return terms[0]


def boolean(value):
    value = str(value).lower()
    if value not in {"true", "false", "1", "0", "yes", "no"}:
        raise ValueError("headless must be true or false")
    return value in {"true", "1", "yes"}


def input_path(value):
    path = Path(str(value).replace("\\", "/"))
    if path.is_file():
        return path.resolve()
    return ROOT / path if not path.is_absolute() else path


class SdsuCoursesSpider(scrapy.Spider):
    name = "sdsu_courses"
    allowed_domains = ["cmsweb.cms.sdsu.edu"]
    custom_settings = {
        "DOWNLOAD_HANDLERS": {
            "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
        },
        "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
        "PLAYWRIGHT_BROWSER_TYPE": "firefox",
        "PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT": 45000,
        "PLAYWRIGHT_MAX_PAGES_PER_CONTEXT": 1,
        "CONCURRENT_REQUESTS": 1,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
        "DOWNLOAD_DELAY": 1.0,
        "DOWNLOAD_TIMEOUT": 180,
        "RETRY_ENABLED": False,
        "COOKIES_ENABLED": False,  # Firefox owns this stateful session's cookies.
        "USER_AGENT": None,
        "FEED_EXPORT_FIELDS": FIELDS,
        "FEED_EXPORT_ENCODING": "utf-8-sig",
        "LOG_LEVEL": "INFO",
        "LOGSTATS_INTERVAL": 20,
        "TELNETCONSOLE_ENABLED": False,
    }

    def __init__(self, term=None, settings_file="Coursesettings.csv",
                 departments=DEFAULT_DEPARTMENTS, departments_file="./course_codes.csv",
                 search_mode="both", headless="true", timeout="45", operation_timeout="150",
                 max_courses="0", summary_file="output/crawl_summary.csv",
                 debug_dir="output/debug", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.term = clean(term) if term else load_term(input_path(settings_file))
        self.departments_file = input_path(departments_file)
        available = load_department_codes(self.departments_file)
        self.departments = available if clean(departments).lower() == "all" else list(dict.fromkeys(
            clean(p).upper() for p in departments.split(",") if clean(p)
        ))
        if not self.departments or set(self.departments) - set(available):
            raise ValueError(f"Choose valid departments from {self.departments_file}: {self.departments}")
        if search_mode not in {"both", "open", "all"}:
            raise ValueError("search_mode must be both, open, or all")
        self.modes = ["open", "all"] if search_mode == "both" else [search_mode]
        self.headless = boolean(headless)
        self.timeout_ms = int(float(timeout) * 1000)
        self.operation_timeout = float(operation_timeout)
        self.max_courses = int(max_courses)
        if self.timeout_ms < 5000 or self.operation_timeout < 5 or self.max_courses < 0:
            raise ValueError("Timeouts must be at least 5 seconds; max_courses cannot be negative")
        self.summary_file, self.debug_dir = Path(summary_file), Path(debug_dir)
        self.pending_departments = deque(enumerate(self.departments))
        self.pending_courses = deque()
        self.summary, self.seen_rows = [], set()
        self.active_summaries = {}
        self.failures = 0
        self.previous_context = None

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super().from_crawler(crawler, *args, **kwargs)
        launch = crawler.settings.getdict("PLAYWRIGHT_LAUNCH_OPTIONS")
        launch["headless"] = spider.headless
        crawler.settings.set("PLAYWRIGHT_LAUNCH_OPTIONS", launch, priority="spider")
        return spider

    async def start(self):
        yield self.next_department()

    def browser_request(self, url, callback, action, argument):
        return scrapy.Request(url, callback=callback, errback=self.request_failed,
            dont_filter=True, meta={
                "playwright": True,
                "playwright_context": self.context_name,
                "playwright_page_goto_kwargs": {"wait_until": "domcontentloaded"},
                "playwright_page_methods": [PageMethod(self.browser_task, action, argument)],
                "action": action, "argument": argument,
            })

    def next_department(self):
        if not self.pending_departments:
            return None
        index, self.department = self.pending_departments.popleft()
        self.context_name = f"subject_{index}"
        self.active_summaries = {}
        for mode in self.modes:
            row = {"department": self.department, "term": self.term, "search_mode": mode,
                   "courses_found": 0, "courses_processed": 0, "rows_exported": 0,
                   "complete": False, "error": ""}
            self.summary.append(row)
            self.active_summaries[mode] = row
        self.logger.info("Starting %s / %s / %s", self.department, self.term, ",".join(self.modes))
        return self.browser_request(ENTRY_URL, self.parse_search, "search", self.department)

    async def browser_task(self, page, action, argument):
        """Only PageMethod calls use Playwright APIs; never use a Page in parse()."""
        page.set_default_timeout(self.timeout_ms)
        try:
            if action == "search":
                if self.previous_context is not None and self.previous_context != page.context:
                    await asyncio.wait_for(self.previous_context.close(), timeout=10)
                self.previous_context = page.context
            operation = self.search_browser(page, argument) if action == "search" else self.course_browser(page, argument)
            return await asyncio.wait_for(operation, timeout=self.operation_timeout)
        except Exception as exc:
            # Return a plain error: the handler can close the page normally, even on Windows.
            await self.save_debug(page, action, argument, exc)
            return {"error": f"{type(exc).__name__}: {exc}"}

    async def wait_scope(self, page, selector):
        deadline = time.monotonic() + self.timeout_ms / 1000
        while time.monotonic() < deadline:
            for frame in page.frames:
                try:
                    if await frame.locator(selector).filter(visible=True).count():
                        return frame
                except Exception as exc:
                    if "detached" not in str(exc).lower():
                        raise
            await asyncio.sleep(0.2)
        raise TimeoutError(f"Expected control {selector!r} at {page.url}")

    async def idle(self, page):
        for frame in page.frames:
            try:
                await frame.locator("#processing:visible").wait_for(state="hidden", timeout=self.timeout_ms)
            except Exception as exc:
                if "detached" not in str(exc).lower():
                    raise

    async def post_action(self, page, action):
        async with page.expect_response(
            lambda r: r.request.method == "POST" and urlsplit(r.url).hostname == "cmsweb.cms.sdsu.edu",
            timeout=self.timeout_ms,
        ) as pending:
            await action()
        response = await pending.value
        await response.body()
        if response.status >= 400:
            raise RuntimeError(f"PeopleSoft returned HTTP {response.status}")
        await asyncio.sleep(0.2)
        await self.idle(page)

    async def paginate(self, page, frame, control, links_selector):
        before = await frame.locator(links_selector).evaluate_all("""elements =>
            JSON.stringify(elements.map(element => [element.getAttribute('href'), element.textContent]))
        """)
        await self.post_action(page, control.click)
        # AJAX completion and grid replacement can occur on different turns.
        await frame.wait_for_function("""({selector, before}) =>
            JSON.stringify(Array.from(document.querySelectorAll(selector),
                element => [element.getAttribute('href'), element.textContent])) !== before
        """, arg={"selector": links_selector, "before": before}, timeout=self.timeout_ms)
        await self.idle(page)

    async def search_browser(self, page, department):
        frame = await self.wait_scope(page, 'a[id^="SSR_CSTRMCUR_VW_DESCR"],a[id^="SSR_CSTRMPRV_VW_DESCR"]')
        term_link = frame.get_by_role("link", name=self.term, exact=True)
        if not await term_link.is_visible():
            previous = frame.locator('[id="DERIVED_SSR_FL_SSR_CSTRMPRV_GRP"]')
            if await previous.count() and await previous.get_attribute("aria-expanded") != "true":
                await previous.click()
            if not await term_link.is_visible():
                offered = await frame.locator('a[id*="VW_DESCR"]').all_text_contents()
                raise ValueError(f"Term {self.term!r} unavailable; offered terms: {offered}")
        self.logger.info("%s: selecting %s", department, self.term)
        await term_link.click()
        frame = await self.wait_scope(page, '[id="PTS_KEYWORDS3"]')
        await frame.get_by_role("link", name="Additional ways to search", exact=True).click()
        advanced = await self.wait_scope(page, SUBJECT_SELECT)
        await advanced.locator(SUBJECT_SELECT).select_option(department)
        self.logger.info("%s: submitting exact subject search", department)
        await advanced.get_by_role("button", name="Search", exact=True).click()
        frame = await self.wait_scope(page, '[id="PTS_SHOWFILTERSBTN"], [id="PTS_FACET_PTS_GROUP_BOX$0"]')
        await self.idle(page)
        union, counts = {}, {}
        for mode in self.modes:
            checkbox = frame.get_by_role("checkbox", name="Open Classes", exact=True)
            if not await checkbox.count():
                raise RuntimeError("Open Classes checkbox not found")
            wanted = mode == "open"
            if await checkbox.is_checked() != wanted:
                await self.post_action(page, lambda: checkbox.set_checked(wanted))
            if await checkbox.is_checked() != wanted:
                raise RuntimeError(f"Could not set Open Classes={wanted}")
            courses = await self.collect_search_results(page, frame)
            counts[mode] = len(courses)
            self.logger.info("%s / %s: %d courses; Open Classes=%s", department, mode, len(courses), wanted)
            for key, course in courses.items():
                if course["full_code"].rsplit(" ", 1)[0] != department:
                    raise ValueError(f"Wrong subject returned: {course['full_code']}")
                if key not in union:
                    union[key] = {**course, "modes": []}
                union[key]["modes"].append(mode)
        return {"courses": list(union.values()), "counts": counts}

    async def collect_search_results(self, page, frame):
        await self.idle(page)
        courses = extract_course_links(await frame.content())
        if not courses:
            text = clean(await frame.locator("body").inner_text())
            if not re.search(r"no (?:courses|results|classes)|0\s+Courses", text, re.I):
                raise RuntimeError("No course links or explicit empty-results message found")
            return {}
        visited = set()
        for _ in range(200):
            signature = tuple(extract_course_links(await frame.content()))
            if signature in visited:
                raise RuntimeError("Search pagination repeated a page")
            visited.add(signature)
            control = await self.more_control(frame)
            if control is None:
                break
            self.logger.info("%s: collected %d courses; loading the next batch",
                             self.department, len(courses))
            await self.paginate(page, frame, control, COURSE_LINKS)
            courses.update(extract_course_links(await frame.content()))
        else:
            raise RuntimeError("Search exceeded 200 pages")
        text = clean(await frame.locator("body").inner_text())
        count = re.search(r"([\d,]+)\s+Courses?\s+with\s+keyword", text, re.I)
        if count and int(count.group(1).replace(",", "")) != len(courses):
            raise RuntimeError(f"SDSU reports {count.group(1)} courses; collected {len(courses)}")
        return courses

    async def more_control(self, frame):
        controls = frame.locator(
            '[id*="PTS_RSLTS"] a,[id*="PTS_RSLTS"] button,'
            '[id*="SSR_CLS_DTLS"] a,[id*="SSR_CLS_DTLS"] button,'
            '[id="SSR_CLSRCH_F_WK_SSR_CHANGE_BTN"]'
        )
        # Read grid metadata in one browser call, even with hundreds of class links.
        descriptions = await controls.evaluate_all("""elements => elements.map((element, index) => ({
            index, text: element.innerText || element.textContent || '',
            title: element.getAttribute('title') || '', id: element.id || ''
        }))""")
        for description in descriptions:
            text, title = clean(description["text"]), clean(description["title"])
            identifier = description["id"]
            if (re.fullmatch(r"view all|show (?:all|more)|display\s+\d+\s+more|next(?: page)?", text, re.I)
                    or re.search(r"\$(?:hviewall|hdown)\$", identifier)
                    or re.fullmatch(r"next(?: page)?", title, re.I)):
                control = controls.nth(description["index"])
                if (await control.is_visible() and await control.is_enabled()
                        and await control.get_attribute("aria-disabled") != "true"):
                    return control
        return None

    async def course_browser(self, page, course):
        frame = await self.wait_scope(page, OPTION_ROWS)
        await self.idle(page)
        text = clean(await frame.locator("body").inner_text())
        if not re.search(r"(?<!\w)" + re.escape(course["full_code"]) + r"(?!\w)", text):
            raise RuntimeError(f"Page does not match {course['full_code']}")
        records, visited = {}, set()
        for _ in range(200):
            batch = extract_options(await frame.content(), course, self.term)
            signature = tuple(row["_key"] for row in batch)
            if signature in visited:
                raise RuntimeError("Class-option pagination repeated a page")
            visited.add(signature)
            records.update({row["_key"]: row for row in batch})
            control = await self.more_control(frame)
            if control is None:
                break
            self.logger.info("%s: collected %d options; loading the next batch",
                             course["full_code"], len(records))
            await self.paginate(page, frame, control, OPTION_ROWS + " td.CMPNT_CLASS_NBR a")
        else:
            raise RuntimeError("Class grid exceeded 200 pages")
        if not records:
            raise ValueError("No class options parsed")
        count = re.search(r"\b([\d,]+)\s+options?\b", text, re.I)
        if count and int(count.group(1).replace(",", "")) != len(records):
            raise RuntimeError(f"SDSU reports {count.group(1)} options; parsed {len(records)}")
        return {"records": list(records.values())}

    def parse_search(self, response):
        result = response.meta["playwright_page_methods"][0].result
        if "error" in result:
            self.record_failure("search", result["error"])
            yield from self.advance_department()
            return
        for mode, count in result["counts"].items():
            self.active_summaries[mode]["courses_found"] = count
        courses = result["courses"]
        self.pending_courses = deque(courses[:self.max_courses] if self.max_courses else courses)
        if self.pending_courses:
            yield self.next_course()
        else:
            yield from self.advance_department()

    def next_course(self):
        course = self.pending_courses.popleft()
        self.logger.info("Loading %s (%d courses remain in %s)", course["full_code"], len(self.pending_courses), self.department)
        return self.browser_request(course["url"], self.parse_course, "course", course)

    def parse_course(self, response):
        course = response.meta["argument"]
        result = response.meta["playwright_page_methods"][0].result
        exported = 0
        if "error" in result:
            self.record_failure(course["full_code"], result["error"], course["modes"])
        else:
            records = result["records"]
            for mode in course["modes"]:
                self.active_summaries[mode]["courses_processed"] += 1
                for record in records:
                    if mode == "open" and record["open_or_waitlisted"] != "Open":
                        continue
                    if record["_key"] in self.seen_rows:
                        continue
                    self.seen_rows.add(record["_key"])
                    self.active_summaries[mode]["rows_exported"] += 1
                    exported += 1
                    yield {field: record[field] for field in FIELDS}
            self.logger.info("%s: %d options, %d new CSV rows", course["full_code"], len(records), exported)
        if self.pending_courses:
            yield self.next_course()
        else:
            yield from self.advance_department()

    def record_failure(self, stage, message, modes=None):
        self.failures += 1
        error = f"{stage}: {message}"
        self.logger.error("%s / %s", self.department, error)
        for mode in (modes or self.modes):
            summary = self.active_summaries[mode]
            summary["error"] = (summary["error"] + " ; " + error).strip(" ;")

    def request_failed(self, failure):
        argument = failure.request.meta["argument"]
        course = argument if isinstance(argument, dict) else None
        self.record_failure(course["full_code"] if course else "navigation",
                            str(failure.value), course["modes"] if course else None)
        if course and self.pending_courses:
            yield self.next_course()
        else:
            yield from self.advance_department()

    def advance_department(self):
        for row in self.active_summaries.values():
            row["complete"] = (not row["error"] and not self.max_courses
                               and row["courses_found"] == row["courses_processed"])
        request = self.next_department()
        if request:
            yield request

    async def save_debug(self, page, action, argument, error):
        async def save():
            self.debug_dir.mkdir(parents=True, exist_ok=True)
            label = argument.get("full_code", "") if isinstance(argument, dict) else argument
            stem = re.sub(r"[^\w.-]+", "_", f"{action}_{label}")
            for index, frame in enumerate(page.frames):
                (self.debug_dir / f"{stem}_{index}.html").write_text(await frame.content(), encoding="utf-8")
            (self.debug_dir / f"{stem}.txt").write_text(f"{type(error).__name__}: {error}\nURL: {page.url}\n", encoding="utf-8")
        try:
            await asyncio.wait_for(save(), timeout=5)
        except Exception:
            self.logger.warning("Could not save all diagnostic HTML")

    def closed(self, reason):
        if reason != "finished":
            for row in self.summary:
                if not row["complete"] and not row["error"]:
                    row["error"] = f"Crawler stopped: {reason}"
        self.summary_file.parent.mkdir(parents=True, exist_ok=True)
        with self.summary_file.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["department", "term", "search_mode",
                "courses_found", "courses_processed", "rows_exported", "complete", "error"])
            writer.writeheader()
            writer.writerows(self.summary)
        total = sum(row["rows_exported"] for row in self.summary)
        self.logger.info("Exported %d rows. Coverage report: %s", total, self.summary_file.resolve())
        if self.failures:
            self.logger.error("INCOMPLETE: %d failures; inspect the summary error column", self.failures)
        elif self.max_courses:
            self.logger.warning("PARTIAL DEMO: max_courses=%d", self.max_courses)
