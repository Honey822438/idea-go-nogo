from typing import Literal

from pydantic import BaseModel, Field

Goal = Literal["startup", "portfolio", "course_project"]
Compute = Literal["laptop", "free_gpu", "paid"]


class StudentProfile(BaseModel):
    user_id: str
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(ge=0, le=168)
    weeks_available: int = Field(ge=0, le=520)
    team_size: int = Field(ge=1, le=20)
    compute: Compute = "laptop"
    goal: Goal
    interests: list[str] = Field(default_factory=list)

    @property
    def available_hours(self) -> float:
        return self.hours_per_week * self.weeks_available * self.team_size
