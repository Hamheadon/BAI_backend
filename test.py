import pyrebase
import requests
from config import FIREBASE_CONFIG
        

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
db.child("test").order_by_child("b").equal_to("c").limit_to_first(1).remove()