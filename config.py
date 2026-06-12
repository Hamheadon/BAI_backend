import os

from dotenv import load_dotenv


load_dotenv()


def get_env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


FIREBASE_CREDENTIALS_PATH = get_env("FIREBASE_CREDENTIALS_PATH", "secret_key.json")

FIREBASE_CONFIG = {
    "apiKey": get_env("FIREBASE_API_KEY"),
    "authDomain": get_env("FIREBASE_AUTH_DOMAIN"),
    "databaseURL": get_env("FIREBASE_DATABASE_URL"),
    "projectId": get_env("FIREBASE_PROJECT_ID"),
    "storageBucket": get_env("FIREBASE_STORAGE_BUCKET"),
    "messagingSenderId": get_env("FIREBASE_MESSAGING_SENDER_ID"),
    "appId": get_env("FIREBASE_APP_ID"),
    "measurementId": get_env("FIREBASE_MEASUREMENT_ID"),
}

FIREBASE_EMAIL = get_env("FIREBASE_EMAIL")
FIREBASE_PASSWORD = get_env("FIREBASE_PASSWORD")

GOOGLE_OAUTH_CLIENT_SECRET = get_env("GOOGLE_OAUTH_CLIENT_SECRET")

SMTP_SERVER = get_env("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(get_env("SMTP_PORT", "587"))
SMTP_USERNAME = get_env("SMTP_USERNAME")
SMTP_PASSWORD = get_env("SMTP_PASSWORD")

STRIPE_API_KEY = get_env("STRIPE_API_KEY")
STRIPE_ACCOUNT_SESSION_ID = get_env("STRIPE_ACCOUNT_SESSION_ID")