from flask import Flask
import os


def create_app(config_obj: str = None):
    """Create and configure the Flask application."""
    app = Flask(__name__)

    # Load configuration from environment if provided
    if config_obj:
        app.config.from_object(config_obj)
    else:
        # Minimal config: allow overriding via env vars
        app.config['ENV'] = os.environ.get('FLASK_ENV', 'production')
        app.config['DEBUG'] = os.environ.get('FLASK_DEBUG', '0') == '1'

    # Register the app's core blueprint routes.
    try:
        from app.blueprints.core import core_bp
        app.register_blueprint(core_bp)
    except Exception as e:
        print(f"Warning: failed to register core blueprint: {e}")

    # Register Stripe blueprint (legacy handlers proxied via app/blueprints/stripe)
    try:
        from app.blueprints.stripe import stripe_bp
        app.register_blueprint(stripe_bp, url_prefix='/stripe')
    except Exception as e:
        print(f"Warning: failed to register Stripe blueprint: {e}")

    # Register Stripe onboarding routes from the legacy stripe_backend package
    try:
        from stripe_backend.website.onboarding import onboarding_views
        app.register_blueprint(onboarding_views, url_prefix='/stripe/onboarding')
    except Exception as e:
        print(f"Warning: failed to register Stripe onboarding blueprint: {e}")
    # Register notifications blueprint
    try:
        from app.blueprints.notifications import notifications_bp
        app.register_blueprint(notifications_bp, url_prefix='/notifications')
    except Exception as e:
        print(f"Warning: failed to register notifications blueprint: {e}")
    # Register tickets blueprint
    try:
        from app.blueprints.tickets import tickets_bp
        app.register_blueprint(tickets_bp, url_prefix='/tickets')
    except Exception as e:
        print(f"Warning: failed to register tickets blueprint: {e}")
    # Register events blueprint
    try:
        from app.blueprints.events import events_bp
        app.register_blueprint(events_bp, url_prefix='/events')
    except Exception as e:
        print(f"Warning: failed to register events blueprint: {e}")

    return app
