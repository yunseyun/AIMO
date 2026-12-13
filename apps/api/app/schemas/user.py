from pydantic import BaseModel, ConfigDict


class MeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str  # Supabase 인증 사용자 UUID
    name: str | None
