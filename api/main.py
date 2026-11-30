import csv
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

origins = [
    "http://localhost:3000",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

COURSES_FILE = Path(__file__).resolve().parents[1] / "database" / "seeds" / "cs_courses_split.csv"


def load_courses() -> list[dict[str, str]]:
    with COURSES_FILE.open(encoding="utf-8", newline="") as courses_file:
        return list(csv.DictReader(courses_file))


@app.get("/")
def root():
    return {"Test for backend": True}


@app.get("/courses")
def search_courses(keyword: str = Query(min_length=1)) -> list[dict[str, str]]:
    search_term = keyword.strip().casefold()
    if not search_term:
        return []

    return [
        course
        for course in load_courses()
        if search_term
        in " ".join(
            (course["prefix"], course["code"], course["full_code"], course["course_name"])
        ).casefold()
    ]


@app.get("/courses/{full_code}")
def get_course(full_code: str) -> dict[str, str]:
    normalized_code = full_code.strip().casefold()
    course = next(
        (course for course in load_courses() if course["full_code"].casefold() == normalized_code),
        None,
    )
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return course