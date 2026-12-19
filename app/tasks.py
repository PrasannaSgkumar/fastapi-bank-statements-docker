import smtplib
from datetime import datetime, time, timedelta, date
from decimal import Decimal

from sqlalchemy import select
from app.pdf_utils import build_statement_pdf
from app.celery_app import celery_app
from app.database import SessionLocal
from app.models import (
    RequestStatus,
    StatementRequest,
    Transaction,
    TransactionType,
    User,
)
import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()



def send_statement_email(to_email, name, period, masked_account, pdf_bytes, filename):
    
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    print("SMTP debug:", smtp_user, len(smtp_password or ""), smtp_host, smtp_port)

    msg = EmailMessage()
    msg["From"] = f"FAST API Bank <{smtp_user}>"
    msg["To"] = to_email
    msg["Subject"] = f"Your FAST API account statement ({period})"
    msg.set_content(
        f"Dear {name},\n\n"
        f"Please find attached your account statement for {period}.\n"
        f"Account: {masked_account}\n\n"
        "This is an automated message. Please do not reply.\n\n"
        "Regards,\nFAST API Bank"
    )
    msg.add_attachment(
        pdf_bytes, maintype="application", subtype="pdf", filename=filename
    )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)

def _mark_failed(db, request_id, message):
    req = db.get(StatementRequest, request_id)
    if req is not None:
        req.status = RequestStatus.FAILED
        req.error_message = message[:500]
        db.commit()


@celery_app.task(bind=True, max_tries=3, default_retry_delay=60)
def process_statement_request(self, statement_request_id: int):
    db=SessionLocal()
    try:
        req=db.get(StatementRequest, statement_request_id)
        if req is None and req.status== RequestStatus.COMPLETED:
            return
        req.status=RequestStatus.PROCESSING
        db.commit()
        user=db.get(User, req.user_id)
        start=datetime.combine(req.from_date, time.min)
        end=datetime.combine(req.to_date + timedelta(days=1), time.min)
        opening = db.scalar(
            select(Transaction.balance_after)
            .where(Transaction.user_id == user.id, Transaction.created_at < start)
            .order_by(Transaction.created_at.desc(), Transaction.id.desc())
            .limit(1)
        )
        if opening is None:
            opening = Decimal("0.00")

        transactions=db.scalars(select(Transaction)
                                .where(Transaction.user_id==user.id, 
                                       Transaction.created_at>=start,
                                       Transaction.created_at<end,)
                                       .order_by(Transaction.created_at.asc())).all()

        total_credit = sum(
            (t.amount for t in transactions if t.type == TransactionType.CREDIT),
            Decimal("0.00"),
        )
        total_debit = sum(
            (t.amount for t in transactions if t.type == TransactionType.DEBIT),
            Decimal("0.00"),
        )
        closing=transactions[-1].balance_after if transactions else opening

        pdf_bytes = build_statement_pdf(
            user, req.from_date, req.to_date,
            opening, closing, total_credit, total_debit, transactions,
        )

        period = f"{req.from_date:%d %b %Y} to {req.to_date:%d %b %Y}"
        masked = "X" * (len(user.account_number) - 4) + user.account_number[-4:]
        filename = f"statement_{req.from_date}_to_{req.to_date}.pdf"

        send_statement_email(user.email, user.name, period, masked, pdf_bytes, filename)

        req.status = RequestStatus.COMPLETED
        req.completed_at = datetime.now()
        req.error_message = None
        db.commit()

    except (smtplib.SMTPException, OSError) as exc:
        db.rollback()
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        _mark_failed(db, statement_request_id, f"Email failed: {exc}")
    except Exception as exc:
        db.rollback()
        _mark_failed(db, statement_request_id, f"Unexpected error: {exc}")
    finally:
        db.close()
    