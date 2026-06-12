"""Lightweight wrapper around `db_client` for common Firebase operations."""
import db_client


def get(path: str, token=None):
    parts = path.strip('/').split('/') if path else []
    ref = db_client.db
    for p in parts:
        ref = ref.child(p)
    return ref.get(token=token).val()


def set(path: str, value, token=None):
    parts = path.strip('/').split('/') if path else []
    ref = db_client.db
    for p in parts[:-1]:
        ref = ref.child(p)
    if parts:
        ref.child(parts[-1]).set(value, token=token)
    else:
        ref.set(value, token=token)


def push(path: str, value, token=None):
    parts = path.strip('/').split('/') if path else []
    ref = db_client.db
    for p in parts:
        ref = ref.child(p)
    return ref.push(value, token=token)


def remove(path: str, token=None):
    parts = path.strip('/').split('/') if path else []
    ref = db_client.db
    for p in parts[:-1]:
        ref = ref.child(p)
    if parts:
        ref.child(parts[-1]).remove(token=token)
