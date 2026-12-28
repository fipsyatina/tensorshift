from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Message(Strict):
    role: Literal["user", "system", "assistant"]
    content: str = Field(pattern=r"\S")


Limit = Annotated[int, Field(ge=1, le=1024)]


class Chat(Strict):
    model_config = ConfigDict(
        json_schema_extra={
            "not": {"required": ["max_tokens", "max_completion_tokens"]},
            "description": "Buffered text only. End with a user message. Omit unused token aliases.",
        }
    )
    messages: list[Message] = Field(min_length=1)
    model: Literal["tensorshift/auto"]
    stream: bool = Field(default=False, json_schema_extra={"const": False})
    max_completion_tokens: Limit | None = None
    max_tokens: Limit | None = None

    @field_validator("max_tokens", "max_completion_tokens")
    @classmethod
    def supplied(cls, value: int | None) -> int:
        if value is None:
            raise ValueError
        return value

    @model_validator(mode="after")
    def check_options(self) -> Self:
        if (
            self.stream
            or self.messages[-1].role != "user"
            or (self.max_tokens and self.max_completion_tokens)
        ):
            raise ValueError
        return self


UID = r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"


class Verdict(Strict):
    request_id: str = Field(pattern="^req_" + UID)
    attempt_id: str = Field(pattern="^att_" + UID)
    dataset_version: str = Field(min_length=1, max_length=100)
    validator_version: str = Field(min_length=1, max_length=100)
    verdict: Literal["pass", "fail"]
