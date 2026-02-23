from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from datetime import timezone
from flask import url_for
from calendar import monthrange

def get_due_date_status(due_date):
    """Return status color based on due date proximity"""
    if not due_date:
        return 'secondary'
    
    today = datetime.now().date()
    days_until_due = (due_date - today).days
    
    if days_until_due < 0:
        return 'danger'  # Overdue
    elif days_until_due <= 2:
        return 'warning'  # Due soon
    elif days_until_due <= 7:
        return 'info'  # Due this week
    else:
        return 'success'  # On track

def get_dashboard_route(department):
    """Return the appropriate dashboard route for a department"""
    routes = {
        'admin': 'admin.dashboard',
        'production_supervisor': 'production_supervisor.dashboard',
        'printing': 'printing.dashboard',
        'cmt': 'cmt.dashboard',
        'technician': 'technician.dashboard'
    }
    return routes.get(department, 'index')

def get_notifications_for_user(user_id):
    """Get all unread notifications for a user"""
    from app.models import Notification, Comment
    from app.models import User
    
    notifications = {
        'system': [],
        'comments': []
    }
    
    # Get unread system notifications
    system_notifs = Notification.query.filter_by(user_id=user_id, is_read=False).all()
    notifications['system'] = [
        {
            'id': n.id,
            'message': n.message,
            'type': n.notification_type,
            'job_id': n.job_card_id,
            'created_at': n.created_at
        }
        for n in system_notifs
    ]
    
    user = User.query.get(user_id)
    user_department = user.department if user else None
    # Get unread comments from admin to this department
    unread_comments = Comment.query.filter(
        Comment.is_read == False,
        Comment.sender.has(department='admin'),
        Comment.recipient_department == user_department
    ).all()
    
    notifications['comments'] = [
        {
            'id': c.id,
            'subject': c.subject,
            'message': c.message[:100] + '...' if len(c.message) > 100 else c.message,
            'priority': c.priority,
            'job_id': c.job_card_id,
            'created_at': c.created_at
        }
        for c in unread_comments
    ]
    
    return notifications

def get_total_unread_count(user_id):
    """Get total unread notification count for a user"""
    from app.models import Notification, Comment
    from app.models import User
    
    system_count = Notification.query.filter_by(user_id=user_id, is_read=False).count()
    user = User.query.get(user_id)
    user_department = user.department if user else None
    comment_count = Comment.query.filter(
        Comment.is_read == False,
        Comment.sender.has(department='admin'),
        Comment.recipient_department == user_department
    ).count()
    
    return system_count + comment_count

def generate_job_number():
    """Generate a unique job number in format DD/MM/YY-XXXX"""
    from app.models import JobCard
    from datetime import datetime
    
    today = datetime.now()
    date_prefix = today.strftime('%d/%m/%y')
    
    # Count jobs created today
    today_start = today.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today.replace(hour=23, minute=59, second=59, microsecond=999999)
    
    jobs_today = JobCard.query.filter(
        JobCard.created_at >= today_start,
        JobCard.created_at <= today_end
    ).count()
    
    next_num = jobs_today + 1
    return f"{date_prefix}-{next_num:04d}"

def get_sa_now():
    """Return current datetime in South Africa time (Africa/Johannesburg)."""
    try:
        return datetime.now(ZoneInfo("Africa/Johannesburg"))
    except ZoneInfoNotFoundError:
        # Fallback to fixed UTC+2 (South Africa standard time) if tzdata isn't installed
        return datetime.now(timezone(timedelta(hours=2)))

def production_supervisor_allowed_now():
    """Check if Production Supervisor is allowed to work based on SA time."""
    now = get_sa_now()
    weekday = now.weekday()  # 0=Mon ... 6=Sun
    current_time = now.time()

    # Sunday: off
    if weekday == 6:
        return False

    # Saturday: 08:00 - 14:00
    if weekday == 5:
        return time(8, 0) <= current_time < time(14, 0)

    # Monday-Friday:
    # Work 08:00-13:00 and 14:00-17:00
    if time(8, 0) <= current_time < time(13, 0):
        return True
    if time(14, 0) <= current_time < time(17, 0):
        return True

    return False

def notify_department(department, message, job_id=None, notification_type='routed'):
    """Create notifications for all users in a department."""
    from app.models import Notification, User, db
    users = User.query.filter_by(department=department).all()
    for u in users:
        notif = Notification(
            user_id=u.id,
            job_card_id=job_id,
            message=message,
            notification_type=notification_type
        )
        db.session.add(notif)

def get_payday_for_month(year, month):
    """Payday is month-end, or Friday if month-end falls on weekend."""
    last_day = monthrange(year, month)[1]
    payday = datetime(year, month, last_day).date()
    if payday.weekday() == 5:  # Saturday
        payday = payday - timedelta(days=1)
    elif payday.weekday() == 6:  # Sunday
        payday = payday - timedelta(days=2)
    return payday

def get_pay_cycle_dates(reference_date=None):
    """
    Pay cycle resets the day after payday.
    Returns cycle_start (inclusive) and cycle_end_payday (inclusive label).
    """
    ref = reference_date or datetime.now().date()
    this_month_payday = get_payday_for_month(ref.year, ref.month)
    if ref > this_month_payday:
        last_payday = this_month_payday
        if ref.month == 12:
            next_payday = get_payday_for_month(ref.year + 1, 1)
        else:
            next_payday = get_payday_for_month(ref.year, ref.month + 1)
    else:
        if ref.month == 1:
            prev_payday = get_payday_for_month(ref.year - 1, 12)
        else:
            prev_payday = get_payday_for_month(ref.year, ref.month - 1)
        last_payday = prev_payday
        next_payday = this_month_payday

    return {
        'cycle_start': last_payday + timedelta(days=1),
        'cycle_end_payday': next_payday,
        'last_payday': last_payday
    }

def get_department_kpis(department, reference_date=None):
    """
    Shared department KPI counters.
    - pending: jobs currently in this department queue (live)
    - submitted: jobs routed to this department in current pay cycle
    - completed: jobs completed by this department in current pay cycle
    - returned: jobs currently marked returned to this department (live)
    """
    from app.models import db, JobCard, Notification, User

    cycle = get_pay_cycle_dates(reference_date)
    cycle_start_dt = datetime.combine(cycle['cycle_start'], time.min)

    base_jobs = JobCard.query.filter(JobCard.status != 'deleted')
    pending = base_jobs.filter(JobCard.current_stage == department).count()
    returned = base_jobs.filter(
        JobCard.status == 'returned',
        JobCard.return_to_stage == department
    ).count()

    submitted = db.session.query(Notification.job_card_id).join(
        User, Notification.user_id == User.id
    ).filter(
        User.department == department,
        Notification.notification_type.in_(['routed', 'new_job']),
        Notification.created_at >= cycle_start_dt
    ).distinct().count()

    if department == 'production_supervisor':
        completed = db.session.query(Notification.job_card_id).filter(
            Notification.notification_type == 'routed',
            Notification.message.ilike('%routed to your department%'),
            Notification.created_at >= cycle_start_dt
        ).distinct().count()
    elif department == 'printing':
        completed = db.session.query(Notification.job_card_id).filter(
            Notification.notification_type == 'routed',
            Notification.message.ilike('%completed in printing%'),
            Notification.created_at >= cycle_start_dt
        ).distinct().count()
    elif department == 'cmt':
        completed = db.session.query(Notification.job_card_id).filter(
            Notification.notification_type == 'routed',
            Notification.message.ilike('%completed in CMT%'),
            Notification.created_at >= cycle_start_dt
        ).distinct().count()
    elif department == 'technician':
        completed = db.session.query(Notification.job_card_id).filter(
            Notification.notification_type == 'routed',
            Notification.message.ilike('%completed by Technicians%'),
            Notification.created_at >= cycle_start_dt
        ).distinct().count()
    else:
        completed = 0

    return {
        'department': department,
        'pending': pending,
        'submitted': submitted,
        'completed': completed,
        'returned': returned,
        'pay_cycle_start': cycle['cycle_start'].isoformat(),
        'pay_cycle_end': cycle['cycle_end_payday'].isoformat(),
        'last_payday': cycle['last_payday'].isoformat()
    }
