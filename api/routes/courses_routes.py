from uuid import UUID
from fastapi import APIRouter, Depends, Query
from typing import Annotated
from schemas.reviews_schema import ReviewCreate
from services.courses_service import CourseService
from schemas.courses_schemas import (
    CourseBase,
    CourseDetailResponse,
    CourseCatalogResponse,
    CourseWithProfessors
)
from dep.supabase import get_supabase_public
router = APIRouter(prefix="/courses")

@router.get("/", response_model=dict[str, list[CourseBase]])
async def get_all_courses(
    supabase=Depends(get_supabase_public)
):
    service = CourseService(supabase=supabase)
    return await service.read_courses_database()


@router.get(
    "/prefix/{course_prefix}",
    response_model=list[CourseCatalogResponse]
)
async def get_courses_by_prefix(
    course_prefix: str,
    supabase=Depends(get_supabase_public)
):
    service = CourseService(supabase=supabase)
    return await service.read_course_catalog(course_prefix)

@router.get("/search", response_model=list[CourseWithProfessors])
async def search_courses(
    query: str = Query(min_length=1),
    supabase=Depends(get_supabase_public)
):
    service = CourseService(supabase=supabase)
    return await service.search_courses(query)

# NEEDS IMPLEMENTATION
@router.get("/{course_id}", response_model=CourseDetailResponse)
async def get_course_information(
    course_id: str, 
    supabase = Depends(get_supabase_public) 
):
    service = CourseService(supabase=supabase) 
    return await service.read_single_course(course_id) 

# Issue #5 on github
@router.get("/{course_id}/reviews")
async def get_course_reviews(
    course_id: UUID,
    limit: Annotated[int, Query(ge=1, le=100)] = 20, 
    offset: Annotated[int, Query(ge=0)] = 0, 
    supabase = Depends(get_supabase_public)
):
    pass

@router.post("/{course_id}/reviews/create") # route to create a review for the course
async def create_course_review( # asyncronous function to create a review for the course
    course_id: UUID, # course_id is the id of the course that is being requested
    review: ReviewCreate, # review is the incoming review data (ReviewCreate payload)
    supabase = Depends(get_supabase_public), # database client injected by FASTAPI
):
    service = CourseService(supabase=supabase) # build service with the DB client
    return await service.create_course_review(course_id, review) # call service method that inserts into the reviews table
