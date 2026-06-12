from typing import List, Optional
import db_client
from db_client import db, messaging


def subscribe_token(user_id: str, device_token: str, tags: Optional[List[str]] = None):
    """Register a device token and subscribe it to tags (topics)."""
    # store token
    fcm_ref = db.child('fcm_data').child(user_id).get(token=db_client.server_user['idToken']).val() or {}
    tokens = fcm_ref.get('tokens', [])
    if device_token not in tokens:
        tokens.append(device_token)
    fcm_ref['tokens'] = tokens
    # merge tags
    existing_tags = fcm_ref.get('tags', [])
    for tag in tags or []:
        if tag not in existing_tags:
            existing_tags.append(tag)
            try:
                messaging.subscribe_to_topic(device_token, tag)
            except Exception:
                # best-effort; continue
                pass
    fcm_ref['tags'] = existing_tags
    db.child('fcm_data').child(user_id).set(fcm_ref, token=db_client.server_user['idToken'])


def unsubscribe_token(user_id: str, device_token: str, tags: Optional[List[str]] = None):
    """Unregister a device token from tags and remove it if no tags left."""
    fcm_ref = db.child('fcm_data').child(user_id).get(token=db_client.server_user['idToken']).val() or {}
    tokens = fcm_ref.get('tokens', [])
    if device_token in tokens:
        # unsubscribe from topics
        for tag in tags or fcm_ref.get('tags', []):
            try:
                messaging.unsubscribe_from_topic(device_token, tag)
            except Exception:
                pass
        tokens = [t for t in tokens if t != device_token]
        fcm_ref['tokens'] = tokens
    # if tags provided, remove them from stored tags
    if tags:
        existing_tags = fcm_ref.get('tags', [])
        fcm_ref['tags'] = [t for t in existing_tags if t not in tags]
    db.child('fcm_data').child(user_id).set(fcm_ref, token=db_client.server_user['idToken'])


def publish_to_topic(topic: str, title: str, body: str, data: dict = None):
    """Send a notification to a topic via Firebase Messaging."""
    return db_client.send_to_topic(topic, title, body, data=data)
