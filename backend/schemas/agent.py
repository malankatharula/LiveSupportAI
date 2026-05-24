from pydantic import BaseModel, EmailStr
from datetime import datetime
from typing import Optional


class AgentCreate(BaseModel):
    username: str
    email: EmailStr
    full_name: str
    password: str
    is_admin: bool = False


class AgentLogin(BaseModel):
    username: str
    password: str


class AgentOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    is_active: bool
    is_admin: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str
    agent: AgentOut


class TokenData(BaseModel):
    agent_id: Optional[int] = None
