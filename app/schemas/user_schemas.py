from pydantic import BaseModel, ConfigDict, EmailStr
from datetime import datetime
from typing import Optional

class UserCreate(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    email: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class APIKeyCreate(BaseModel):
    rate_limit: Optional[int] = 50 # Default 50 requests per minute

class APIKeyResponse(BaseModel):
    id: int
    user_id: int
    rate_limit: int
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class UserRegisterResponse(BaseModel):
    user: UserResponse
    api_key: str # The raw API key returned once to the client
