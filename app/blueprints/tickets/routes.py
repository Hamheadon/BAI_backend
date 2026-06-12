from flask import Blueprint, request, jsonify, g
from app.services.tickets_service import (
    create_ticket_request,
    create_checkout_for_request,
    check_in_ticket,
    recall_tickets,
    refund_ticket_pass,
)
from app.decorators import require_auth

bp = Blueprint('tickets', __name__)


@bp.route('/request', methods=['POST'])
@require_auth()
def ticket_request():
    data = request.get_json() or {}
    user_id = g.user_id
    try:
        create_ticket_request(user_id, data)
        return jsonify({'message': 'Ticket request created'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp.route('/checkout/create', methods=['POST'])
@require_auth()
def checkout_create():
    data = request.get_json() or {}
    user_id = g.user_id
    event_id = data.get('event_id')
    tickets = data.get('tickets')
    success_url = data.get('success_url')
    cancel_url = data.get('cancel_url')
    if not event_id or not tickets:
        return jsonify({'error': 'event_id and tickets are required'}), 400
    try:
        session = create_checkout_for_request(user_id, event_id, tickets, success_url=success_url, cancel_url=cancel_url)
        return jsonify({'url': session.url, 'id': session.id}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp.route('/check_in', methods=['POST'])
@require_auth()
def checkin():
    data = request.get_json() or {}
    try:
        result = check_in_ticket(data)
        return jsonify({'message': result}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@bp.route('/recall', methods=['POST'])
@require_auth()
def recall():
    data = request.get_json() or {}
    try:
        recall_tickets(data)
        return jsonify({'message': 'Recalled tickets'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@bp.route('/refund', methods=['POST'])
@require_auth()
def refund():
    data = request.get_json() or {}
    try:
        refund_ticket_pass(data)
        return jsonify({'message': 'Refund processed'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 400
