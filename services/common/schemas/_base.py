from pydantic import BaseModel, ConfigDict


class Schema(BaseModel):
    """Base for all schemas: unknown fields are allowed (field lists are minimums)."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)
