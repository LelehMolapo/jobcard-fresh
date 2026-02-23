from flask import Flask
from flask_login import LoginManager
from .models import db, User
from .config import Config
from flask import redirect, url_for
from flask_migrate import Migrate
import os

login_manager = LoginManager()
login_manager.login_view = 'auth.login'

migrate = Migrate()

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    is_vercel = app.config.get('VERCEL') == '1' or os.environ.get('VERCEL') == '1'

    # Auto-migrate SQLite schema for new columns (no data loss).
    # Skip this on Vercel because project filesystem is read-only.
    try:
        if (not is_vercel) and app.config.get('SQLALCHEMY_DATABASE_URI', '').startswith('sqlite:///'):
            from migrate_sqlite import main as migrate_sqlite_main
            migrate_sqlite_main()
    except Exception as e:
        print(f"SQLite migration warning: {e}")
    
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    
    # Create tables (prefer managed migrations in production).
    # Keep this non-fatal so a bootstrap problem doesn't crash serverless startup.
    with app.app_context():
        try:
            should_bootstrap = (not is_vercel) or os.environ.get('AUTO_DB_BOOTSTRAP', '0') == '1'
            if should_bootstrap:
                db.create_all()

                # Create default users if they don't exist (local/dev bootstrap).
                if not User.query.first():
                    print("Seeding default users...")
                    users = [
                        {'username': 'admin', 'email': 'admin@company.com', 'password': 'admin123', 'department': 'admin'},
                        {'username': 'supervisor', 'email': 'supervisor@company.com', 'password': 'super123', 'department': 'production_supervisor'},
                        {'username': 'printing', 'email': 'printing@company.com', 'password': 'print123', 'department': 'printing'},
                        {'username': 'cmt', 'email': 'cmt@company.com', 'password': 'cmt123', 'department': 'cmt'},
                        {'username': 'tech', 'email': 'tech@company.com', 'password': 'tech123', 'department': 'technician'}
                    ]
                    for user_data in users:
                        user = User(
                            username=user_data['username'],
                            email=user_data['email'],
                            department=user_data['department']
                        )
                        user.set_password(user_data['password'])
                        db.session.add(user)
                    db.session.commit()
        except Exception as e:
            print(f"Database bootstrap warning: {e}")
    
    # Register blueprints
    from .blueprints.auth import auth_bp
    from .blueprints.admin import admin_bp
    from .blueprints.production_supervisor import production_supervisor_bp
    from .blueprints.printing import printing_bp
    from .blueprints.cmt import cmt_bp
    from .blueprints.technician import technician_bp
    from .blueprints.communication import communication_bp
    from .blueprints.notifications import notifications_bp
    from .blueprints.reports import reports_bp
    
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(production_supervisor_bp, url_prefix='/production_supervisor')
    app.register_blueprint(printing_bp, url_prefix='/printing')
    app.register_blueprint(cmt_bp, url_prefix='/cmt')
    app.register_blueprint(technician_bp, url_prefix='/technician')
    app.register_blueprint(communication_bp, url_prefix='/communication')
    app.register_blueprint(notifications_bp, url_prefix='/notifications')
    app.register_blueprint(reports_bp, url_prefix='/reports')
    
    @app.route('/')
    def index():
        return redirect(url_for('auth.login'))

    @app.route('/events')
    def sse_events():
        from flask import Response, request
        import json, time
        dept = request.args.get('dept', 'all')

        def stream():
            # Initial event
            yield f"data: {json.dumps({'type': 'stats', 'dept': dept, 'ts': int(time.time())})}\n\n"
            while True:
                time.sleep(15)
                # Heartbeat/stats trigger event
                yield f"data: {json.dumps({'type': 'stats', 'dept': dept, 'ts': int(time.time())})}\n\n"

        return Response(stream(), mimetype='text/event-stream')
    
    return app
