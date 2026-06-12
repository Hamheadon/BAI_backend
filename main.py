import sys
import os
from time import time
import traceback
from firebase_admin import auth as firebase_admin_auth
from flask import Flask
from flask_restful import Api, Resource, reqparse, request
import requests
from db_client import *
import string
import random

from config import GOOGLE_OAUTH_CLIENT_SECRET
from utils import send_email

# Note: app instance is created by the app factory. Use `register_resources(app)` to attach API resources.
generate_number = lambda n: int(''.join(random.choice(string.digits) for _ in range(n)))

token_refresh_args = reqparse.RequestParser()
token_refresh_args.add_argument("refresh_token", type=str, help="Refresh token is required", required=True)
token_refresh_args.add_argument("client_id", type=str, help="Client ID is required", required=True)

access_token_args = reqparse.RequestParser()
access_token_args.add_argument("code", type=str, help="Authorization code is required", required=True)
access_token_args.add_argument("client_id", type=str, help="Client ID is required", required=True)
access_token_args.add_argument("redirect_uri", type=str, help="Redirect URI is required", required=True)
access_token_args.add_argument("code_verifier", type=str, help="Code verifier is required", required=True)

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

class BaseEndpoint(Resource):
    def get(self):
        return {"message": "GET request"}, 200

    def post(self):
        print("POST request", file=sys.stdout)
        print(request.get_json(), file=sys.stdout)
        return {"message": "POST request"}, 200

    def put(self):
        return {"message": "PUT request"}, 200

    def delete(self):
        return {"message": "DELETE request"}, 200

class OauthToken(Resource):
    def post(self):
        print("POST for token", file=sys.stdout)
    
        args = access_token_args.parse_args()
        print(args, file=sys.stdout)
        args.update({"client_secret": GOOGLE_OAUTH_CLIENT_SECRET, "grant_type": "authorization_code"})
        response = requests.post("https://oauth2.googleapis.com/token", data=args)  
        resp_json = response.json()
        print(resp_json, file=sys.stdout)
        return resp_json, response.status_code
    
    def get(self):
        return {"message": "GET for token"}, 200
    

chat_args = reqparse.RequestParser()
chat_args.add_argument("sender_id", type=str, help="Sender ID is required", required=True)
chat_args.add_argument("members", type=dict, help="Members are required", required=True)
chat_args.add_argument("isGroupChat", type=bool, help="Is Group Chat is required", required=True)


class ChatCreator(Resource):
    def get(self):
        print("GET request for chat", file=sys.stdout)
        return {"message": "GET request for chat"}, 200

    def post(self):
        header = request.headers
        auth_token = header.get("Authorization")
        if not auth_token:
            return {"message": "Authorization token is required"}, 401
        # check that the token is a valid bearer token
        token = auth_token.split(' ')[1]
        try:
            s_args = chat_args.parse_args()
            args = request.get_json()
            print(f"Creating chat with args: {args}", file=sys.stdout)
            if isinstance(args["members"], str):
                return {"error": "Members should be a dictionary"}, 400
            members_list = list(args["members"].values())
            chat_dict = {"members": args["members"], "isGroupChat": args["isGroupChat"]}
            chat_name = args.get("chat_name", f"Group chat started by {db.child('users').child(args['sender_id']).child('username').get(token=token).val()}")
            chatId = db.child("chats").push(chat_dict, token=token)['name']
           
            db.child("chatRefs").child(args["sender_id"]).child("groups").child(chatId).set(chat_name, token=token)  # just to test the token, afterwards use the server_user['idToken'] from the auth client
            if args["isGroupChat"]:
                if len(members_list) < 2:
                    return {"error": "For group chat, at least two members are required"}, 400
                for member_id in members_list:
                    member_chat_refs = db.child("chatRefs").child(member_id).child("groups").get(token=server_user['idToken']).val()
                    if not member_chat_refs:
                        member_chat_refs = []
                    member_chat_refs.append(chatId)
                    db.child("chatRefs").child(member_id).child("groups").set(member_chat_refs, token=server_user['idToken'])
            else:
                other_member_id = next((m for m in members_list if m != args["sender_id"]), None)
                sender_chat_refs = db.child("chatRefs").child(args["sender_id"]).child("single").get(token=server_user['idToken']).val()
                if not sender_chat_refs:
                    sender_chat_refs = {}
                sender_chat_refs[other_member_id] = chatId
                db.child("chatRefs").child(args["sender_id"]).child("single").set(sender_chat_refs, token=server_user['idToken'])
                other_member_chat_refs = db.child("chatRefs").child(other_member_id).child("single").get(token=server_user['idToken']).val()
                if not other_member_chat_refs:
                    other_member_chat_refs = {}
                other_member_chat_refs[args["sender_id"]] = chatId
                db.child("chatRefs").child(other_member_id).child("single").set(other_member_chat_refs, token=server_user['idToken'])
            for member_id in members_list:
                members_fcm_data = db.child("fcm_data").child(member_id).get(token=token).val()
                if not members_fcm_data:
                    continue  # Skip if no FCM tokens for the member
                for fcm_token in members_fcm_data["tokens"]:
                    messaging.subscribe_to_topic(fcm_token, chatId)
                if not members_fcm_data.get("tags"):
                    members_fcm_data["tags"] = []
                if chatId not in members_fcm_data["tags"]:
                    members_fcm_data["tags"].append(chatId)
                db.child("fcm_data").child(member_id).set(members_fcm_data, token=token)
            return {"message": "Chat created successfully", "chatID": chatId}, 200
        except Exception as e:
            print(f"Error creating chat: {e}", file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
            return {"error": "Error creating chat"}, 500


class NotificationRegistrationResource(Resource):
    def post(self):
        print("POST request for notification registration", file=sys.stdout)
        auth_header = request.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            return {"error": "Unauthorized"}, 401
        auth_token = auth_header.split(' ')[1]
        data = request.get_json()
        print(f"Data received: {data}", file=sys.stdout)
        user_id = data.get("user_id")
        fcm_token = data.get("token")
        if not user_id or not fcm_token:
            return {"error": "User ID and FCM token are required"}, 400
        try:
            # Check if the user exists
            user = db.child("users").child(user_id).get(token=auth_token).val()
            if not user:
                return {"error": "User not found"}, 404
            
            # Update the user's FCM token
            current_fcm_tokens = db.child("fcm_data").child(user_id).child("tokens").get(token=auth_token).val()
            if not current_fcm_tokens:
                current_fcm_tokens = []
            if fcm_token not in current_fcm_tokens:
                current_fcm_tokens.append(fcm_token)
            current_tags = db.child("fcm_data").child(user_id).child("tags").get(token=auth_token).val()
            if current_tags:
                for tag in current_tags:
                    messaging.subscribe_to_topic(fcm_token, tag)
            db.child("fcm_data").child(user_id).child("tokens").set(current_fcm_tokens, token=auth_token)
            return {"message": "FCM token registered successfully"}, 200
        except Exception as e:
            print(f"Error registering FCM token: {e}", file=sys.stderr)
            return {"error": "Error registering FCM token"}, 500

class NotificationUnregistrationResource(Resource):
    def post(self):
        print("POST request for notification unregistration", file=sys.stdout)
        auth_tuple = header_is_complete(request.headers)
        if not auth_tuple:
            return {"error": "Unauthorized"}, 401
        auth_token, user_id = auth_tuple
        data = request.get_json()
        print(f"Data received: {data}", file=sys.stdout)
        fcm_token = data.get("token")
        if not fcm_token:
            return {"error": "FCM token is required"}, 400
        try:
         
            # Remove the user's FCM token
            current_fcm_data = db.child("fcm_data").child(user_id).get(token=auth_token).val()
            if not current_fcm_data:
                return {"error": "FCM data not found for user"}, 404
            current_fcm_tokens = current_fcm_data.get("tokens", [])
            if current_fcm_tokens and fcm_token in current_fcm_tokens:
                # Unsubscribe from all topics
                for topic in current_fcm_data.get("topics", []):
                    messaging.unsubscribe_from_topic(fcm_token, topic)
                current_fcm_tokens.remove(fcm_token)
                db.child("fcm_data").child(user_id).child("tokens").set(current_fcm_tokens, token=auth_token)
                return {"message": "FCM token unregistered successfully"}, 200
            else:
                return {"error": "FCM token not found"}, 404
        except Exception as e:
            print(f"Error unregistering FCM token: {e}", file=sys.stderr)
            return {"error": "Error unregistering FCM token"}, 500

def generate_string(length):
    letters = string.ascii_letters + string.digits
    return ''.join(random.choice(letters) for i in range(length))

class NotificationPublisher(Resource):
    def post(self):
        print("POST request for notification publishing", file=sys.stdout)
        auth_header = request.headers.get('Authorization')
        user_id = request.headers.get('X-User-Id')
        if not auth_header or not auth_header.startswith('Bearer '):
            return {"error": "Unauthorized"}, 401
        auth_token = auth_header.split(' ')[1]
        db.child("sensitiveData").child(user_id).update({"token_test": generate_string(10)}, token=auth_token)
        data = request.get_json()
        print(f"Data received: {data}", file=sys.stdout)
        title = data.get("title")
        body = data.get("body")
        topic = data.get("topic")
        notif_data = data.get("data", {})
        if not title or not body or not topic:
            return {"error": "Title, body, and topic are required"}, 400
        try:
            response = send_to_topic(topic, title, body, data=notif_data)
            return {"message": "Notification sent successfully", "response": response}, 200
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            print(f"Error sending notification: {e}", file=sys.stderr)
            return {"error": "Error sending notification"}, 500

email_verification_codes = {}
class EmailVerifier(Resource):
    def get(self):
        if not header_is_complete(request.headers):
            return {"error": "Unauthorized"}, 401
        user_id = request.headers.get("X-User-Id")
        email = request.headers.get("X-Email")
        if not email:
            return {"error": "Email is required"}, 400
        # Here you would add your email verification logic
        verification_code = generate_number(6)
        email_verification_codes[user_id] = verification_code
        send_email(email, f"Email Verification", f"Your BrandAI verification code is: {verification_code}")
        return {"message": "A confirmation email has been sent"}, 200
    
    def post(self):
        if not header_is_complete(request.headers):
            return {"error": "Unauthorized"}, 401
        user_id = request.headers.get("X-User-Id")
        args = request.get_json()
        verification_code = args.get("code")
        if not verification_code:
            return {"error": "Verification code is required"}, 400
        if user_id not in email_verification_codes:
            return {"error": "No verification code found for this user"}, 400
        if isinstance(verification_code, str):
            if not verification_code.isdigit():
                return {"error": "Verification code must be a number"}, 400
            verification_code = int(verification_code)

        if email_verification_codes[user_id] != verification_code:
            return {"error": "Invalid verification code"}, 400
        # Here you would update the user's email status in your database
        del email_verification_codes[user_id]
        return {"message": "Email verified successfully"}, 200

class DeleteAccount(Resource):
    def post(self):
        try:
            auth_tuple = header_is_complete(request.headers)
            if not auth_tuple:
                return {"error": "Unauthorized"}, 401
            token, user_id = auth_tuple
            print(f"Deleting account for user {user_id}", file=sys.stdout)      
            user_events = db.child("events").order_by_child("Creator").equal_to(user_id).get(token=server_user['idToken']).val()
            if user_events:
                event_list = list(user_events.values()) 
                active_events = [event for event in event_list if event.get("Date") > int(time())]
                if active_events:
                    return {"error": "You have events associated with your account, delete these events and handle relevant refunding first"}, 400
                for event in user_events.keys():
                    
                    event_stories = db.child("stories").order_by_child("eventID").equal_to(event).get(token=server_user['idToken']).val()
                    if event_stories:
                        for story_id, story in event_stories.items():                           
                            db.child("stories").child(story_id).remove(token=server_user['idToken'])
                        
                    db.child("events").child(event).remove(token=server_user['idToken'])
            user_fcm_data = db.child("fcm_data").child(user_id).get(token=server_user['idToken']).val()
            if user_fcm_data:
                # for token in user_fcm_data.get("tokens", []):
                #     messaging.unsubscribe_from_topic(token, user_id)
                for tag in user_fcm_data.get("tags", []):
                    messaging.unsubscribe_from_topic(user_fcm_data.get("tokens", []), tag)
            db.child("fcm_data").child(user_id).remove(token=server_user['idToken'])
            stripe_account_id = db.child("sensitiveData").child(user_id).child("stripe_account_id").get(token=server_user['idToken']).val()
            if stripe_account_id:
                stripe_backend = db.child("server_data").child("stripe_backend_url").get(token=server_user['idToken']).val()
                if not stripe_backend:
                    return {"error": "Stripe backend URL not found"}, 500
                stripe_deletion_headers = {
                    "Authorization": f"Bearer {token}",
                    "X-User-Id": user_id,
                    "Content-Type": "application/json"
                }
                requests.post(f"{stripe_backend}onboarding/delete", headers=stripe_deletion_headers)
            user_ticket_passes = db.child("ticket_passes").order_by_child("owner").equal_to(user_id).get(token=server_user['idToken']).val()
            if user_ticket_passes:
                for ticket_pass_id in user_ticket_passes.keys():
                    db.child("ticket_passes").child(ticket_pass_id).remove(token=server_user['idToken'])
            delete_storage_directory(f"users/{user_id}")  
            db.child("users").child(user_id).remove(token=server_user['idToken']) # TODO: update associates of the user e.g. friends, chats, collaborators, etc.
            firebase_admin_auth.delete_user(user_id)  # Delete the user from Firebase Auth
            for section in ("sensitiveData", "chatRefs", "fcm_data"):
                try:
                    db.child(section).child(user_id).remove(token=server_user['idToken'])
                except Exception as e:
                    print(f"Error removing {section} for user {user_id}: {e}", file=sys.stderr)
            print(f"Account for user {user_id} deleted successfully", file=sys.stdout)
            return {"message": "Account deleted successfully"}, 200
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            print(f"Error deleting account: {e}", file=sys.stderr)
            return {"error": "Error deleting account"}, 500
        
class OauthRefresh(Resource):
    def post(self):
        print("POST for refresh token", file=sys.stdout)
    
        args = token_refresh_args.parse_args()
        print(args, file=sys.stdout)
        args.update({"client_secret": GOOGLE_OAUTH_CLIENT_SECRET, "grant_type": "refresh_token"})
        response = requests.post("https://oauth2.googleapis.com/token", data=args)  
        return response.json(), response.status_code
    
    def get(self):
        return {"message": "GET for refresh token"}, 200

def register_resources(app: Flask):
    """Attach flask-restful resources to the given Flask app.

    This keeps resource registration separate so an app factory can register
    them when building the application.
    """
    api = Api(app)
    api.add_resource(BaseEndpoint, "/")
    api.add_resource(OauthToken, "/oauth/token")
    api.add_resource(OauthRefresh, "/oauth/refresh")
    api.add_resource(ChatCreator, "/chats/create_chat")
    api.add_resource(NotificationRegistrationResource, "/notifications/register")
    api.add_resource(NotificationPublisher, "/notifications/publish")
    api.add_resource(EmailVerifier, "/verification/email")
    api.add_resource(DeleteAccount, "/account/delete")



if __name__ == "__main__":
    # For local debugging: build app via factory to ensure same wiring
    try:
        from app_factory import create_app
        app = create_app()
        app.run(host="0.0.0.0", debug=True, port=4242)
    except Exception:
        # Fallback: run a simple Flask app if factory import fails
        fallback_app = Flask(__name__)
        register_resources(fallback_app)
        fallback_app.run(host="0.0.0.0", debug=True, port=4242)