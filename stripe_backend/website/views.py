import json
import string
from threading import Thread, Lock
import traceback
import flask
from flask import Blueprint, render_template, request, redirect, url_for
from flask.json import jsonify
from .stripe_utils import *
from .general_utils import header_is_complete, send_email
import pyrebase
from functools import partial
import stripe
import time
import secrets
import datetime
from .db_client import *
from firebase_admin._user_mgt import UserRecord



views = Blueprint("views", __name__, template_folder="templates", static_folder="static")

lobby_user_secrets = {} #client_account_id: secret
successful_intents = [] #payment_intent_id
checkout_sessions_data = {} # {client_account_id: {checkout_session: session}}
tickets_request_serving_queue = {}
tickets_request_waiting_queue = {}
# db_serving_queue = db.child("tickets_request_serving_queue").get(token=server_user["idToken"]).val()
# db_waiting_queue = db.child("tickets_request_waiting_queue").get(token=server_user["idToken"]).val()
# for queue_type in [db_serving_queue, db_waiting_queue]:
#     if not queue_type:
#         continue
#     for event_key, queue in queue_type.items():
#         stripped_queue = list(filter(lambda x: x, queue))
#         queue_type[event_key] = stripped_queue

# if db_serving_queue:
#     tickets_request_serving_queue = db_serving_queue
# if db_waiting_queue:
#     tickets_request_waiting_queue = db_waiting_queue
event_locks = {}
queue_locks = {}
print("Views imported")

global_lock = Lock()

counter_is_running = False
counter = 0

class Timer:
    counter = 0
    def init(self):
        self.counter = 0


timer_a = Timer()

LONG_SLEEP_INTERVAL = 30
long_sleep_counter = LONG_SLEEP_INTERVAL

# checkout_session = stripe.checkout.Session.create(
#     line_items=[
#         {
#         "price_data": {
#             "currency": "usd",
#             "product_data": {"name": "T-shirt"},
#             "unit_amount": 1000,
#         },
#         "quantity": 1,
#         },
#     ],
#     payment_intent_data={"application_fee_amount": 123},
#     mode="payment",
#     success_url= request.url_root + url_for("views.show_message", title="Success", heading="Payment Successful", description="Your payment was successful") + "?session_id={CHECKOUT_SESSION_ID}",
#     stripe_account='acct_1Q04MaFNQzd5eAN7',
#     )

@views.route("/")
def home():
    
    return render_template("home.html", counter=timer_a)


@views.route("/lobby_data", methods=["POST"])
def getLobbyData():
    data = request.get_json()
    if "id" not in data or "event_id" not in data or "secret" not in data:
        return jsonify({"error": "Invalid lobby status request data"})
    new_queue_position = tickets_request_waiting_queue[data["event_id"]].index(list(filter(lambda tickets_request: tickets_request["requester"] == data["id"], 
                                                                                           tickets_request_waiting_queue[data["event_id"]]))[0])
    return jsonify({"queue_position": new_queue_position})

@views.route("/checkout_redirect")
def checkout_redirect():
    session_id = request.args.get("session_id")
    return redirect(url_for("views.checkout", id=request.args.get("id")))

@views.route('/session-status', methods=['GET'])
def session_status():
  session = stripe.checkout.Session.retrieve(request.args.get('session_id'))
  return jsonify(status=session.status, customer_email=session.customer_details.email)

def generate_secure_password(length):
    # Define the character set
    characters = string.ascii_letters + string.digits + string.punctuation
    password = ''.join(secrets.choice(characters) for i in range(length))
    return password

def queue_helper(*args):
    global long_sleep_counter
    while True:
        if not tickets_request_waiting_queue:
            long_sleep_counter -= 1
            if long_sleep_counter == 0:
                long_sleep_counter = LONG_SLEEP_INTERVAL
                time.sleep(3600)
                continue
            else:
                time.sleep(180)
                continue
        else:
            time.sleep(60)
            long_sleep_counter = LONG_SLEEP_INTERVAL
        
        for event_id, event_queue in tickets_request_serving_queue.items():
            #Continue coding from here
            with event_locks[event_id]:
                for request_meta in event_queue:
                    if get_current_timestamp() - request_meta["time"] > 180:
                        stripe.checkout.Session.expire(checkout_sessions_data[request_meta["requester"]]["checkout_session"]["data"]["object"]["id"])
                        tickets_request_serving_queue[event_id].remove(request_meta)

        if len(tickets_request_serving_queue[event_id]) == 0:
            if len(tickets_request_waiting_queue[event_id]) > 0:
                if len(tickets_request_serving_queue[event_id]) < 200:
                    tickets_request_serving_queue[event_id] = tickets_request_waiting_queue[event_id].copy()
                    tickets_request_waiting_queue[event_id] = []
                else:
                    tickets_request_serving_queue[event_id] = tickets_request_waiting_queue[event_id][:200]
                    del tickets_request_waiting_queue[event_id][:200] # potential inefficiency & bug here
        db.child("server_data").child("tickets_request_serving_queue").set(tickets_request_serving_queue)
        db.child("server_data").child("tickets_request_waiting_queue").set(tickets_request_waiting_queue)

        




def showCheckout(requested_ticket_amounts, id, event=None, event_id=None):  
    
    if id in checkout_sessions_data:
        return redirect(checkout_sessions_data[id]["checkout_session"]["url"])

    line_items = []
    if not event:
        event = db.child("events").child(event_id).get(token=server_user["idToken"]).val()
    if not event:
        return render_template("message.html", title="Error", heading="Error", description="Event not found")
    
    connected_account_id = db.child("sensitiveData").child(event["Creator"]).child("stripe_account_id").get(token=server_user["idToken"]).val()
    for category, quantity in requested_ticket_amounts.items():
        line_items.append({
            "price_data": {
                "currency": "gbp",
                "product_data": {
                    "name": category,
                },
                "unit_amount": int(event["ticketCatPrices"][category]*100),
            },
            "quantity": quantity,
        })
    checkout_session = stripe.checkout.Session.create(
        line_items=line_items,
        #  payment_intent_data={"application_fee_amount": 123},
        mode="payment",
        expires_at=get_current_timestamp() + 1801,
        metadata={"client_account_id": id, "event_id": event_id},
        payment_intent_data={"metadata": {"client_account_id": id, "event_id": event_id, "connected_account_id": connected_account_id}},
        success_url= request.url_root + url_for("views.show_message", title="Success", heading="Payment Successful", 
                                                description="Your payment was successful. Refresh your events page, and select 'Events attending'" + 
                                                " to find the new events you have passes for. You can close this page.", session_id="{CHECKOUT_SESSION_ID}"),
        stripe_account=connected_account_id)
    checkout_sessions_data[id] = {"checkout_session": checkout_session}
        


    return redirect(checkout_session.url)




@views.route("/checkout/<id>")
def checkout(id=None):
    if not id:
        return render_template("message.html", title="Error", heading="Error", description="No user ID provided")
    request_dict = db.child("ticket_requests").child(id).get(token=server_user["idToken"]).val()
    if not request_dict:
        return render_template("message.html", title="Error", heading="Error", description="No tickets requested from this user")
    print("New checkout request")
    event_id = request_dict["event_id"]
    requested_ticket_amounts: dict = request_dict["tickets_data"]

    if event_id not in event_locks: 
        with global_lock:       
            event_locks[event_id] = Lock()  
            queue_locks[event_id] = Lock() 
            tickets_request_serving_queue[event_id] = []
            tickets_request_waiting_queue[event_id] = []
    if id in tickets_request_waiting_queue[event_id]:
        return redirect(url_for("views.waiting_room", id=id, secret=lobby_user_secrets[id], event_id=event_id))
    with event_locks[event_id]:
        event = db.child("events").child(event_id).get(token=server_user['idToken']).val()
        service_dict = list(filter(lambda tickets_request: tickets_request["requester"] == id, tickets_request_serving_queue[event_id]))
        if service_dict:
            new_request_is_similar = True
            for category, quantity in requested_ticket_amounts.items():
                if category in service_dict[0]["request_data"]:
                    if service_dict[0]["request_data"][category] == quantity:
                        continue
                    else:
                        new_request_is_similar = False
                        break
            if new_request_is_similar:
                return showCheckout(requested_ticket_amounts, id, event_id=event_id)
            stripe.checkout.Session.expire(checkout_sessions_data[id]["checkout_session"]["id"], stripe_account=db.child("sensitiveData").child(event["Creator"]).child("stripe_account_id").get(token=server_user["idToken"]).val())
            del checkout_sessions_data[id]
            tickets_request_serving_queue[event_id].remove(service_dict[0])
        
       
        if len(tickets_request_serving_queue[event_id]) >= 200:
            lobby_notes = ["Joining the waiting room does not guarantee that you will be able to buy tickets for this event once you reach the front of the queue.",
                                "You will be removed from the waiting room within 3 minutes of not buying tickets once you reach the front of the queue.",
                            "You cannot have more than one ticket request in the queue at a time."]
            return render_template("message.html", title="Error", heading="So about your tickets selection...", 
                                    description="The service is busy, and as a result, you can only join the waiting room for now. Please note the following. ", 
                                    action_label="Join Waiting Room", action_url=url_for("views.waiting_room", id=id, event_id=event_id, 
                                                                                            request_data=requested_ticket_amounts), has_action=True,
                                        listed_content=lobby_notes)
            
            
        can_buy, error = can_buy_tickets_combination(requested_ticket_amounts, event_id=event_id, event=event)
        if not can_buy:
                return render_template("message.html", title="Error", heading="So about your tickets selection...", description=error)
        tickets_request_serving_queue[event_id].append({"requester": id, "request_data": requested_ticket_amounts, "time": get_current_timestamp()})
        print("Tickets request serving queue: ", tickets_request_serving_queue)
        db.child("tickets_request_serving_queue").child(event_id).set(tickets_request_serving_queue[event_id], token=server_user["idToken"])
        return showCheckout(requested_ticket_amounts, id, event=event, event_id=event_id)


 


@views.route("/waiting_room/")
def waiting_room():
    id = request.args.get("id")
    event_id = request.args.get("event_id")
    secret = lobby_user_secrets[id]
    if not id:
        return render_template("message.html", title="Error", heading="Error", description="No user ID provided")
    if not event_id:
        return render_template("message.html", title="Error", heading="Error", description="No event ID provided")
    
    waiting_request = list(filter(lambda tickets_request: tickets_request["requester"] == id, tickets_request_waiting_queue[event_id]))
    if not waiting_request:
        tickets_request_waiting_queue[event_id].append({"requester": id, "request_data": request.args.get("request_data"), "time": get_current_timestamp()})
        db.child("server_data").child("tickets_request_waiting_queue").set(tickets_request_waiting_queue)
    username = db.child("users").child(id).child("username").get(token=server_user["idToken"]).val()
    event_name = db.child("events").child(event_id).child("Name").get(token=server_user["idToken"]).val() 
    data = {"buyer": username, "queue_length": len(tickets_request_waiting_queue[event_id]), "event": event_name, "event_id": event_id, "secret": secret,
             "queue_position": tickets_request_waiting_queue[event_id].index(waiting_request),
            "id": id}
    return render_template("queue_lobby.html", **data)  
    
@views.route("/test-session", methods=["POST"])
def test_session():
    data = request.get_json()
    event = stripe.Event.construct_from(data, stripe.api_key)
    print(event.type)
    print(data)
    print(data["session_id"])
    return "", 200




@views.route("/session_completed", methods=["POST"])
def session_completed():
    try:
        print("CHange in session status")
        json_payload = json.loads(request.data)
        event = stripe.Event.construct_from(json_payload, stripe.api_key)
        if event.type == "payment_intent.succeeded":
            print("Event type: payment_intent.succeeded")
            # successful_intents.append(json_payload["data"]["object"]["id"])
            event_id =  json_payload["data"]["object"]["metadata"]["event_id"]
            buyer_id = json_payload["data"]["object"]["metadata"]["client_account_id"]
            connected_account_id = json_payload["data"]["object"]["metadata"]["connected_account_id"]
            users_intents: list = db.child("payment_intents").child(event_id).child(buyer_id).get(token=server_user["idToken"]).val()
            if not users_intents:
                users_intents = []
            users_intents.append(json_payload["data"]["object"]["id"])
            db.child("payment_intents").child(event_id).child(buyer_id).set(users_intents, token=server_user["idToken"])
            print("Payment intent succeeded")
            print(json_payload)

            try:
                # print(json_payload)
                event_locks[event_id].acquire()
                literal_event = db.child("events").child(event_id).get(token=server_user["idToken"]).val()
                if not literal_event:
                    issue_refund(json_payload["data"]["object"]["payment_intent"], reason="event_not_found", connected_account_id=connected_account_id)
                    event_locks[event_id].release()
                    return "Event not found", 404
                ticket_amounts = list(filter(lambda tickets_request: tickets_request["requester"] == buyer_id, tickets_request_serving_queue[event_id]))[0]["request_data"]
                users_passes = db.child("ticket_passes").order_by_child("owner").equal_to(buyer_id).get(token=server_user["idToken"]).val()
                specific_ticket_pass = None
                pass_id = None
                if users_passes:
                    users_passes = list(users_passes.items())
                    specific_ticket_pass = list(filter(lambda ticket_pass: ticket_pass[1]["eventId"] == event_id, users_passes))
                    if specific_ticket_pass:
                        pass_id, specific_ticket_pass = specific_ticket_pass[0]
                    else:
                        # specific_ticket_pass = {"eventId": event_id, "owner": buyer_id, "ticketAmounts": {}}
                        pass_id = db.child("ticket_passes").push(specific_ticket_pass, token=server_user["idToken"])["name"]
                        # db.child("ticket_passes").child(pass_id).update({"ID": pass_id}, token=server_user["idToken"])
                        specific_ticket_pass = {"eventId": event_id, "owner": buyer_id, "ticketAmounts": {}, "ID": pass_id}
                else:
                    specific_ticket_pass = {"eventId": event_id, "owner": buyer_id, "ticketAmounts": {}}
                    pass_id = db.child("ticket_passes").push(specific_ticket_pass, token=server_user["idToken"])["name"]
                    # db.child("ticket_passes").child(pass_id).update({"ID": pass_id}, token=server_user["idToken"])
                    specific_ticket_pass["ID"] = pass_id

                sold_amounts = db.child("event_sensitive_data").child(event_id).child("ticketsSold").get(token=server_user["idToken"]).val()
                if not sold_amounts:
                    sold_amounts = {}
                print("Event ID from intent: ", event_id)
                for category, quantity in ticket_amounts.items():
                    print(f"Category: {category}, Quantity: {quantity}")
                    initial_ticket_amount = db.child("events").child(event_id).child("ticketCatAmounts").child(category).get(token=server_user["idToken"]).val()
                    print(f"Initial ticket amount: {initial_ticket_amount}")
                    #db.child("events").child(event_id).child("ticketCatAmounts").child(category).set(initial_ticket_amount - quantity, token=server_user["idToken"])    
                    literal_event["ticketCatAmounts"][category] -= quantity
                    #sold_amounts = literal_event.get("ticketsSold", {})
                    if category not in sold_amounts:
                        sold_amounts[category] = quantity
                    else:
                        sold_amounts[category] += quantity
                    if category not in specific_ticket_pass["ticketAmounts"]:
                        specific_ticket_pass["ticketAmounts"][category] = quantity
                    else:
                        specific_ticket_pass["ticketAmounts"][category] += quantity
                db.child("events").child(event_id).set(literal_event, token=server_user["idToken"])
                db.child("event_sensitive_data").child(event_id).child("ticketsSold").set(sold_amounts, token=server_user["idToken"])
                db.child("ticket_passes").child(pass_id).set(specific_ticket_pass, token=server_user["idToken"])
                db.child("ticket_requests").child(buyer_id).remove(token=server_user["idToken"])
                tickets_request_serving_queue[event_id].remove(list(filter(lambda tickets_request: tickets_request["requester"] == buyer_id, tickets_request_serving_queue[event_id]))[0])
                if checkout_sessions_data.get(buyer_id):
                    del checkout_sessions_data[buyer_id]
                print("Checkout session completed")
                event_locks[event_id].release()
            except Exception as e:
                print(f"Error processing charge.succeeded event: {e}")
                event_locks[event_id].release()
                traceback.print_exc()
                issue_refund(json_payload["data"]["object"]["payment_intent"], reason="Processing error", connected_account_id=connected_account_id)
                return "Error processing charge", 500
        elif event.type == "charge.succeeded":
            firebase_auth_user: UserRecord = firebase_auth.get_user(json_payload["data"]["object"]["metadata"]["client_account_id"])
            event_name = db.child("events").child(json_payload["data"]["object"]["metadata"]["event_id"]).child("Name").get(token=server_user["idToken"]).val()
            send_email(firebase_auth_user.email, "Ticket Pass Payment Successful!", f"Your payment for the event {event_name} was successful. Here is a link to your receipt: {json_payload['data']['object']['receipt_url']} \n\nThank you for your purchase, and have lots of fun!")

        # print(f"Event class: {event.__class__.__name__}")
        return f"Successful {event.type}", 200
    except Exception as e:
        traceback.print_exc()
        return "Error in da session: " + str(e), 500

def get_sold_out_ticket_cats(event_id=None, event: dict=None):
    if not event:
        event = db.child("events").child(event_id).get(token=server_user["idToken"]).val()

    if event["Id"] not in tickets_request_serving_queue:
        return []
    sold_out_cats = []
    queue_aggregate = {}
    for request in tickets_request_serving_queue[event["Id"]]:
        for category, quantity in request.items():
            if category not in queue_aggregate:
                queue_aggregate[category] = quantity
            else:
                queue_aggregate[category] += quantity
            if queue_aggregate[category] >= event["ticketCatAmounts"][category]:
                sold_out_cats.append(category)
    return sold_out_cats

def remaining_tickets_after_queue(event_id=None, event=None) -> dict:
    if not event:
        event = db.child("events").child(event_id).get(token=server_user["idToken"]).val()
    remaining_ticket_cats = event["ticketCatAmounts"]
    if event["Id"] not in tickets_request_serving_queue:
        return remaining_ticket_cats
    for request in tickets_request_serving_queue[event["Id"]]:
        for category, quantity in request.items():
            remaining_ticket_cats[category] -= quantity
    return remaining_ticket_cats


def can_buy_tickets_combination(ticket_data, event_id=None, event=None) -> tuple:
    if not event:
        event = db.child("events").child(event_id).get(token=server_user["idToken"]).val()
    available_tickets = remaining_tickets_after_queue(event=event)
    for category, quantity in ticket_data.items():
        if category not in available_tickets:
            return False, f"{category} is not a valid ticket category for this event"
        if quantity > available_tickets[category]:
            return False, f"There aren't enough {category} tickets left based on the current queue and your request"
    return True, ""



@views.route("/message")
def show_message():
    message = db.child("messages").child(id).get(token=server_user["idToken"]).val()
    return render_template("message.html", title=request.args.get("title"), heading=request.args.get("heading"), description=request.args.get("description"))

@views.route("/delete_event", methods=["POST"])
@views.route("/delete_event/<event_id>", methods=["POST"])
def delete_event(event_id=None):
    auth_tuple = header_is_complete(request.headers)    
    if not auth_tuple:
        return jsonify({"error": "Unauthorized"}), 401
    token, user_id = auth_tuple
    events = []
    if event_id:
        event = db.child("events").child(event_id).get(token=token).val()
        if not event:
            return jsonify({"error": "Event not found"}), 404
        if event["Creator"] != user_id:
            return jsonify({"error": "Unauthorized"}), 401
        events.append(event)
        print(f"Deletion for single event: {event_id}")
    else:
        events = db.child("events").order_by_child("Creator").equal_to(user_id).get(token=token).val()
        if not events:
            return jsonify({"error": "No events found"}), 404
        events = list(events.values())
    try:
        for event in events:
            event_id = event["Id"]
            if event_id in event_locks:
                event_locks[event_id].acquire()
                if event["Date"] > get_current_timestamp():
                    # Refund all customers first
                    connected_account_id = db.child("sensitiveData").child(event["Creator"]).child("stripe_account_id").get(token=server_user["idToken"]).val()
                    payment_intents = db.child("payment_intents").child(event_id).get(token=server_user["idToken"]).val()
                    if payment_intents:
                        for user_id, user_intents in payment_intents.items():
                            for intent_id in user_intents:
                                issue_refund(intent_id, reason="This event has been deleted", connected_account_id=connected_account_id)
                    db.child("payment_intents").child(event_id).remove(token=server_user["idToken"])
                # Delete all ticket passes  
                ticket_passes = db.child("ticket_passes").order_by_child("eventId").equal_to(event_id).get(token=server_user["idToken"]).val()
                if ticket_passes:
                    for pass_id, ticket_pass in ticket_passes.items():
                        try:
                            db.child("sensitiveData").child(ticket_pass["owner"]).child("ticket_hashes").child(pass_id).remove(token=server_user["idToken"])
                        except Exception as e:
                            print(f"Error removing ticket hashes for pass {pass_id}: {e}")
                        db.child("ticket_passes").child(pass_id).remove(token=server_user["idToken"])
            db.child("events").child(event_id).remove(token=server_user["idToken"])
            db.child("event_sensitive_data").child(event_id).remove(token=server_user["idToken"])
            return jsonify({"message": f"Event {event['Name']} deleted successfully"}), 200
    except Exception as e:
        traceback.print_exc()
        print(f"Error deleting event {event_id}: {e}")
        return jsonify({"error": "Error deleting event"}), 500



@views.route("/new_tickets", methods=["POST"])
def new_tickets():
    auth_header = request.headers.get('Authorization')
    user_id = request.headers.get('X-User-ID')
    pass_id = request.headers.get('X-Pass-ID')
    if not auth_header or not auth_header.startswith('Bearer ') or not user_id or not pass_id:
        return jsonify({"error": "Unauthorized"}), 401
    token = auth_header.split(' ')[1]
    print(f"New tickets Token: {token}")
    print(f"User ID Header: {user_id}")
    try:
        db.child("sensitiveData").child(user_id).update({"test": "testing token validity"}, token=token)
        print("Token is valid")
        tickets_data = request.get_json()
        tickets_pass = db.child("ticket_passes").child(pass_id).get(token=token).val()
        if not tickets_pass:
            return jsonify({"error": "Ticket pass not found"}), 404
        if tickets_pass["owner"] != user_id:
            return jsonify({"error": "Unauthorized"}), 401
        pass_is_valid = True

        # ticket_data has keys: Name, ID, CategoryName, IssueTimestamp, HasBeenCheckedIn, IsCurrentlyCheckedIn. Tickets are housed in the owning ticket pass
        for ticket_id, ticket_data in tickets_data.items():
            if ticket_data["CategoryName"] not in tickets_pass["ticketAmounts"]:
                return jsonify({"error": f"Ticket category {ticket_data['CategoryName']} not found in pass"}), 404
            if tickets_pass["ticketAmounts"][ticket_data["CategoryName"]] <= 0:
                return jsonify({"error": f"No tickets left for category {ticket_data['CategoryName']}"}), 400
            # Decrease the ticket amount in the pass
            tickets_pass["ticketAmounts"][ticket_data["CategoryName"]] -= 1
            ticket_data["HasBeenCheckedIn"] = False
            ticket_data["IsCurrentlyCheckedIn"] = False
        if not "tickets" in tickets_pass:
            tickets_pass["tickets"] = {}
        tickets_pass["tickets"].update(tickets_data)  # Assuming tickets_pass["tickets"] is a dict to hold ticket data
        # Update the ticket pass in the database
        print(f"Updating ticket pass {pass_id} with new tickets")
        db.child("ticket_passes").child(pass_id).set(tickets_pass, token=server_user['idToken'])
        return jsonify({"message": "Tickets added successfully"}), 200



    except Exception as e:
        traceback.print_exc()
        print(f"Error: {e}")
        return jsonify({"error": "Unauthorized"}), 401


@views.route("/check_in_ticket", methods=["POST"])
def transition_ticket():
    auth_header = request.headers.get('Authorization')
    user_id = request.headers.get('X-User-ID')
    if not auth_header or not auth_header.startswith('Bearer ') or not user_id:
        return jsonify({"error": "Unauthorized"}), 401
    token = auth_header.split(' ')[1]
    print(f"Check-in Token: {token}")
    print(f"User ID Header: {user_id}")
    try:
        db.child("sensitiveData").child(user_id).update({"test": "testing token validity"}, token=token)
        ticket_data = request.get_json() # Assuming ticket_data is a dict with keys: event_id, ticket_hash, is_checking_in
        if not ticket_data or "event_id" not in ticket_data or "ticket_hash" not in ticket_data:
            return jsonify({"error": "Invalid request data"}), 400
        event_id = ticket_data["event_id"]
        ticket_hash = ticket_data["ticket_hash"]
       
        ticket_owner = ticket_hash.split("_")[1]  # Assuming the ticket hash is appended with the user ID
        print(f"Tickets data: {ticket_data}")
        tickets_passes = db.child("ticket_passes").order_by_child("owner").equal_to(ticket_owner).get(token=server_user["idToken"]).val()
        if not tickets_passes:
            return jsonify({"error": "No ticket passes found for this user"}), 404
        tickets_passes = list(tickets_passes.values())
        target_pass = list(filter(lambda ticket_pass: ticket_pass["eventId"] == event_id, tickets_passes))
        if not target_pass:
            return jsonify({"error": "No ticket pass found for this event"}), 404
        target_pass = target_pass[0]
        ticket_id = db.child("sensitiveData").child(ticket_owner).child("ticket_hashes").child(target_pass["ID"]).order_by_value(). \
        start_at(ticket_data["ticket_hash"]).end_at(ticket_data["ticket_hash"]).get(token=server_user['idToken']).val()
        if not ticket_id:
            return jsonify({"error": "Ticket not found"}), 404
        ticket_id = list(ticket_id.keys())[0]
        ticket = target_pass["tickets"][ticket_id]
        cloud_ticket_hash = db.child("sensitiveData").child(ticket_owner).child("ticket_hashes").child(target_pass["ID"]).child(ticket_id).get(token=token).val()
        if not cloud_ticket_hash or cloud_ticket_hash != ticket_hash:
            return jsonify({"error": "Ticket hash does not match"}), 400
        checked_in_list = db.child("event_sensitive_data").child(event_id).child("checked_in_tickets").get(token=server_user['idToken']).val()
        if not checked_in_list:
            checked_in_list = []
        
        if ticket_data["is_checking_in"]:
            if ticket_id in checked_in_list:
                return jsonify({"error": "Ticket has already been checked in"}), 400
            checked_in_list.append(ticket_id)
            if ticket["IsCurrentlyCheckedIn"]:
                return jsonify({"error": "Ticket has already been checked in"}), 400
            ticket["HasBeenCheckedIn"] = True
            ticket["IsCurrentlyCheckedIn"] = True
            db.child("ticket_passes").child(target_pass["ID"]).child("tickets").child(ticket_id).set(ticket, token=server_user['idToken'])
            db.child("event_sensitive_data").child(event_id).child("checked_in_tickets").set(checked_in_list, token=server_user['idToken'])
            # TODO: Add logic to send a notification to the user that one of their tickets have been checked in
            return jsonify({"message": f"{ticket['CategoryName']} ticket checked in successfully"}), 200
        else:
            if ticket_id not in checked_in_list:
                return jsonify({"error": "Ticket has not been checked in yet"}), 400
            checked_in_list.remove(ticket_id)
            if not ticket["HasBeenCheckedIn"] or not ticket["IsCurrentlyCheckedIn"]:
                return jsonify({"error": "Ticket has not been checked in yet"}), 400
            ticket["IsCurrentlyCheckedIn"] = False
            
            db.child("ticket_passes").child(target_pass["ID"]).child("tickets").child(ticket_id).set(ticket, token=server_user['idToken'])
            db.child("event_sensitive_data").child(event_id).child("checked_in_tickets").set(checked_in_list, token=server_user['idToken'])
            return jsonify({"message": f"{ticket['CategoryName']} ticket checked out successfully"}), 200
        

    except Exception as e:
        traceback.print_exc()
        print(f"Error: {e}")
        return jsonify({"error": "Unauthorized"}), 401


@views.route("shift_event/<event_id>", methods=["POST"]) # When the date of an event has passed, the event should be shifted to an archive section of the database. Associated passes, tickets, and payment intents should be deleted from the database.
def shift_event(event_id):
    auth_tuple = header_is_complete(request.headers)
    if not auth_tuple:
        return jsonify({"error": "Unauthorized"}), 401
    token, user_id = auth_tuple
    if event_locks.get(event_id):
        event_locks[event_id].acquire()
    else:
        global_lock.acquire()
        event_locks[event_id] = Lock()
        event_locks[event_id].acquire()
        global_lock.release()
    event = db.child("events").child(event_id).get(token=token).val()
    if not event:
        return jsonify({"error": "Event not found"}), 404
    if event["Creator"] != user_id:
        return jsonify({"error": "Unauthorized"}), 401
    if event["Date"] > get_current_timestamp():
        return jsonify({"error": "Event date has not passed yet"}), 400
    try:
        db.child("archive_data").child(event["Creator"]).child("events").child(event_id).set(event, token=token)
        event_passes = db.child("ticket_passes").order_by_child("eventId").equal_to(event_id).get(token=token).val()
        if event_passes:
            for event_pass_id, event_pass in event_passes.items():
                # Remove the ticket hashes from the sensitive data
                db.child("sensitiveData").child(event_pass["owner"]).child("ticket_hashes").child(event_pass_id).remove(token=token)
                db.child("ticket_passes").child(event_pass_id).remove(token=token) 
        db.child("events").child(event_id).remove(token=token)
    except Exception as e:
        traceback.print_exc()
        print(f"Error shifting event {event_id}: {e}")
        return jsonify({"error": "Error shifting event"}), 500
        

@views.route("refund_ticket_pass", methods=["POST"])
def refund_ticket_pass():
    auth_tuple = header_is_complete(request.headers)
    if not auth_tuple:
        return jsonify({"error": "Unauthorized"}), 401
    token, user_id = auth_tuple
    data = request.get_json()
    pass_ids = []
    pass_id = data.get("pass_id")
    if pass_id:
        pass_ids.append(pass_id)
    elif "event_id" in data:
        event_id = data["event_id"]
        ticket_passes = db.child("ticket_passes").order_by_child("eventId").equal_to(event_id).get(token=token).val()
        if not ticket_passes:
            return jsonify({"error": "No ticket passes found for this event"}), 404
        pass_ids = list(ticket_passes.keys())
    else:
        return jsonify({"error": "No pass ID or event ID provided"}), 400
    
    for pass_id in pass_ids:
        ticket_pass = db.child("ticket_passes").child(pass_id).get().val()
        if not ticket_pass:
            return jsonify({"error": "Ticket pass not found"}), 404
        pass_event = db.child("events").child(ticket_pass["eventId"]).get(token=token).val()
        if not pass_event:
            return jsonify({"error": "Event not found"}), 404
        if pass_event["Creator"] != user_id:
            return jsonify({"error": "Unauthorized"}), 401
        creator_stripe_account_id = db.child("sensitiveData").child(user_id).child("stripe_account_id").get(token=server_user["idToken"]).val()
        event_payment_intents = db.child("payment_intents").child(ticket_pass["eventId"]).child(ticket_pass["owner"]).get(token=server_user["idToken"]).val()
        if not event_payment_intents:
            return jsonify({"error": "No payment intents found for this event"}), 404
        try:
            for payment_intent_id in event_payment_intents:
                succeeded = issue_refund(payment_intent_id, reason="requested_by_customer", connected_account_id=creator_stripe_account_id)
                if not succeeded:
                    return jsonify({"error": f"Error issuing refund for payment intent {payment_intent_id}"}), 500
            # Before removing the pass, update the event sales metrics
            categories = ticket_pass.get("ticketAmounts", {})
            if categories:
                for ticket in ticket_pass.get("tickets", {}).values():
                    category = ticket["CategoryName"]
                    if category in categories:
                        categories[category] += 1
                    else:
                        categories[category] = 1
                # Update the event's sold tickets data
                sold_amounts = db.child("event_sensitive_data").child(ticket_pass["eventId"]).child("ticketsSold").get(token=server_user["idToken"]).val()
                if sold_amounts:
                    for category, quantity in categories.items():
                        sold_amounts[category] = sold_amounts.get(category, 0) - quantity # Since the pass is being refunded, we subtract the sold amounts
                    db.child("event_sensitive_data").child(ticket_pass["eventId"]).child("ticketsSold").set(sold_amounts, token=server_user["idToken"])
            # Remove the ticket pass from the database
            db.child("ticket_passes").child(pass_id).remove(token=server_user["idToken"])
            # Remove the ticket hashes from the sensitive data
            db.child("sensitiveData").child(ticket_pass["owner"]).child("ticket_hashes").child(pass_id).remove(token=server_user["idToken"])
            #Remove the payment intents for this pass
            db.child("payment_intents").child(ticket_pass["eventId"]).child(ticket_pass["owner"]).remove(token=server_user["idToken"])
            return jsonify({"message": "Ticket pass refunded successfully"}), 200
        except Exception as e:
            traceback.print_exc()
            print(f"Error refunding ticket pass {pass_id}: {e}")
            return jsonify({"error": "Error refunding ticket pass"}), 500


@views.route("recall_tickets", methods=["POST"])
def recall_tickets():
    # recall all tickets of a pass that have never been checked in. To recall is to remove the ticket and replenish the ticket amount in the pass, the user may choose to recall only a single ticket by passing the ticket ID in the request body
    auth_header = request.headers.get('Authorization')
    user_id = request.headers.get('X-User-ID')
    pass_id = request.headers.get('X-Pass-ID')
    ticket_id = request.json.get('ticket_id')
    if ticket_id:
        print(f"Ticket ID to recall: {ticket_id}")
    else:
        print("No ticket ID provided, recalling all tickets that have never been checked in")
    if not auth_header or not auth_header.startswith('Bearer ') or not user_id or not pass_id:
        return jsonify({"error": "Unauthorized"}), 401
    token = auth_header.split(' ')[1]
    print(f"Recall tickets Token: {token}")
    print(f"User ID Header: {user_id}")
    try:
        db.child("sensitiveData").child(user_id).update({"test": "testing token validity"}, token=token)
        print("Token is valid")
        tickets_pass = db.child("ticket_passes").child(pass_id).get(token=token).val()
        if not tickets_pass:
            return jsonify({"error": "Ticket pass not found"}), 404
        if tickets_pass["owner"] != user_id:
            return jsonify({"error": "Unauthorized"}), 401
        pass_is_valid = True
        if ticket_id:
            if ticket_id not in tickets_pass["tickets"]:
                return jsonify({"error": "Ticket not found in pass"}), 404
            ticket_data = tickets_pass["tickets"][ticket_id]
            if ticket_data["HasBeenCheckedIn"] or ticket_data["IsCurrentlyCheckedIn"]:
                return jsonify({"error": "Ticket has already been checked in, cannot recall"}), 400
            # Replenish the ticket amount in the pass
            tickets_pass["ticketAmounts"][ticket_data["CategoryName"]] += 1
            del tickets_pass["tickets"][ticket_id]
        else:
            for ticket_id in list(tickets_pass["tickets"].keys()):
                ticket_data = tickets_pass["tickets"][ticket_id]
                if ticket_data["HasBeenCheckedIn"] or ticket_data["IsCurrentlyCheckedIn"]:
                    continue
                # Replenish the ticket amount in the pass
                tickets_pass["ticketAmounts"][ticket_data["CategoryName"]] += 1
                del tickets_pass["tickets"][ticket_id]
        # Update the ticket pass in the database
        print(f"Updating ticket pass {pass_id} with recalled tickets")
        db.child("ticket_passes").child(pass_id).set(tickets_pass, token=server_user['idToken'])
        return jsonify({"message": "Tickets recalled successfully"}), 200



    except Exception as e:
        traceback.print_exc()
        print(f"Error: {e}")
        return jsonify({"error": "Unauthorized"}), 401

#python function to get the current unix timestamp
def get_current_timestamp():
    return int(time.time())


def postToFirebase(query, *args):
    # Code to post data to Firebase
    db = connect_to_fire()
    db.child("queries").push(query)





if __name__ == "__main__":
    time = get_current_timestamp()
    print(time)
