from flask import Blueprint, render_template, redirect, url_for, jsonify, request
from flask_login import login_required, current_user
from app.models import db, JobCard
from app.utils import get_dashboard_route, get_notifications_for_user, get_total_unread_count, notify_department
import json

TECH_TASKS = {
    'package': [
        {'key': 'prep_check', 'label': 'Check items & quantity', 'upload': False},
        {'key': 'protect', 'label': 'Protective wrapping', 'upload': False},
        {'key': 'label', 'label': 'Label & documentation', 'upload': False},
    ],
    'weld': [
        {'key': 'safety', 'label': 'Safety setup & PPE', 'upload': False},
        {'key': 'alignment', 'label': 'Alignment & prep', 'upload': False},
        {'key': 'weld', 'label': 'Welding complete', 'upload': False},
        {'key': 'grind', 'label': 'Grinding/finishing', 'upload': False},
    ],
    'install': [
        {'key': 'site_check', 'label': 'Site assessment', 'upload': False},
        {'key': 'mount', 'label': 'Mounting/assembly', 'upload': False},
        {'key': 'secure', 'label': 'Secure & verify', 'upload': False},
        {'key': 'handover', 'label': 'Client handover', 'upload': False},
    ],
    'other': [
        {'key': 'scope', 'label': 'Scope confirmed', 'upload': False},
        {'key': 'execute', 'label': 'Work executed', 'upload': False},
        {'key': 'verify', 'label': 'Verification complete', 'upload': False},
    ],
}

def _parse_json(text):
    if not text:
        return {}
    try:
        return json.loads(text)
    except Exception:
        return {}

def _save_json(obj):
    return json.dumps(obj, ensure_ascii=False)

technician_bp = Blueprint('technician', __name__)

@technician_bp.route('/dashboard')
@login_required
def dashboard():
    if current_user.department != 'technician':
        return redirect(url_for(get_dashboard_route(current_user.department)))

    pending_jobs = JobCard.query.filter_by(current_stage='technician').order_by(JobCard.created_at.desc()).all()
    notifs = get_notifications_for_user(current_user.id)
    unread_count = get_total_unread_count(current_user.id)

    job_meta = {}
    for job in pending_jobs:
        checklist = _parse_json(job.technician_checklist)
        progress = {}
        for option, tasks in TECH_TASKS.items():
            total = len(tasks)
            done = sum(1 for t in tasks if checklist.get(t['key']))
            pct = int((done / total) * 100) if total else 0
            progress[option] = {'done': done, 'total': total, 'pct': pct}
        job_meta[job.id] = {'checklist': checklist, 'progress': progress}

    return render_template(
        'technician/dashboard.html',
        pending_jobs=pending_jobs,
        tasks=TECH_TASKS,
        job_meta=job_meta,
        notifications=notifs,
        unread_count=unread_count
    )

@technician_bp.route('/complete/<int:job_id>', methods=['POST'])
@login_required
def complete(job_id):
    if current_user.department != 'technician':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'technician':
        return jsonify({'error': 'Job not in your queue'}), 400

    data = request.get_json() or {}
    completion_note = (data.get('completion_note') or '').strip()
    option = (data.get('option') or '').strip()
    if not option or option not in TECH_TASKS:
        return jsonify({'error': 'Work option is required'}), 400
    if job.technician_work_option not in TECH_TASKS:
        return jsonify({'error': 'Supervisor must set technician work option'}), 400
    if option != job.technician_work_option:
        return jsonify({'error': 'This job is assigned to a different technician tab'}), 400
    checklist = _parse_json(job.technician_checklist)
    for t in TECH_TASKS[option]:
        if not checklist.get(t['key']):
            return jsonify({'error': 'Complete the technician checklist before marking done'}), 400
    if not completion_note:
        return jsonify({'error': 'Completion note is required'}), 400

    job.current_stage = 'production_supervisor'
    job.status = 'dispatch_review'
    job.completed_at = None
    db.session.commit()

    notify_department(
        'production_supervisor',
        f'Job {job.job_number} completed by Technicians and is ready for dispatch review.',
        job_id=job.id,
        notification_type='routed'
    )
    db.session.commit()

    return jsonify({'success': True})

@technician_bp.route('/update_task/<int:job_id>', methods=['POST'])
@login_required
def update_task(job_id):
    if current_user.department != 'technician':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'technician':
        return jsonify({'error': 'Job not in your queue'}), 400

    data = request.get_json() or {}
    task_key = data.get('task_key')
    done = bool(data.get('done', False))
    if not task_key:
        return jsonify({'error': 'Task key is required'}), 400

    checklist = _parse_json(job.technician_checklist)
    checklist[task_key] = done
    job.technician_checklist = _save_json(checklist)
    db.session.commit()
    return jsonify({'success': True})
