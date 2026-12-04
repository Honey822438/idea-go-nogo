from typing import Literal

from pydantic import Field

from ._base import Schema


class StudentProfile(Schema):
    """Student profile (M2)."""

    user_id: str
    skills: list[str] = []
    hours_per_week: float = Field(ge=0, le=168)
    weeks_available: float = Field(ge=0)
    team_size: int = Field(ge=1)
    compute: Literal["laptop", "free_gpu", "paid"] = "laptop"
    goal: Literal["startup", "portfolio", "course_project"]
    interests: list[str] = []
    version: int = Field(default=1, ge=1)

    @property
    def available_hours(self) -> float:
        return self.hours_per_week * self.weeks_available * self.team_size
