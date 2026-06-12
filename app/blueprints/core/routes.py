import random
import secrets
import string
import sys
import time
import traceback

import requests
import stripe
from firebase_admin import auth as firebase_admin_auth
from flask import Blueprint, jsonify, request

import db_client
from config import GOOGLE_OAUTH_CLIENT_SECRET
from app.decorators import require_auth
from utils import send_email


bp = Blueprint("core", __name__)
email_verification_codes = {}


def generate_number(length):
    return int("".join(random.choice(string.digits) for _ in range(length)))


def _parse_payload():
    payload = request.get_json(silent=True) or {}
    payload.update(request.form.to_dict() or {})
    payload.update(request.args.to_dict() or {})
    return payload


@bp.route("/", methods=["GET", "POST", "PUT", "DELETE"])
def root():
    if request.method == "GET":
        return {"message": "GET request"}, 200
    if request.method == "POST":
        return {"message": "POST request"}, 200
    if request.method == "PUT":
        return {"message": "PUT request"}, 200
    return {"message": "DELETE request"}, 200


@bp.route("/oauth/token", methods=["GET", "POST"])
def oauth_token():
    if request.method == "GET":
        return {"message": "GET request for token"}, 200
    payload = _parse_payload()
    payload.update({"client_secret": GOOGLE_OAUTH_CLIENT_SECRET, "grant_type": "authorization_code"})
    response = requests.post("https://oauth2.googleapis.com/token", data=payload)
    return response.json(), response.status_code


@bp.route("/oauth/refresh", methods=["GET", "POST"])
def oauth_refresh():
    if request.method == "GET":
        return {"message": "GET for refresh token"}, 200
    payload = _parse_payload()
    payload.update({"client_secret": GOOGLE_OAUTH_CLIENT_SECRET, "grant_type": "refresh_token"})
    response = requests.post("https://oauth2.googleapis.com/token", data=payload)
    return response.json(), response.status_code


@bp.route("/chats/create_chat", methods=["GET", "POST"])
def create_chat():
    if request.method == "GET":
        return {"message": "GET request for chat"}, 200

    header = request.headers
    auth_token = header.get("Authorization")
    if not auth_token:
        return {"message": "Authorization token is required"}, 401

    token = auth_token.split(" ")[1]
    try:
        args = request.get_json() or {}
        if not isinstance(args.get("members"), dict):
            return {"error": "Members should be a dictionary"}, 400
        if "sender_id" not in args or "isGroupChat" not in args:
            return {"error": "sender_id, members and isGroupChat are required"}, 400

        members_list = list(args["members"].values())
        chat_dict = {"members": args["members"], "isGroupChat": args["isGroupChat"]}
        chat_name = args.get("chat_name", f"Group chat started by {db_client.db.child('users').child(args['sender_id']).child('username').get(token=token).val()}")
        chat_id = db_client.db.child("chats").push(chat_dict, token=token)["name"]

        db_client.db.child("chatRefs").child(args["sender_id"]).child("groups").child(chat_id).set(chat_name, token=token)
        if args["isGroupChat"]:
            if len(members_list) < 2:
                return {"error": "For group chat, at least two members are required"}, 400
            for member_id in members_list:
                member_chat_refs = db_client.db.child("chatRefs").child(member_id).child("groups").get(token=db_client.server_user['idToken']).val()
                if not member_chat_refs:
                    member_chat_refs = []
                member_chat_refs.append(chat_id)
                db_client.db.child("chatRefs").child(member_id).child("groups").set(member_chat_refs, token=db_client.server_user['idToken'])
        else:
            other_member_id = next((m for m in members_list if m != args["sender_id"]), None)
            sender_chat_refs = db_client.db.child("chatRefs").child(args["sender_id"]).child("single").get(token=db_client.server_user['idToken']).val()
            if not sender_chat_refs:
                sender_chat_refs = {}
            sender_chat_refs[other_member_id] = chat_id
            db_client.db.child("chatRefs").child(args["sender_id"]).child("single").set(sender_chat_refs, token=db_client.server_user['idToken'])
            other_member_chat_refs = db_client.db.child("chatRefs").child(other_member_id).child("single").get(token=db_client.server_user['idToken']).val()
            if not other_member_chat_refs:
                other_member_chat_refs = {}
            other_member_chat_refs[args["sender_id"]] = chat_id
            db_client.db.child("chatRefs").child(other_member_id).child("single").set(other_member_chat_refs, token=db_client.server_user['idToken'])

        for member_id in members_list:
            members_fcm_data = db_client.db.child("fcm_data").child(member_id).get(token=token).val()
            if not members_fcm_data:
                continue
            for fcm_token in members_fcm_data["tokens"]:
                db_client.messaging.subscribe_to_topic(fcm_token, chat_id)
            if not members_fcm_data.get("tags"):
                members_fcm_data["tags"] = []
            if chat_id not in members_fcm_data["tags"]:
                members_fcm_data["tags"].append(chat_id)
            db_client.db.child("fcm_data").child(member_id).set(members_fcm_data, token=token)
        return {"message": "Chat created successfully", "chatID": chat_id}, 200
    except Exception as e:
        print(f"Error creating chat: {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        return {"error": "Error creating chat"}, 500


@bp.route("/verification/email", methods=["GET", "POST"])
@require_auth()
def email_verifier():
    user_id = request.headers.get("X-User-Id") or request.headers.get("X-User-ID")

    if request.method == "GET":
        email = request.headers.get("X-Email")
        if not email:
            return {"error": "Email is required"}, 400
        verification_code = generate_number(6)
        email_verification_codes[user_id] = verification_code
        send_email(email, "Email Verification", f"Your BrandAI verification code is: {verification_code}")
        return {"message": "A confirmation email has been sent"}, 200

    args = request.get_json() or {}
    verification_code = args.get("code")
    if verification_code is None:
        return {"error": "Verification code is required"}, 400
    if user_id not in email_verification_codes:
        return {"error": "No verification code found for this user"}, 400
    if isinstance(verification_code, str):
        if not verification_code.isdigit():
            return {"error": "Verification code must be a number"}, 400
        verification_code = int(verification_code)
    if email_verification_codes[user_id] != verification_code:
        return {"error": "Invalid verification code"}, 400
    del email_verification_codes[user_id]
    return {"message": "Email verified successfully"}, 200


@bp.route("/account/delete", methods=["POST"])
@require_auth()
def delete_account():
    token = request.headers.get("Authorization").split(" ")[1]
    user_id = request.headers.get("X-User-Id") or request.headers.get("X-User-ID")
    try:
        user_events = db_client.db.child("events").order_by_child("Creator").equal_to(user_id).get(token=db_client.server_user['idToken']).val()
        if user_events:
            event_list = list(user_events.values())
            active_events = [event for event in event_list if event.get("Date") > int(time.time())]
            if active_events:
                return {"error": "You have events associated with your account, delete these events and handle relevant refunding first"}, 400
            for event in user_events.keys():
                event_stories = db_client.db.child("stories").order_by_child("eventID").equal_to(event).get(token=db_client.server_user['idToken']).val()
                if event_stories:
                    for story_id in event_stories.keys():
                        db_client.db.child("stories").child(story_id).remove(token=db_client.server_user['idToken'])
                db_client.db.child("events").child(event).remove(token=db_client.server_user['idToken'])

        user_fcm_data = db_client.db.child("fcm_data").child(user_id).get(token=db_client.server_user['idToken']).val()
        if user_fcm_data:
            for tag in user_fcm_data.get("tags", []):
                db_client.messaging.unsubscribe_from_topic(user_fcm_data.get("tokens", []), tag)
        db_client.db.child("fcm_data").child(user_id).remove(token=db_client.server_user['idToken'])

        stripe_account_id = db_client.db.child("sensitiveData").child(user_id).child("stripe_account_id").get(token=db_client.server_user['idToken']).val()
        if stripe_account_id:
            stripe.Account.delete(stripe_account_id)
            db_client.db.child("sensitiveData").child(user_id).child("stripe_account_id").delete(token=token)

        user_ticket_passes = db_client.db.child("ticket_passes").order_by_child("owner").equal_to(user_id).get(token=db_client.server_user['idToken']).val()
        if user_ticket_passes:
            for ticket_pass_id in user_ticket_passes.keys():
                db_client.db.child("ticket_passes").child(ticket_pass_id).remove(token=db_client.server_user['idToken'])

        db_client.delete_storage_directory(f"users/{user_id}")
        db_client.db.child("users").child(user_id).remove(token=db_client.server_user['idToken'])
        firebase_admin_auth.delete_user(user_id)
        for section in ("sensitiveData", "chatRefs", "fcm_data"):
            try:
                db_client.db.child(section).child(user_id).remove(token=db_client.server_user['idToken'])
            except Exception as e:
                print(f"Error removing {section} for user {user_id}: {e}", file=sys.stderr)
        return {"message": "Account deleted successfully"}, 200
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        print(f"Error deleting account: {e}", file=sys.stderr)
        return {"error": "Error deleting account"}, 500