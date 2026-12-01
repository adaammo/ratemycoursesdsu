SDSU RATE MY PROFESSORS SCRAPER

Uses Scrapy, Playwright, and Firefox.

OUTPUT COLUMNS

professor_name,quality,difficulty,would_take_again,rmp_stoplight,rmp_url

STOPLIGHT VALUES

green = Professor found at SDSU.
yellow = Possible match, different school, similar name, multiple matches, or incomplete lookup.
red = No sign of the professor in the allowed SDSU or search-engine results.

Red results must look like this:

professor_name,quality,difficulty,would_take_again,rmp_stoplight,rmp_url
Missing Person,,,,red,

Quality and difficulty are ratings from 0 to 5.
would_take_again is a percentage from 0 to 100.
Missing ratings stay blank.
A real 0% must remain 0.

INSTALL AND RUN IN POWERSHELL

Extract the ZIP and open PowerShell in the sdsu_rmp_scraper folder.

uv sync
uv run python -m playwright install firefox
uv run scrapy runspider .\rate_my_professors.py -a "input=.\sdsu_courses.csv" -a headless=false -O .\rmp_professors.csv

The -O option replaces an existing output file.

USING PIP INSTEAD OF UV

python -m pip install -r .\requirements.txt
python -m playwright install firefox
python -m scrapy runspider .\rate_my_professors.py -a "input=.\sdsu_courses.csv" -a headless=false -O .\rmp_professors.csv

On macOS/Linux, replace .\ with ./.

Linux may require:

python -m playwright install --with-deps firefox

INPUT AND MATCHING

The scraper:

- Reads primary and additional professor columns.
- Supports headers such as additional_professor name.
- Treats spaces and underscores as equivalent.
- Skips empty cells, TBA, TBD, Staff, and similar placeholders.
- Splits names separated by semicolons, pipes, new lines, &, or and.
- Removes duplicate professors across all rows and columns.
- Ignores capitalization, accents, punctuation, titles, and a leading FNU.
- Uses a temporary SQLite database with no fixed row limit.
- Ignores department and course-prefix fields.
- Matches professors using only their name and school.

A strong match requires the full first and last name.
Compatible middle initials or an omitted middle name are allowed.
Initial-only names, shortened names, and spelling variations can only receive yellow.
A shared surname by itself is not enough for a match.

SEARCH PROCESS

For each professor:

1. Check the first 5 SDSU Rate My Professors results.
2. If no strong SDSU match is found, check the first 5 Bing results for RMP professor profiles.
3. Use Google instead of Bing with:

-a search_engine=google

At most 10 results are checked per professor.

Search engines are only used to find profile links.
Ratings are read from the actual RMP profile, not search snippets.

The scraper verifies the professor’s name, school, and profile URL before using ratings.

If multiple profiles are equally plausible, the result is yellow with blank ratings and URL.

OPTIONS

Process only the first three unique professors:

-a limit=3

The default is 0, which processes all professors.

Hide the Firefox window:

-a headless=true

Use Google instead of Bing:

-a search_engine=google

Set the page timeout in seconds:

-a timeout=30

Set the search timeout in seconds:

-a search_timeout=120

Set the delay between requests:

-a delay=1.5

Use custom professor column names:

-a "name_columns=teacher,other_teacher"

IMPORTANT BEHAVIOR

- Errors and incomplete searches produce yellow, never red.
- Browser installation failures, certificate errors, and RMP access blocks stop further RMP requests.
- If a search engine refuses access, that engine is disabled, but SDSU searches continue.
- The scraper does not bypass verification challenges.
- Remaining unverified professors are written as yellow rows with blank ratings and URLs.
- Check the terminal log when yellow results contain no profile information.
