from collections import defaultdict
from uuid import UUID

from supabase import Client
from fastapi import HTTPException, status
from schemas.reviews_schema import ProfessorStatsResponse, ReviewUpdate


class ReviewService():
    def __init__(self, supabase: Client):
        self.supabase = supabase

    async def _get_review_or_404(self, review_id: UUID, client: Client | None = None) -> dict:
        db = client or self.supabase
        try:
            response = (
                db
                .table("reviews")
                .select("*")
                .eq("id", str(review_id))
                .limit(1)
                .execute()
            )
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Oops! This request seems to have had an error. Maybe refresh to try again."
            )

        if not response.data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Review not found."
            )
        return response.data[0]

    def _assert_owner(self, review: dict, user_id: UUID) -> None:
        owner_id = review.get("user_id")
        if owner_id is None or str(owner_id) != str(user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to modify this review."
            )

    async def update_review(
        self,
        review_id: UUID,
        user_id: UUID,
        review: ReviewUpdate,
        read_client: Client | None = None,
    ) -> dict:
        # Read with public client when provided — authenticated RLS can hide rows on SELECT.
        existing = await self._get_review_or_404(review_id, client=read_client)
        self._assert_owner(existing, user_id)

        row = {
            "rating": review.rating,
            "difficulty": review.difficulty,
            "professor": review.professor,
            "title": review.title,
            "body": review.body,
            "grade": review.grade,
        }

        try:
            update_result = (
                self.supabase
                .table("reviews")
                .update(row)
                .eq("id", str(review_id))
                .select("*")
                .execute()
            )
            if update_result.data:
                return update_result.data[0]

            # Update may succeed under RLS without returning rows; re-read publicly.
            refreshed = await self._get_review_or_404(review_id, client=read_client)
            if (
                refreshed.get("title") == row["title"]
                and refreshed.get("body") == row["body"]
                and int(refreshed.get("rating")) == row["rating"]
                and int(refreshed.get("difficulty")) == row["difficulty"]
            ):
                return refreshed

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Could not update this review. Supabase RLS blocked the write. "
                    "Add SUPABASE_SERVICE_ROLE_KEY to api/dev.env, or run "
                    "database/code/reviews_owner_write_policies.sql in Supabase."
                ),
            )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Oops! This request seems to have had an error. Maybe refresh to try again."
            )

    async def delete_review(
        self,
        review_id: UUID,
        user_id: UUID,
        read_client: Client | None = None,
    ) -> None:
        existing = await self._get_review_or_404(review_id, client=read_client)
        self._assert_owner(existing, user_id)

        try:
            (
                self.supabase
                .table("reviews")
                .delete()
                .eq("id", str(review_id))
                .execute()
            )
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Oops! This request seems to have had an error. Maybe refresh to try again."
            )

    async def add_professor_stats(self, course_id: str) -> list[ProfessorStatsResponse]:
        try:
            response = (
                self.supabase
                .table("reviews")
                .select("professor, rating, difficulty")
                .eq("course_id", course_id)
                .execute()
            )

            professor_data = defaultdict(
                lambda: {
                    "rating_total": 0.0,
                    "difficulty_total": 0.0,
                    "review_count": 0,
                }
            )

            for review in response.data or []:
                professor_name = review.get("professor")

                if not professor_name:
                    continue

                professor = professor_data[professor_name]

                professor["rating_total"] += float(review["rating"])
                professor["difficulty_total"] += float(review["difficulty"])
                professor["review_count"] += 1

            results = []

            for professor_name, stats in professor_data.items():
                count = stats["review_count"]

                results.append(
                    {
                        "professor": professor_name,
                        "average_rating": round(
                            stats["rating_total"] / count,
                            2
                        ),
                        "average_difficulty": round(
                            stats["difficulty_total"] / count,
                            2
                        ),
                        "review_count": count,
                    }
                )

            results.sort(
                key=lambda professor: professor["review_count"],
                reverse=True
            )
            return results
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail = "Oops! This request seems to have had an error. Maybe refresh to try again."
            )
