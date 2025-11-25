# app.py
from flask import Flask, render_template
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import create_engine
from config import Config

# lightweight SQLAlchemy instance (used if you add models using flask_sqlalchemy)
db = SQLAlchemy()


def create_app():
    """Create and configure the Flask app."""
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object(Config)

    # initialize flask_sqlalchemy extension (some parts of the app may use it)
    db.init_app(app)

    # Create tables defined with declarative Base in models/models.py
    # We use SQLAlchemy's create_engine + Base.metadata.create_all so the
    # models written using declarative_base() are created.
    try:
        from models.models import Base  # declarative Base from models/models.py
        engine = create_engine(app.config["SQLALCHEMY_DATABASE_URI"], echo=False)
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        # If models cannot be imported or tables can't be created, log the error.
        # This prevents the app failing silently during development.
        app.logger.exception("Error creating database tables: %s", e)

    # Register API blueprints

    try:
        from api.routes import api_bp
        app.register_blueprint(api_bp, url_prefix="/api")
    except Exception as e:
        app.logger.exception("Error registering API blueprints: %s", e)

    # UI ROUTES
    @app.route('/employee')
    def employee_dashboard():
        return render_template('employee_dashboard.html')

    @app.route('/manager')
    def manager_dashboard():
        return render_template('manager_dashboard.html')

    @app.route('/calendar')
    def team_calendar():
        return render_template('calendar.html')

    @app.route("/")
    def home():
        return render_template("index.html")

    # Simple health check endpoint
    @app.route("/health")
    def health():
        return {"status": "ok"}

    return app


if __name__ == "__main__":
    application = create_app()
    # Use Flask's built-in server for local development only
    application.run(debug=True, host="0.0.0.0", port=5000)
