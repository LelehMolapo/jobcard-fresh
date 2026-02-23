from app import create_app
from app.models import db

# Create app and database
app = create_app()

with app.app_context():
    # Drop all tables
    db.drop_all()
    
    # Create all tables with new schema
    db.create_all()
    
    print("Database recreated successfully with new schema!")