import os
import traceback

import stripe

from config import STRIPE_ACCOUNT_SESSION_ID, STRIPE_API_KEY


stripe.api_version = "2025-02-24.acacia"
if STRIPE_API_KEY:
    stripe.api_key = STRIPE_API_KEY


def issue_refund(payment_intent_id, reason : str = "requested_by_customer", connected_account_id: str = None):
    try:
        payment_intent = stripe.PaymentIntent.retrieve(payment_intent_id, stripe_account=connected_account_id)
        if payment_intent.status == "succeeded":
            refund = stripe.Refund.create(
                payment_intent=payment_intent_id,
                reason= reason,
                stripe_account=connected_account_id
            )
            print(f"Refund issued for payment intent {payment_intent_id}: {refund.id}")
            return refund
        else:
            print(f"Payment intent {payment_intent_id} is not in a state that allows refunds.")
            return True
    except Exception as e:
        traceback.print_exc()
        print(f"Error issuing refund for payment intent {payment_intent_id}: {e}")
        return False


# Example usage:
# print(issue_refund("pi_example", connected_account_id="acct_example"))

# account_link = stripe.AccountLink.create(
#   account="acct_example",
#   refresh_url="https://example.com/reauth",
#   return_url="https://example.com/return",
#   type="account_onboarding",
# )
# print(f"Account link URL: {account_link.url}")
def create_account_session():
    if not STRIPE_ACCOUNT_SESSION_ID:
        raise ValueError("STRIPE_ACCOUNT_SESSION_ID is required")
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
    return account_session
# print(f"Account session created: {account_session.client_secret}")  # This will print the ID
# print(stripe.Account.delete("acct_example"))
# print(create_account_session().client_secret)  # This will print the client secret for the account session