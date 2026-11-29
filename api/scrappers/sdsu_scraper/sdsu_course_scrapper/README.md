SDSU COURSE SCRAPER

INSTALLATION

Open the project folder in VS Code. Make sure it is the folder containing pyproject.toml.

Run these commands in the VS Code PowerShell terminal:

uv python install 3.12
uv sync --python 3.12
uv run python -m playwright install firefox


RUN THE SCRAPER

cd .\ratemycoursesdsu\api\scrappers\sdsu_scraper\

To run the scraper with Firefox visible:

uv run scrapy runspider .\sdsu_courses.py -a headless=false -O .\output\sdsu_courses.csv

To run it without opening Firefox:

uv run scrapy runspider .\sdsu_courses.py -O .\output\sdsu_courses.csv

Error: 
if "error: uv trampoline failed to canonicalize script path"
delete the .venv file and run uv sync

CHANGE THE TERM

The default term is stored in Coursesettings.csv:

Term
Spring 2027

To use a different term for one run:

uv run scrapy runspider .\sdsu_courses.py -a "term=Fall 2026" -O .\output\fall_2026.csv


USEFUL COMMANDS

Run only MATH:

uv run scrapy runspider .\sdsu_courses.py -a departments=MATH -O .\output\math.csv

Search every department in course_codes.csv:

uv run scrapy runspider .\sdsu_courses.py -a departments=all -O .\output\all_courses.csv

Test the scraper with two courses per department:

uv run scrapy runspider .\sdsu_courses.py -a max_courses=2 -a headless=false -O .\output\trial.csv


OUTPUT FILES

The scraper creates:

output\sdsu_courses.csv
Contains the course and section information.

output\crawl_summary.csv
Shows whether each department completed successfully.

output\debug
Contains diagnostic files if the scraper encounters an error.


CHECK THE SUMMARY FILE

Before using the results, open output\crawl_summary.csv.

Look for:

complete=True
An empty error column
courses_processed matching courses_found


OUTPUT COLUMNS

prefix,code,full_code,course_name,professor_name,days,time,additional_professor name,additional_days,additional_times,open_or_waitlisted,term,location,additional location,sdsu_course_url


TROUBLESHOOTING

If uv is not recognized, restart VS Code.

If Firefox is missing, run:

uv run python -m playwright install firefox

If the scraper times out, run:

uv run scrapy runspider .\sdsu_courses.py -a headless=false -a timeout=60 -a operation_timeout=240 -O .\output\sdsu_courses.csv

To run the tests:

uv run python -m unittest -v test_sdsu_courses.py

addtional notes:

| Argument | Default | Meaning |
| --- | --- | --- |
| `term` | From `Coursesettings.csv` | Overrides the term file for this run |
| `settings_file` | `Coursesettings.csv` | Your term settings CSV |
| `departments` | `CS,MATH,STAT,BIOL,CHEM` | Comma-separated prefixes, or `all` |
| `departments_file` | `spiders/course_codes.csv` | Allowed department prefixes |
| `search_mode` | `both` | `both`, `open`, or `all` |
| `headless` | `true` | `false` displays Firefox |
| `timeout` | `45` | Seconds per browser control wait |
| `operation_timeout` | `150` | Seconds allowed for a search or course action |
| `max_courses` | `0` | Course limit per department; zero means unlimited |
| `summary_file` | `output/crawl_summary.csv` | Coverage report path |
| `debug_dir` | `output/debug` | Diagnostic HTML/error files |