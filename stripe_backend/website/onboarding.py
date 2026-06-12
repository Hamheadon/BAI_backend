
import sys
from flask import Blueprint, render_template, request, jsonify
from .db_client import *
from .general_utils import header_is_complete
from .stripe_utils import *
from config import STRIPE_ACCOUNT_SESSION_ID
onboarding_views = Blueprint("onboarding_views", __name__, template_folder="templates", static_folder="static")

@onboarding_views.route("/create", methods=["GET", "POST"])
def onboarding():
    if request.method == "POST":
        if not header_is_complete(request.headers):
            return {"error": "Unauthorized"}, 401
        user_id = request.headers.get("X-User-Id")
        auth_token = request.headers.get("Authorization")
        auth_token = auth_token.split(" ")[1] 
        existing_stripe_acc_id = db.child("sensitiveData").child(user_id).child("stripe_account_id").get(token=auth_token).val()
        if existing_stripe_acc_id:
            return {"message": "Stripe account already exists", "account_id": existing_stripe_acc_id}, 200
        args = request.get_json()
        print("Stripe Onboarding args:", args, file=sys.stdout)
        try:
            args.update({
                "controller": {
                    "fees": {
                        "payer": "account"
                    },
                    "losses": {
                        "payments": "stripe"
                    }
                }
            })
            account = stripe.Account.create(**args)
            db.child("sensitiveData").child(user_id).child("stripe_account_id").set(account.id, token=auth_token)
            return {"message": "Stripe onboarding initiated", "account_id": account.id}, 200
        except Exception as e:
            print(f"Error during Stripe onboarding: {e}", file=sys.stderr)
            return {"error": "Failed to create Stripe account"}, 500
    else:
        if not header_is_complete(request.headers):
            return {"error": "Unauthorized"}, 401
        user_id = request.headers.get("X-User-Id")
        auth_token = request.headers.get("Authorization")
        return_url = request.headers.get("X-Return-URL")
        refresh_url = request.headers.get("X-Refresh-URL")
        if not return_url or not refresh_url:
            return {"error": "Return URL and Refresh URL are required"}, 400
        auth_token = auth_token.split(" ")[1]
        account_id = db.child("sensitiveData").child(user_id).child("stripe_account_id").get(token=auth_token).val()
        if not account_id:
            return {"error": "Stripe account not found"}, 404
        account_link = stripe.AccountLink.create(
          account=account_id,
          return_url=return_url,
          refresh_url=refresh_url,
          type="account_onboarding",
        )
        return {"url": account_link.url}, 200

@onboarding_views.route("/account_session", methods=["GET", "POST"])
def dashboard():
    if request.method == "POST":
        auth_tuple = header_is_complete(request.headers)
        if not auth_tuple:
            return jsonify({"error": "Unauthorized"}), 401
        auth_token, user_id = auth_tuple
        existing_id = db.child("sensitiveData").child(user_id).child("stripe_account_id").get(token=auth_token).val()
        if not existing_id:
            return jsonify({"error": "User not found"}), 404
        if not STRIPE_ACCOUNT_SESSION_ID:
            return jsonify({"error": "STRIPE_ACCOUNT_SESSION_ID is required"}), 500
        account_session = stripe.AccountSession.create(
                account=STRIPE_ACCOUNT_SESSION_ID,
                components={
                    "payments": {
                    "enabled": True,
                    "features": {
                        "refund_management": True,
                        "dispute_management": True,
                        "capture_payments": True
                    }
                    },
                    "notification_banner": {
                        "enabled": True
                    },
                    "payment_details": {
                        "enabled": True
                    },
                    "payment_disputes": {
                        "enabled": True
                    },
                    "payouts": {
                        "enabled": True
                    },
                    
                    
                }
                )
        return {"client_secret": account_session.client_secret}, 200    
    else:
        auth_token = request.args.get("auth_token")
        user_id = request.args.get("user_id")
        if not auth_token or not user_id:
            return {"error": "Missing auth_token or user_id"}, 400
        try:
            db.child("sensitiveData").child(user_id).child("stripe_account_id").get(token=auth_token).val() # Testing the token validity
            return render_template("onboarding.html", 
                                   auth_token=auth_token, 
                                   user_id=user_id)
        except Exception as e:
            print(f"Error validating token: {e}", file=sys.stderr)
            return {"error": "Invalid token"}, 401
        
@onboarding_views.route("/delete", methods=["POST"])
def delete_account():
    auth_tuple = header_is_complete(request.headers)
    if not auth_tuple:
        return jsonify({"error": "Unauthorized"}), 401
    auth_token, user_id = auth_tuple
    existing_id = db.child("sensitiveData").child(user_id).child("stripe_account_id").get(token=auth_token).val()
    if not existing_id:
        return jsonify({"error": "User not found"}), 404
    try:
        stripe.Account.delete(existing_id)
        db.child("sensitiveData").child(user_id).child("stripe_account_id").delete(token=auth_token) 
        return jsonify({"message": "Stripe account deleted successfully"}), 200
    except Exception as e:
        print(f"Error deleting Stripe account: {e}", file=sys.stderr)
        return jsonify({"error": "Failed to delete Stripe account"}), 500