from app import create_app
from app.models import db, User

app = create_app()

with app.app_context():
    default_users = [
        {'username': 'admin', 'email': 'admin@company.com', 'password': 'admin123', 'department': 'admin'},
        {'username': 'supervisor', 'email': 'supervisor@company.com', 'password': 'super123', 'department': 'production_supervisor'},
        {'username': 'printing', 'email': 'printing@company.com', 'password': 'print123', 'department': 'printing'},
        {'username': 'cmt', 'email': 'cmt@company.com', 'password': 'cmt123', 'department': 'cmt'},
        {'username': 'tech', 'email': 'tech@company.com', 'password': 'tech123', 'department': 'technician'}
    ]
    
    for user_data in default_users:
        existing = User.query.filter(
            (User.username == user_data['username']) | (User.email == user_data['email'])
        ).first()
        if existing:
            continue
        user = User(
            username=user_data['username'],
            email=user_data['email'],
            department=user_data['department']
        )
        user.set_password(user_data['password'])
        db.session.add(user)
    
    db.session.commit()
    print("Default users created successfully!")
