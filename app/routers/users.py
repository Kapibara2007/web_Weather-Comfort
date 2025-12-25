from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr

router = APIRouter(prefix="/users", tags=["users"])

# Простая "память" вместо базы
USERS: list[dict] = []
_next_id = 1

class UserCreate(BaseModel):
    email: EmailStr
    name: str | None = None
    age: int | None = None

class UserRead(BaseModel):
    id: int
    email: EmailStr
    name: str | None = None
    age: int | None = None

@router.post("", response_model=UserRead, status_code=201)
def create_user(body: UserCreate):
    global _next_id
    # простая проверка на дубликат email
    if any(u["email"] == body.email for u in USERS):
        raise HTTPException(409, "Email уже существует")
    user = {"id": _next_id, **body.model_dump()}
    USERS.append(user)
    _next_id += 1
    return user

@router.get("", response_model=list[UserRead])
def list_users():
    return USERS
