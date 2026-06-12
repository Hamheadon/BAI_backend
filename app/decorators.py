from functools import wraps
from flask import request, jsonify, g
import db_client


def require_auth():
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            auth_header = request.headers.get('Authorization') or request.headers.get('authorization')
            user_id = request.headers.get('X-User-Id') or request.headers.get('X-User-ID')
            if not auth_header or not auth_header.startswith('Bearer ') or not user_id:
                return jsonify({'error': 'Unauthorized'}), 401
            token = auth_header.split(' ')[1]
            try:
                # Verify token by attempting a privileged read using the token
                # This mirrors existing header_is_complete semantics
                db_client.db.child('sensitiveData').child(user_id).child('token_test').get(token=token).val()
                g.auth_token = token
                g.user_id = user_id
            except Exception:
                return jsonify({'error': 'Unauthorized'}), 401
            return fn(*args, **kwargs)
        return wrapper
    return decorator
