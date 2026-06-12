from flask import Blueprint, request, jsonify
import stripe_backend.website.views as legacy
from app.services.stripe_service import process_webhook

bp = Blueprint('stripe', __name__)

# Proxy legacy handlers to the new `stripe` blueprint so we can migrate incrementally.
bp.add_url_rule('/', endpoint='home', view_func=legacy.home)
bp.add_url_rule('/lobby_data', endpoint='lobby_data', view_func=legacy.getLobbyData, methods=['POST'])
bp.add_url_rule('/checkout_redirect', endpoint='checkout_redirect', view_func=legacy.checkout_redirect)
bp.add_url_rule('/session-status', endpoint='session_status', view_func=legacy.session_status, methods=['GET'])
bp.add_url_rule('/checkout/<id>', endpoint='checkout', view_func=legacy.checkout)
bp.add_url_rule('/waiting_room/', endpoint='waiting_room', view_func=legacy.waiting_room)
bp.add_url_rule('/test-session', endpoint='test_session', view_func=legacy.test_session, methods=['POST'])
# Webhook: use new service processor for safer incremental migration


@bp.route('/session_completed', methods=['POST'])
def session_completed():
	try:
		payload = request.get_json(force=True)
	except Exception:
		payload = None
	if not payload:
		return jsonify({'error': 'Invalid payload'}), 400
	msg, code = process_webhook(payload)
	return jsonify({'message': msg}), code

bp.add_url_rule('/message', endpoint='show_message', view_func=legacy.show_message)
bp.add_url_rule('/delete_event', endpoint='delete_event', view_func=legacy.delete_event, methods=['POST'])
bp.add_url_rule('/delete_event/<event_id>', endpoint='delete_event_with_id', view_func=legacy.delete_event, methods=['POST'])
bp.add_url_rule('/new_tickets', endpoint='new_tickets', view_func=legacy.new_tickets, methods=['POST'])
bp.add_url_rule('/check_in_ticket', endpoint='check_in_ticket', view_func=legacy.transition_ticket, methods=['POST'])
bp.add_url_rule('/shift_event/<event_id>', endpoint='shift_event', view_func=legacy.shift_event, methods=['POST'])
bp.add_url_rule('/refund_ticket_pass', endpoint='refund_ticket_pass', view_func=legacy.refund_ticket_pass, methods=['POST'])
bp.add_url_rule('/recall_tickets', endpoint='recall_tickets', view_func=legacy.recall_tickets, methods=['POST'])
