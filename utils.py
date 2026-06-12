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