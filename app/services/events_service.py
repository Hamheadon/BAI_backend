import db_client
from app.services.firebase_service import get, set, push, remove
import time
import traceback


def create_event(user_id: str, event_data: dict) -> dict:
    # Basic required fields check
    event = event_data.copy()
    event['Creator'] = user_id
    event['Date'] = event.get('Date', int(time.time()))
    # push event to DB
    res = db_client.db.child('events').push(event, token=db_client.server_user['idToken'])
    event_id = res['name']
    event['Id'] = event_id
    db_client.db.child('events').child(event_id).set(event, token=db_client.server_user['idToken'])
    # create sensitive area
    db_client.db.child('event_sensitive_data').child(event_id).set({'ticketsSold': {}}, token=db_client.server_user['idToken'])
    return event


def list_events(filters: dict = None, limit: int = 50):
    # Very simple listing: return all events; filters can be applied client-side
    events = db_client.db.child('events').get(token=db_client.server_user['idToken']).val() or {}
    vals = list(events.values())
    return vals[:limit]


def get_event(event_id: str):
    return db_client.db.child('events').child(event_id).get(token=db_client.server_user['idToken']).val()


def update_event(user_id: str, event_id: str, updates: dict):
    event = get_event(event_id)
    if not event:
        raise ValueError('Event not found')
    if event.get('Creator') != user_id:
        raise PermissionError('Unauthorized')
    event.update(updates)
    db_client.db.child('events').child(event_id).set(event, token=db_client.server_user['idToken'])
    return event


def delete_event(user_id: str, event_id: str):
    event = get_event(event_id)
    if not event:
        raise ValueError('Event not found')
    if event.get('Creator') != user_id:
        raise PermissionError('Unauthorized')
    # If future events, issue refunds via stripe_service
    try:
        import app.services.stripe_service as stripe_service
        if event.get('Date', 0) > int(time.time()):
            payment_intents = db_client.db.child('payment_intents').child(event_id).get(token=db_client.server_user['idToken']).val() or {}
            connected_account_id = db_client.db.child('sensitiveData').child(user_id).child('stripe_account_id').get(token=db_client.server_user['idToken']).val()
            for buyer, intents in payment_intents.items():
                for intent_id in intents:
                    stripe_service.stripe_utils.issue_refund(intent_id, reason='event_deleted', connected_account_id=connected_account_id)
            db_client.db.child('payment_intents').child(event_id).remove(token=db_client.server_user['idToken'])
    except Exception:
        traceback.print_exc()
    # remove ticket passes and sensitive data
    ticket_passes = db_client.db.child('ticket_passes').order_by_child('eventId').equal_to(event_id).get(token=db_client.server_user['idToken']).val() or {}
    for pid, p in ticket_passes.items():
        try:
            db_client.db.child('sensitiveData').child(p['owner']).child('ticket_hashes').child(pid).remove(token=db_client.server_user['idToken'])
        except Exception:
            pass
        db_client.db.child('ticket_passes').child(pid).remove(token=db_client.server_user['idToken'])
    # remove event entries
    db_client.db.child('events').child(event_id).remove(token=db_client.server_user['idToken'])
    db_client.db.child('event_sensitive_data').child(event_id).remove(token=db_client.server_user['idToken'])
    return True
