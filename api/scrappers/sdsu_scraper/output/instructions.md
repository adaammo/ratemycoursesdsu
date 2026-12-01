uv sync;
cd ratemycoursesdsu/api/scrappers/sdsu_scraper;
uv run scrapy runspider .\sdsu_course_scrapper\sdsu_courses.py -a "term=Spring 2027" -a "departments=all" -O .\output\sdsu_courses.csv;
uv run scrapy runspider .\sdsu_rpm_scrapper\rate_my_professors.py -a "input=.\output\sdsu_courses.csv" -O .\output\rmp_professors.csv;