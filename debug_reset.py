from app import create_app
from app.models import db, JobCard

# Create app and database
app = create_app()

with app.app_context():
    # Check what columns the model has BEFORE drop/create
    print("JobCard model columns BEFORE reset:")
    cols = [col.name for col in JobCard.__table__.columns]
    print(f"  Total: {len(cols)}")
    print(f"  Has completed_at: {'completed_at' in cols}")
    print(f"  All columns: {cols}")
    
    # Drop all tables
    print("\nDropping all tables...")
    db.drop_all()
    
    # Create all tables with new schema
    print("Creating all tables...")
    db.create_all()
    
    print("\nJobCard model columns AFTER reset:")
    cols = [col.name for col in JobCard.__table__.columns]
    print(f"  Total: {len(cols)}")
    print(f"  Has completed_at: {'completed_at' in cols}")
    print(f"  All columns: {cols}")
    
    print("\nDatabase recreated successfully with new schema!")
