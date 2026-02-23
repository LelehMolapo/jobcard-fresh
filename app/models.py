from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256))
    department = db.Column(db.String(50), nullable=False)  # admin, production_supervisor, printing, cmt, technician
    full_name = db.Column(db.String(120))
    employee_id = db.Column(db.String(50))
    id_number = db.Column(db.String(50))
    job_title = db.Column(db.String(100))
    work_phone = db.Column(db.String(50))
    work_location = db.Column(db.String(100))
    profile_image = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    jobs_created = db.relationship('JobCard', backref='creator', lazy=True, foreign_keys='JobCard.created_by')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class JobCard(db.Model):
    __tablename__ = 'job_cards'
    
    id = db.Column(db.Integer, primary_key=True)
    job_number = db.Column(db.String(20), unique=True, nullable=False)
    
    # Client Information
    company_name = db.Column(db.String(200))
    contact_person = db.Column(db.String(100))
    telephone = db.Column(db.String(50))
    email = db.Column(db.String(120))
    order_date = db.Column(db.Date)
    due_date = db.Column(db.Date)
    po_number = db.Column(db.String(100))
    
    # Product Information
    product_name = db.Column(db.String(200))
    product_code = db.Column(db.String(50))
    product_material = db.Column(db.String(100))
    product_dimensions = db.Column(db.String(100))
    product_description = db.Column(db.Text)
    admin_note = db.Column(db.Text)
    product_quantity = db.Column(db.Integer)
    payment_status = db.Column(db.String(20), default='pending')  # paid, pending
    process_type = db.Column(db.String(50))  # eco_solvent, dye_sublimation, cmt, technician, paper_print
    
    # Design/file fields
    client_design_path = db.Column(db.String(300))
    supervisor_design_path = db.Column(db.String(300))
    printing_method = db.Column(db.String(50))
    pixelation_issues = db.Column(db.Text)
    
    # Stages
    status = db.Column(db.String(50), default='created')  # created, production_supervisor, printing, cmt, technician, completed, returned, dispatch_review
    current_stage = db.Column(db.String(50), default='admin')
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = db.Column(db.DateTime)
    return_to_stage = db.Column(db.String(50))
    return_reason = db.Column(db.Text)
    returned_at = db.Column(db.DateTime)
    returned_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    supervisor_note = db.Column(db.Text)
    required_materials = db.Column(db.Text)
    # Supervisor checklist fields
    specs_checked = db.Column(db.Boolean, default=False)
    specs_checked_at = db.Column(db.DateTime)
    materials_confirmed = db.Column(db.Boolean, default=False)
    materials_confirmed_at = db.Column(db.DateTime)
    priority_level = db.Column(db.String(20))  # normal, due_soon, overdue
    coordination_note = db.Column(db.Text)
    coordination_department = db.Column(db.String(50))
    return_acknowledged = db.Column(db.Boolean, default=False)
    return_acknowledged_at = db.Column(db.DateTime)
    blocker_note = db.Column(db.Text)
    blocker_reported_at = db.Column(db.DateTime)
    # Printing checklist + files (JSON stored as TEXT)
    printing_checklist = db.Column(db.Text)
    printing_task_files = db.Column(db.Text)
    cmt_checklist = db.Column(db.Text)
    cmt_task_files = db.Column(db.Text)
    eco_work_option = db.Column(db.String(30))  # design_only, print_only, design_and_print
    dye_work_option = db.Column(db.String(30))  # print_only, press_only, print_and_press
    dye_substage = db.Column(db.String(20))  # print, press
    paper_work_option = db.Column(db.String(30))  # paper_books, paper_receipts, paper_tickets, paper_other
    technician_work_option = db.Column(db.String(30))  # package, weld, install, other
    technician_checklist = db.Column(db.Text)
    technician_welding_type = db.Column(db.String(100))
    technician_welding_material = db.Column(db.String(100))
    technician_welding_measurements = db.Column(db.String(100))
    technician_other_details = db.Column(db.Text)

    # Financials
    material_cost = db.Column(db.Float, default=0.0)
    labor_hours = db.Column(db.Float, default=0.0)
    labor_rate = db.Column(db.Float, default=0.0)
    wastage_cost = db.Column(db.Float, default=0.0)
    
    # Foreign Keys
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    
    # Relationships
    admin_stage = db.relationship('AdminStage', backref='job_card', uselist=False, lazy=True)

class AdminStage(db.Model):
    __tablename__ = 'admin_stages'
    
    id = db.Column(db.Integer, primary_key=True)
    job_card_id = db.Column(db.Integer, db.ForeignKey('job_cards.id'), unique=True)
    signature = db.Column(db.String(100))
    admin_date = db.Column(db.Date)
    admin_time = db.Column(db.Time)
    order_date = db.Column(db.Date)
    due_date = db.Column(db.Date)
    po_rcp = db.Column(db.String(200))
    completed = db.Column(db.Boolean, default=False)
    completed_at = db.Column(db.DateTime)

class Notification(db.Model):
    __tablename__ = 'notifications'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    job_card_id = db.Column(db.Integer, db.ForeignKey('job_cards.id'))
    message = db.Column(db.String(500))
    notification_type = db.Column(db.String(50))  # due_date, stage_complete, returned, new_job
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Comment(db.Model):
    __tablename__ = 'comments'

    id = db.Column(db.Integer, primary_key=True)
    job_card_id = db.Column(db.Integer, db.ForeignKey('job_cards.id'), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    recipient_department = db.Column(db.String(50), nullable=False)  # admin, production_supervisor, printing, cmt, technician
    subject = db.Column(db.String(200))
    message = db.Column(db.Text, nullable=False)
    # Threading
    parent_id = db.Column(db.Integer, db.ForeignKey('comments.id'))
    thread_id = db.Column(db.Integer, db.ForeignKey('comments.id'))
    priority = db.Column(db.String(20), default='normal')  # normal, high, urgent
    status = db.Column(db.String(20), default='sent')  # sent, read, archived
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    read_at = db.Column(db.DateTime)

    # Relationships
    sender = db.relationship('User', backref='sent_comments', lazy=True)
    job_card = db.relationship('JobCard', backref='comments', lazy=True)
    parent = db.relationship(
        'Comment',
        remote_side=[id],
        foreign_keys=[parent_id],
        backref='children',
        uselist=False
    )
    thread = db.relationship(
        'Comment',
        remote_side=[id],
        foreign_keys=[thread_id],
        uselist=False
    )

    def mark_as_read(self):
        if not self.is_read:
            self.is_read = True
            self.status = 'read'
            self.read_at = datetime.utcnow()
            db.session.commit()

class DepartmentMessage(db.Model):
    __tablename__ = 'department_messages'

    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    sender_department = db.Column(db.String(50), nullable=False)
    message = db.Column(db.Text, nullable=False)
    attachment_path = db.Column(db.String(300))
    attachment_name = db.Column(db.String(200))
    attachment_type = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    sender = db.relationship('User', backref='department_messages', lazy=True)

class WorkLog(db.Model):
    __tablename__ = 'work_logs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    hours_worked = db.Column(db.Float, default=0.0)
    type = db.Column(db.String(20), default='overtime')  # overtime, time_back
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class DepartmentWeeklyReport(db.Model):
    __tablename__ = 'department_weekly_reports'

    id = db.Column(db.Integer, primary_key=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    department = db.Column(db.String(50), nullable=False)
    week_start = db.Column(db.Date, nullable=False)
    week_end = db.Column(db.Date, nullable=False)
    summary = db.Column(db.Text)
    blockers = db.Column(db.Text)
    needs = db.Column(db.Text)
    signature = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    forwarded_to_admin = db.Column(db.Boolean, default=False)
    forwarded_at = db.Column(db.DateTime)

    reporter = db.relationship('User', backref='department_weekly_reports', lazy=True)

class SupervisorWeeklyReport(db.Model):
    __tablename__ = 'supervisor_weekly_reports'

    id = db.Column(db.Integer, primary_key=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    week_start = db.Column(db.Date, nullable=False)
    week_end = db.Column(db.Date, nullable=False)
    summary = db.Column(db.Text)
    blockers = db.Column(db.Text)
    materials_issues = db.Column(db.Text)
    needs = db.Column(db.Text)
    signature = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reporter = db.relationship('User', backref='weekly_reports', lazy=True)

class PrintingTaskLog(db.Model):
    __tablename__ = 'printing_task_logs'

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey('job_cards.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    task_key = db.Column(db.String(50))
    action = db.Column(db.String(30))  # checked, unchecked, file_uploaded, completed
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    job = db.relationship('JobCard', backref='printing_task_logs', lazy=True)
    user = db.relationship('User', backref='printing_task_logs', lazy=True)
