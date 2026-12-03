from pydantic import BaseModel, Field
from uuid import UUID

from schemas.reviews_schema import ReviewBase

class CourseSection(BaseModel):
    course_name: str
    term: str
    days: str
    time: str | None = None
    location: str | None = None
    additional_professor_name: str | None = None
    additional_days: str | None = None
    additional_times: str | None = None
    additional_location: str | None = None
    enrollment_status: str
    sdsu_course_url: str
    url_shared: bool = False

class Professor(BaseModel):
    name: str
    sections: list[CourseSection] = Field(default_factory=list)

class CourseBase(BaseModel):
    id: str
    prefix: str = Field(max_length=10)
    code: str = Field(max_length=10)
    full_code: str = Field(max_length=25)
    course_name: str = Field(max_length=255)
    
class CourseWithProfessors(CourseBase):
    professors: list[Professor] = Field(default_factory=list)
# if courses are ever created
class CourseCreate(BaseModel):
    prefix: str = Field(max_length=10)
    code: str = Field(max_length=10)
    full_code: str = Field(max_length=25)
    course_name: str = Field(max_length=255)

class CourseDetailResponse(BaseModel):
    course: CourseWithProfessors
    reviews: list[ReviewBase]
    review_count: int
    average_rating: float
    average_difficulty: float

class CourseCatalogResponse(CourseWithProfessors):
    review_count: int
    average_rating: float | None = None
    average_difficulty: float | None = None

class CourseReview(BaseModel):
    id: str
    rating: int
