from uuid import UUID
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class StageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(min_length=1, max_length=50, pattern=r"^[a-z][a-z0-9_]*$")
    name: str = Field(min_length=1, max_length=120)


class StageUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)


class StageReorder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage_ids: list[UUID]

    @field_validator("stage_ids")
    @classmethod
    def unique_ids(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("Stage IDs must be unique")
        return values


class StageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    name: str
    position: int
    is_active: bool
    is_won: bool
    is_lost: bool
    is_system: bool
    created_at: AwareDatetime
    updated_at: AwareDatetime


class StageList(BaseModel):
    items: list[StageResponse]
    total: int
    page: int
    page_size: int
