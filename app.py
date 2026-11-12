import os
import secrets
import hmac

from flask import Flask, abort, request, session
from markupsafe import Markup
from werkzeug.security import generate_password_hash
from models import db, User
from routes import main_bp
from api import api_bp

def create_app(test_config=None):
    app = Flask(__name__)
    configured_secret = os.environ.get('SECRET_KEY')
    environment = os.environ.get('APP_ENV', os.environ.get('FLASK_ENV', '')).lower()
    if test_config:
        environment = str(test_config.get('APP_ENV', test_config.get('ENV', environment))).lower()
    if environment == 'production' and not configured_secret and not (
        test_config and test_config.get('SECRET_KEY')
    ):
        raise RuntimeError('SECRET_KEY must be set when running in production mode.')
    app.config.from_mapping(
        SECRET_KEY=configured_secret or secrets.token_urlsafe(32),
        SQLALCHEMY_DATABASE_URI=os.environ.get('DATABASE_URL', 'sqlite:///emp_database.sqlite3'),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.environ.get('SESSION_COOKIE_SECURE') == '1',
        CSRF_ENABLED=True
    )

    if test_config:
        app.config.update(test_config)

    @app.before_request
    def protect_browser_forms():
        if (
            app.config.get('CSRF_ENABLED', True)
            and app.config.get('WTF_CSRF_ENABLED', True)
            and request.blueprint == 'main'
            and request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}
        ):
            expected = session.get('_csrf_token')
            supplied = request.form.get('_csrf_token') or request.headers.get('X-CSRF-Token')
            if not expected or not supplied or not hmac.compare_digest(supplied, expected):
                abort(400, description='Invalid or missing CSRF token.')

    @app.context_processor
    def csrf_helpers():
        def csrf_token():
            token = session.get('_csrf_token')
            if not token:
                token = secrets.token_urlsafe(32)
                session['_csrf_token'] = token
            return token

        def csrf_field():
            return Markup(
                '<input type="hidden" name="_csrf_token" value="{}">'.format(csrf_token())
            )

        return {'csrf_token': csrf_token, 'csrf_field': csrf_field}

    db.init_app(app)

    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp, url_prefix='/api')

    with app.app_context():
        db.create_all()
        admin_exists = User.query.filter_by(role='Admin').first()
        if not admin_exists:
            default_admin = User(
                username='admin',
                password=generate_password_hash('admin123'),
                full_name='System Administrator',
                email='admin@portal.edu',
                role='Admin',
                department='Administration',
                contact='0000000000',
                status='Active'
            )
            db.session.add(default_admin)
            db.session.commit()

    return app

app = create_app()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5001))
    app.run(host='127.0.0.1', debug=os.environ.get('FLASK_DEBUG') == '1', port=port)
