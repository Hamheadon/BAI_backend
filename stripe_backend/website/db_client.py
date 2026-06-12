import firebase_admin
from threading import Thread

import pyrebase
import time
from firebase_admin import auth as firebase_auth, credentials

from config import FIREBASE_CONFIG, FIREBASE_CREDENTIALS_PATH, FIREBASE_EMAIL, FIREBASE_PASSWORD


cred = credentials.Certificate(FIREBASE_CREDENTIALS_PATH)
if not firebase_admin._apps:
    firebase_admin.initialize_app(cred)
else:
    firebase_admin.get_app()


def connect_to_fire(purpose="db"):
    firebase = pyrebase.initialize_app(FIREBASE_CONFIG)
    if purpose == "db":
        db = firebase.database()
        return db
    elif purpose == "storage":
        store = firebase.storage()
        return store
    if purpose == "auth":
        author = firebase.auth()
        return author

db = connect_to_fire()

auth = connect_to_fire("auth")
def repeat_refresh(*args):
    global server_user
    time.sleep(3500)
    server_user.update(auth.sign_in_with_email_and_password(FIREBASE_EMAIL, FIREBASE_PASSWORD))
    repeat_refresh()

server_user = {}
server_user.update(auth.sign_in_with_email_and_password(FIREBASE_EMAIL, FIREBASE_PASSWORD))
Thread(target=repeat_refresh).start()


# to authenticate db queries, use token=server_user['idToken']
