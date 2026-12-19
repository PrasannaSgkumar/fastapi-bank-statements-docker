from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from argon2 import PasswordHasher
from app.tasks import process_statement_request
from app.models import RequestStatus
from app.database import SessionLocal
from app.models import TransactionType, User, Transaction, StatementRequest
from app.schemas import LoginResponse, UserCreate, UserRead, UserBalanceRead, TransactionCreate, TransactionRead, StatementRequestCreate, UserUpdate
from datetime import date, timedelta

from app.models import RequestStatus, StatementRequest
from app.schemas import StatementRequestCreate, StatementRequestRead



app=FastAPI(title="Banking API", version="1.0.0")

ph=PasswordHasher()

def get_db():
    db=SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
def health_check():
    return {"status": "healthy"}



@app.post("/users", response_model=UserCreate, status_code=status.HTTP_201_CREATED)
def create_user(user: UserCreate, db: Session = Depends(get_db)):
    hashed_password=ph.hash(user.password)
    db_user=User(name=user.name, email=user.email, hashed_password=hashed_password)

    try:
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    return db_user


@app.get("/users", response_model=list[UserRead])
def get_all_users(db: Session =Depends(get_db)):
    users=db.execute(select(User)).scalars().all()
    return users


@app.get("/users/{user_id}", response_model=UserRead)
def get_user(user_id: int, db: Session=Depends(get_db)):
    user=db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is  None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user

@app.patch("/users/{user_id}", response_model=UserRead)
def update_user(user_id: int, user: UserUpdate, db: Session = Depends(get_db)):
    db_user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if db_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    for key, value in user.model_dump(exclude_unset=True).items():
        setattr(db_user, key, value)

    db.commit()
    db.refresh(db_user)
    return db_user

@app.post("/users/login", response_model=LoginResponse)
def user_login(email:str, password:str, db:Session=Depends(get_db)):
    user=db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    try:
        ph.verify(user.hashed_password, password)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    return {"message": "Login successful", "email": user.email}


@app.get("/users/{user_id}/balance", response_model=UserBalanceRead)
def get_user_balance(user_id: int, db:Session=Depends(get_db)):
    user_balance=db.execute(select(User.balance).where(User.id==user_id)).scalar_one_or_none()
    if user_balance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return {"id": user_id, "balance": user_balance}


@app.get("/users/{user_id}/transactions", response_model=list[TransactionRead])
def get_user_transactions(user_id:int, db:Session=Depends(get_db)):
    transactions=db.execute(select(Transaction).where(Transaction.user_id==user_id)).scalars().all()
    if len(transactions)==0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No transactions found for this user",
        )
    return transactions


@app.post("/users/{user_id}/transactions", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
def create_transaction(user_id:int, transaction:TransactionCreate, db:Session=Depends(get_db)):
    user=db.execute(select(User).where(User.id==user_id)).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    if transaction.type==TransactionType.DEBIT and user.balance<transaction.amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insufficient balance for withdrawal",
        )
    new_balance=user.balance+transaction.amount if transaction.type==TransactionType.CREDIT else user.balance-transaction.amount
    db_transaction=Transaction(
        user_id=user_id,
        amount=transaction.amount,
        type=transaction.type,
        balance_after=new_balance,
        description=transaction.description,
    )
    user.balance=new_balance
    db.add(db_transaction)
    db.commit()
    db.refresh(db_transaction)
    return db_transaction



@app.post(
    "/users/{user_id}/statements",
    response_model=StatementRequestRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_statement(
    user_id: int,
    statement_request: StatementRequestCreate,
    db: Session = Depends(get_db),
):
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if statement_request.from_date > statement_request.to_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid date range",
        )

    if statement_request.to_date > date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="to_date cannot be in the future",
        )

    if (statement_request.to_date - statement_request.from_date) > timedelta(days=366):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Date range cannot exceed 12 months",
        )

    new_request = StatementRequest(
        user_id=user_id,
        from_date=statement_request.from_date,
        to_date=statement_request.to_date,
        status=RequestStatus.PENDING,
    )
    db.add(new_request)
    db.commit()
    db.refresh(new_request)

    # Trigger Celery task to process the statement request
    try:
        process_statement_request.delay(new_request.id)
    except Exception:
        new_request.status = RequestStatus.FAILED
        new_request.error_message = "Could not queue the job"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Statement service unavailable",
        )

    return new_request




@app.get(
    "/users/{user_id}/statements/{statement_id}",
    response_model=StatementRequestRead,
)
def get_statement_status(
    user_id: int,
    statement_id: int,
    db: Session = Depends(get_db),
):
    stmt_request = db.execute(
        select(StatementRequest).where(
            StatementRequest.id == statement_id,
            StatementRequest.user_id == user_id,
        )
    ).scalar_one_or_none()

    if stmt_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Statement request not found",
        )
    return stmt_request