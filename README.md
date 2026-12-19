# FastAPI Bank: Account & Statement Service

A backend service for user accounts, credit/debit transactions and
asynchronous statement generation. When a user requests a statement,
the API responds immediately while a Celery worker builds a PDF with
ReportLab and emails it to the registered address.

**Stack:** FastAPI, PostgreSQL, SQLAlchemy, Pydantic, Celery, Redis,
ReportLab, Docker Compose
