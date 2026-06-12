import json

import firebase_admin
import pyrebase
import requests
from firebase_admin import credentials, messaging, storage as fbs

from config import FIREBASE_CONFIG, FIREBASE_CREDENTIALS_PATH, FIREBASE_EMAIL, FIREBASE_PASSWORD


cred = credentials.Certificate(FIREBASE_CREDENTIALS_PATH)


if not firebase_admin._apps:
    firebase_admin.initialize_app(cred, options=FIREBASE_CONFIG)
else:
    firebase_admin.get_app()

def send_to_topic(topic, title, body, data=None, evaded_fb_users: list[str] = None):
    condition_string = ""
    if evaded_fb_users:
        for user in evaded_fb_users:
            evaded_user_fcm_tokens: list[str] = db.child("fcm_data").child(user).child("tokens").get().val()
            if evaded_user_fcm_tokens:
                for token in evaded_user_fcm_tokens:
                    if condition_string:
                        condition_string += " && "
                    condition_string += f"'{token}' != '{user}'"
    condition_string += f"'{topic}' in topics"
    message = messaging.Message(
        notification=messaging.Notification(
            title=title,
            body=body
        ),
        data=data or {},
        topic=topic
    )
    response = messaging.send(message)
    return response

def send_to_device(device_token, title, body, data=None, image_url=None):
    message = messaging.Message(
        notification=messaging.Notification(
            title=title,
            body=body,
            image=image_url
        ),
        data=data or {},
        token=device_token
    )
    response = messaging.send(message)
    return response

# Example condition: "'news' in topics && ('sports' in topics || 'entertainment' in topics)"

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
storage = connect_to_fire("storage")
auth = connect_to_fire("auth")
server_user = auth.sign_in_with_email_and_password(FIREBASE_EMAIL, FIREBASE_PASSWORD)
# to authenticate db queries, use token=server_user['idToken']
pageData =  {"testString": "This ham one test string", "testInt": 2219, "testBool": True}


# while True:
#     prompt = input("Enter a prompt (or 'exit' to quit): ")
#     if prompt.lower() == 'exit':
#         break
#     entering_pageData = True
#     while entering_pageData:
#         pageData_command = input("Continue to enter key-value pairs? (y/n): ")
#         if pageData_command.lower() == 'n':
#             entering_pageData = False
#         else:
#             new_key = input("Enter key: ")
#             new_value = input("Enter value: ")
#             if new_value.isdigit():
#                 new_value = int(new_value)
#             elif new_value.lower() in ['true', 'false']:
#                 new_value = new_value.lower() == 'true'
#             pageData[new_key] = new_value
#     stringified_pageData = json.dumps(pageData)
#     print(f"Sending notification with pageData: {stringified_pageData}")
#     send_to_device(
#     device_token=FCM_TOKEN,
#     title="Test Notification",
#     body="This is a test notification from Firebase Admin SDK",
#     data={"page": "TestPage", "pageData": stringified_pageData})

# db.child("events").child("-OTXaWWpLc8JTR3jlh4t").child("Id").set("-OTXaWWpLc8JTR3jlh4t", token=server_user['idToken'])
# print(storage.child("users").child("meSAH1t3NRQGHXXTyPZlMfqsdQN2").child("events").child("monso.png").put("monso.png", token=server_user['idToken']))
# storage.child("users").child("pc.png").download("/", "downloadd_pic.png", token=server_user['idToken'])
# print(storage.delete("users/pic.png", token=server_user['idToken']))

def delete_in_storage(path):
    """ This method should use the requests library to delete a file in Firebase Storage."""
    # URL encode the path to handle special characters like '/'
    import urllib.parse
    encoded_path = urllib.parse.quote(path, safe='')
    
    url = f"https://firebasestorage.googleapis.com/v0/b/test-fire-eb294.appspot.com/o/{encoded_path}"
    headers = {
        "Authorization": f"Bearer {server_user['idToken']}",
        "Content-Type": "application/json"
    }
    response = requests.delete(url, headers=headers)
    if response.status_code == 204:
        print("File deleted successfully.")
    else:
        print(f"Failed to delete file: {response.status_code} - {response.text}")

def delete_storage_directory(directory_path):
    # Ensure directory path ends with '/'
    if not directory_path.endswith('/'):
        directory_path += '/'

    # bucket = client.bucket(firebaseConfig['storageBucket'])
    bucket = fbs.bucket()
    
    # List and delete all blobs in the directory
    blobs = bucket.list_blobs(prefix=directory_path)
    delete_count = 0
    
    for blob in blobs:
        print(f"Deleting {blob.name}")
        blob.delete()
        delete_count += 1
    
    print(f"Deleted {delete_count} files in directory: {directory_path}")
    return delete_count


# Example usage of delete_in_storage
# delete_storage_directory("users/jeremiah")
