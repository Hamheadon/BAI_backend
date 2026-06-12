from flask import Blueprint, request, jsonify
from app.services.notification_service import subscribe_token, unsubscribe_token, publish_to_topic
from app.decorators import require_auth
from flask import g

bp = Blueprint('notifications', __name__)


@bp.route('/register', methods=['POST'])
@require_auth()
def register():
    data = request.get_json() or {}
    user_id = g.user_id
    payload_user_id = data.get('user_id')
    token = data.get('token')
    tags = data.get('tags', [])
    if payload_user_id and payload_user_id != user_id:
        return jsonify({'error': 'user_id does not match authenticated user'}), 400
    if not token:
        return jsonify({'error': 'user_id and token are required'}), 400
    try:
        subscribe_token(user_id, token, tags)
        return jsonify({'message': 'Notification token registered successfully'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp.route('/subscribe', methods=['POST'])
@require_auth()
def subscribe():
    data = request.get_json() or {}
    user_id = data.get('user_id')
    token = data.get('token')
    tags = data.get('tags', [])
    if not user_id or not token:
        return jsonify({'error': 'user_id and token are required'}), 400
    try:
        subscribe_token(user_id, token, tags)
        return jsonify({'message': 'Subscribed successfully'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp.route('/unsubscribe', methods=['POST'])
@require_auth()
def unsubscribe():
    data = request.get_json() or {}
    user_id = data.get('user_id')
    token = data.get('token')
    tags = data.get('tags', [])
    if not user_id or not token:
        return jsonify({'error': 'user_id and token are required'}), 400
    try:
        unsubscribe_token(user_id, token, tags)
        return jsonify({'message': 'Unsubscribed successfully'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp.route('/publish', methods=['POST'])
@require_auth()
def publish():
    data = request.get_json() or {}
    title = data.get('title')
    body = data.get('body')
    topic = data.get('topic')
    payload = data.get('data', {})
    if not title or not body or not topic:
        return jsonify({'error': 'title, body and topic are required'}), 400
    try:
        resp = publish_to_topic(topic, title, body, payload)
        return jsonify({'message': 'Notification published', 'response': resp}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500
