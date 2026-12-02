from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from services.review_service import ReviewService
from schemas.reviews_schema import ProfessorStatsResponse, ReviewUpdate
from schemas.user_schema import UserModel
from dep.supabase import get_supabase_public, get_supabase_service, get_user

router = APIRouter(prefix="/reviews")


@router.get("/{course_id}/professors", response_model=list[ProfessorStatsResponse])
async def get_course_professors(
    course_id: str,
    supabase=Depends(get_supabase_public)
):
    service = ReviewService(supabase=supabase)
    return await service.add_professor_stats(course_id)


@router.patch("/{review_id}")
async def update_review(
    review_id: UUID,
    review: ReviewUpdate,
    user: UserModel = Depends(get_user),
    supabase=Depends(get_supabase_service),
    supabase_public=Depends(get_supabase_public),
):
    # Ownership is enforced in the service; service-role client bypasses RLS for the write.
    service = ReviewService(supabase=supabase)
    return await service.update_review(
        review_id, user.id, review, read_client=supabase_public
    )


@router.delete("/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(
    review_id: UUID,
    user: UserModel = Depends(get_user),
    supabase=Depends(get_supabase_service),
    supabase_public=Depends(get_supabase_public),
):
    service = ReviewService(supabase=supabase)
    await service.delete_review(review_id, user.id, read_client=supabase_public)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
