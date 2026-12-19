from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.models import RequestStatus, TransactionType




class LoginResponse(BaseModel):
    message: str
    email: EmailStr


# ---------- Users ----------
class UserCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)
    account_number: str = Field(..., min_length=10, max_length=20)
    address: Optional[str] = Field(None, max_length=500)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    balance: Decimal
    created_at: datetime
    account_number: str
    address: Optional[str]

class UserUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    password: Optional[str] = Field(None, min_length=8, max_length=72)
    account_number: Optional[str] = Field(None, min_length=10, max_length=20)
    address: Optional[str] = Field(None, max_length=500)

class UserBalanceRead(BaseModel):

    id: int
    balance: Decimal


# ---------- Transactions ----------
class TransactionCreate(BaseModel):
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    type: TransactionType
    description: Optional[str] = Field(None, max_length=255)


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    amount: Decimal
    type: TransactionType
    balance_after: Decimal
    description: Optional[str] = None
    created_at: datetime


# ---------- Statement requests ----------
class StatementRequestCreate(BaseModel):
    from_date: date
    to_date: date

    @model_validator(mode="after")
    def check_date_order(self):
        if self.to_date < self.from_date:
            raise ValueError("to_date cannot be before from_date")
        return self


class StatementRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    from_date: date
    to_date: date
    status: RequestStatus
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None