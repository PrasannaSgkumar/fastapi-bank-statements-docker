import os
import smtplib

from dotenv import load_dotenv

load_dotenv()

user = os.getenv("SMTP_USER")
password = os.getenv("SMTP_PASSWORD")
print("user:", user, "| password loaded:", bool(password))

print("Trying port 465 (SSL)...")
try:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(user, password)
        print("465 login OK")
except Exception as e:
    print("465 failed:", repr(e))

print("Trying port 587 (STARTTLS)...")
try:
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as s:
        s.starttls()
        s.login(user, password)
        print("587 login OK")
except Exception as e:
    print("587 failed:", repr(e))
    