import string 
import random
import sys
from .db_client import db
generate_string = lambda n: ''.join(random.choice(string.ascii_uppercase + string.digits) for _ in range(n))

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from config import SMTP_PASSWORD, SMTP_PORT, SMTP_SERVER, SMTP_USERNAME


smtp_server = SMTP_SERVER
smtp_port = SMTP_PORT
smtp_username = SMTP_USERNAME
smtp_password = SMTP_PASSWORD

def send_email(to_email, subject, body):
    msg = MIMEMultipart()
    msg['From'] = smtp_username
    msg['To'] = to_email
    msg['Subject'] = subject

    msg.attach(MIMEText(body, 'plain'))

    try:
        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(smtp_username, smtp_password)
            server.sendmail(smtp_username, to_email, msg.as_string())
        print(f"Email sent to {to_email}")
    except Exception as e:
        print(f"Failed to send email: {e}")


def header_is_complete(header) -> bool:
    """
    Expect Authorization and X-User-Id headers to be present.
    Returns True if both headers are present and the token is valid, False otherwise.
    """
    if not header:
        return False
    if "Authorization" not in header or "X-User-Id" not in header:
        return False
    token = header.get("Authorization").split(" ")[1]
    user_id = header.get("X-User-Id")
    try:
        db.child("sensitiveData").child(user_id).child("token_test").get(token=token).val()
        return token, user_id
    except Exception as e:
        print(f"Error checking token validity: {e}", file=sys.stderr)
        return False
