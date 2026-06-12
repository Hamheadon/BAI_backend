from flask import Flask




def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "super!secret key2800?"

    from .views import views
    from .onboarding import onboarding_views

    app.register_blueprint(views, url_prefix="/")
    app.register_blueprint(onboarding_views, url_prefix="/onboarding")

    return app