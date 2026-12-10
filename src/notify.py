"""Always logs in-app; optionally emails via Gmail SMTP (free)."""
import os, smtplib
from email.message import EmailMessage
from . import db

def send(to_contact: str, message: str):
    db.add_notification(to_contact, message)
    user, pw = os.getenv("SMTP_USER"), os.getenv("SMTP_APP_PASSWORD")
    if user and pw and "@" in (to_contact or ""):
        try:
            msg = EmailMessage(); msg["Subject"] = "Lost & Found Detective"
            msg["From"], msg["To"] = user, to_contact; msg.set_content(message)
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
                s.login(user, pw); s.send_message(msg)
        except Exception as e:
            print("Email failed, in-app notification kept:", e)
