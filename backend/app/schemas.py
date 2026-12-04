from pydantic import BaseModel, EmailStr, ConfigDict
class LoginIn(BaseModel):
    email: EmailStr
    password: str
class UserCreate(BaseModel):
    email: EmailStr
    full_name: str
    password: str
    role: str = "teacher"
class ClassIn(BaseModel):
    name: str
    section: str = "A"
    academic_year: str = "2026-27"
class StudentIn(BaseModel):
    roll_number: str
    full_name: str
    class_id: int
    section: str = "A"
    email: EmailStr | None = None
    phone: str | None = None
class SessionIn(BaseModel):
    class_id: int
    subject: str
class CorrectIn(BaseModel):
    status: str
    reason: str
class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)
class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
class ClassOut(ORM):
    id: int
    name: str
    section: str
    academic_year: str
class StudentOut(ORM):
    id: int
    roll_number: str
    full_name: str
    email: str | None
    class_id: int
    section: str
