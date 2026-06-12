from flask import Blueprint, request, jsonify, g
from app.decorators import require_auth
from app.services.events_service import create_event, list_events, get_event, update_event, delete_event

bp = Blueprint('events', __name__)


@bp.route('/', methods=['POST'])
@require_auth()
def create():
    data = request.get_json() or {}
    user_id = g.user_id
    try:
        ev = create_event(user_id, data)
        return jsonify(ev), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@bp.route('/', methods=['GET'])
def list_all():
    filters = request.args.to_dict()
    evs = list_events(filters)
    return jsonify(evs), 200


@bp.route('/<event_id>', methods=['GET'])
def detail(event_id):
    ev = get_event(event_id)
    if not ev:
        return jsonify({'error': 'Not found'}), 404
    return jsonify(ev), 200


@bp.route('/<event_id>', methods=['PUT'])
@require_auth()
def update(event_id):
    data = request.get_json() or {}
    user_id = g.user_id
    try:
        ev = update_event(user_id, event_id, data)
        return jsonify(ev), 200
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@bp.route('/<event_id>', methods=['DELETE'])
@require_auth()
def remove(event_id):
    user_id = g.user_id
    try:
        delete_event(user_id, event_id)
        return jsonify({'message': 'Event deleted'}), 200
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403
    except Exception as e:
        return jsonify({'error': str(e)}), 400
