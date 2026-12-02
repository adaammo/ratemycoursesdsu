from uuid import UUID
from supabase import Client
from schemas.courses_schemas import (
    CourseBase,
    CourseDetailResponse,
    CourseCatalogResponse,
)
from schemas.reviews_schema import ReviewBase, ReviewCreate
from fastapi import HTTPException, status


class CourseService:


    def __init__(self, supabase: Client):
        self.supabase = supabase


    async def read_courses_database(self) -> dict[str, list[CourseBase]] :
        # call the courses table, select all the data and execute the query
        try:
            query = self.supabase.table("courses").select("*")
            result = query.execute()
            courses_grouped : dict[str, list[CourseBase]] = {}
            for course in result.data:
                # course is a dict. unpack it as what the pydantic model
                course_data = CourseBase(**course)
                courses_grouped.setdefault(course_data.prefix, []).append(course_data)
            return courses_grouped
        except HTTPException as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail = "Something happened internally."
            )
    async def read_course_catalog(
    self,
    course_prefix: str
) -> list[CourseCatalogResponse]:
        try:
            normalized_prefix = course_prefix.strip().upper()

            course_result = (
                self.supabase
                .table("courses")
                .select("*")
                .eq("prefix", normalized_prefix)
                .execute()
            )

            courses = course_result.data or []

            if not courses:
                return []

            course_ids = [course["id"] for course in courses]

            reviews_result = (
                self.supabase
                .table("reviews")
                .select("course_id,rating,difficulty")
                .in_("course_id", course_ids)
                .execute()
            )

            reviews = reviews_result.data or []

            stats_by_course = {}

            for course in courses:
                course_id = str(course["id"])
                stats_by_course[course_id] = {
                    "review_count": 0,
                    "rating_total": 0.0,
                    "difficulty_total": 0.0,
                }

            for review in reviews:
                course_id = str(review["course_id"])

                if course_id in stats_by_course:
                    stats_by_course[course_id]["review_count"] += 1
                    stats_by_course[course_id]["rating_total"] += float(
                        review["rating"]
                    )
                    stats_by_course[course_id]["difficulty_total"] += float(
                        review["difficulty"]
                    )

            catalog_courses = []

            for course in courses:
                course_id = str(course["id"])
                stats = stats_by_course[course_id]
                review_count = stats["review_count"]

                if review_count > 0:
                    average_rating = round(
                        stats["rating_total"] / review_count,
                        2
                    )
                    average_difficulty = round(
                        stats["difficulty_total"] / review_count,
                        2
                    )
                else:
                    average_rating = None
                    average_difficulty = None

                catalog_courses.append(
                    CourseCatalogResponse(
                        **course,
                        review_count=review_count,
                        average_rating=average_rating,
                        average_difficulty=average_difficulty,
                    )
                )

            return catalog_courses

        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Something happened internally."
            )

    async def search_courses(self, search_query: str) -> list[CourseBase]:
        try:
            # Remove extra spaces and make the search case-insensitive
            query = search_query.strip().casefold()

            if not query:
                return []

            searchable_fields = (
                "prefix",
                "code",
                "full_code",
                "course_name"
            )

            matches = []
            seen_ids = set()
            page_size = 500
            offset = 0

            # Retrieve courses in batches to avoid the database row limit
            while True:
                result = (
                    self.supabase
                    .table("courses")
                    .select("*")
                    .order("id")
                    .range(offset, offset + page_size - 1)
                    .execute()
                )

                courses = result.data or []

                if not courses:
                    break

                for course in courses:
                    # Check each searchable field for a partial match
                    is_match = any(
                        query in str(course[field]).casefold()
                        for field in searchable_fields
                    )

                    course_id = course["id"]

                    # Prevent the same course from appearing twice
                    if is_match and course_id not in seen_ids:
                        matches.append(CourseBase(**course))
                        seen_ids.add(course_id)

                offset += len(courses)

            return matches

        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Something happened internally."
            )

    async def read_single_course(self, course_id: str) -> CourseDetailResponse :
        # call the courses table, select all the data and execute the query
        try:
            course_result = (
                self.supabase
                .table("courses")
                .select("*")
                .eq("id", str(course_id))
                .limit(1)
                .execute()
            )
            if not course_result.data:
                raise HTTPException(
                    status_code=404,
                    detail="Course not found. Please search for a course that exists."
                )
            course = CourseBase(**course_result.data[0])
            reviews_result = (
                    self.supabase
                    .table("reviews")
                    .select("*")
                    .eq("course_id", str(course_id))
                    .execute()
                )
            reviews = [
                ReviewBase(
                    **{
                        **review,
                        "id": str(review["id"]),
                        "course_id": str(review["course_id"]),
                        "user_id": str(review["user_id"]) if review.get("user_id") else None,
                        "created_at": str(review["created_at"]),
                    }
                )
                for review in reviews_result.data
            ]
            num_of_reviews = len(reviews)
            average_rating = 0.0
            average_difficulty = 0.0
            if num_of_reviews != 0 :
                average_rating = (sum(r.rating for r in reviews)) / num_of_reviews
                average_difficulty = (sum(r.difficulty for r in reviews)) / num_of_reviews

            return CourseDetailResponse(
                course=course,
                reviews=reviews,
                review_count = num_of_reviews,
                average_rating=average_rating,
                average_difficulty = average_difficulty
            )
        except Exception:
            raise
        except HTTPException as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail = "Something happened internally."
            )


    # function to create a review for the course
    async def create_course_review(self, course_id: UUID, review: ReviewCreate):

        try:
            # create a row object using review attributes to insert into the reviews table
            row = {
            "course_id": str(course_id),
            "user_id": review.user_id,
            "rating": review.rating,
            "difficulty": review.difficulty,
            "professor": review.professor,
            "title": review.title,
            "body": review.body,
            "grade": review.grade
            }

            # insert the new row into the reviews table
            insert_result = (self.supabase.table("reviews").insert(row).execute())

            # return the newly inserted row
            return insert_result.data[0]

        # if insert fails, raise an HTTP 500 error
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Something happened internally."
            )
