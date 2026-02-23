from flask import Blueprint, render_template, redirect, url_for, request, jsonify
from flask_login import login_required, current_user
from app.models import db, JobCard
from app.utils import get_dashboard_route, get_notifications_for_user, get_total_unread_count, notify_department
import json

CMT_TASKS = {
    'cutting': [
        {'key': 'pattern_check', 'label': 'Confirm patterns & sizing', 'upload': False},
        {'key': 'fabric_check', 'label': 'Check fabric quality & grain', 'upload': False},
        {'key': 'marker_layout', 'label': 'Marker layout ready', 'upload': False},
        {'key': 'cutting_done', 'label': 'Cutting completed', 'upload': False},
        {'key': 'bundle_tag', 'label': 'Bundle & tag pieces', 'upload': False},
    ],
    'sewing': [
        {'key': 'machine_setup', 'label': 'Machine setup & thread match', 'upload': False},
        {'key': 'sew_main', 'label': 'Sew main seams', 'upload': False},
        {'key': 'attach_parts', 'label': 'Attach parts (zips/buttons/labels)', 'upload': False},
        {'key': 'fit_check', 'label': 'Fit check / test sample', 'upload': False},
    ],
    'trim': [
        {'key': 'trim_threads', 'label': 'Trim threads & edges', 'upload': False},
        {'key': 'pressing', 'label': 'Pressing/ironing', 'upload': False},
        {'key': 'clean_up', 'label': 'Clean-up & final trims', 'upload': False},
    ],
    'qc': [
        {'key': 'final_inspect', 'label': 'Final inspection', 'upload': False},
        {'key': 'packaging', 'label': 'Packaging & labeling', 'upload': False},
        {'key': 'handoff', 'label': 'Ready for completion', 'upload': False},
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

cmt_bp = Blueprint('cmt', __name__)

@cmt_bp.route('/dashboard')
@login_required
def dashboard():
    if current_user.department != 'cmt':
        return redirect(url_for(get_dashboard_route(current_user.department)))

    pending_jobs = JobCard.query.filter_by(current_stage='cmt').order_by(JobCard.created_at.desc()).all()
    notifs = get_notifications_for_user(current_user.id)
    unread_count = get_total_unread_count(current_user.id)

    job_meta = {}
    for job in pending_jobs:
        checklist = _parse_json(job.cmt_checklist)
        files = _parse_json(job.cmt_task_files)
        progress = {}
        for stage, tasks in CMT_TASKS.items():
            total = len(tasks)
            done = sum(1 for t in tasks if checklist.get(t['key']))
            pct = int((done / total) * 100) if total else 0
            progress[stage] = {'done': done, 'total': total, 'pct': pct}
        overall_total = sum(len(t) for t in CMT_TASKS.values())
        overall_done = sum(1 for tasks in CMT_TASKS.values() for t in tasks if checklist.get(t['key']))
        overall_pct = int((overall_done / overall_total) * 100) if overall_total else 0
        job_meta[job.id] = {
            'checklist': checklist,
            'files': files,
            'progress': progress,
            'overall_pct': overall_pct,
            'overall_done': overall_done,
            'overall_total': overall_total
        }

    return render_template(
        'cmt/dashboard.html',
        pending_jobs=pending_jobs,
        tasks=CMT_TASKS,
        job_meta=job_meta,
        notifications=notifs,
        unread_count=unread_count
    )

@cmt_bp.route('/complete/<int:job_id>', methods=['POST'])
@login_required
def complete(job_id):
    if current_user.department != 'cmt':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'cmt':
        return jsonify({'error': 'Job not in your queue'}), 400

    data = request.get_json() or {}
    completion_note = (data.get('completion_note') or '').strip()
    checklist = _parse_json(job.cmt_checklist)
    for tasks in CMT_TASKS.values():
        for t in tasks:
            if not checklist.get(t['key']):
                return jsonify({'error': 'Complete the CMT checklist before marking done'}), 400
    if not completion_note:
        return jsonify({'error': 'Completion note is required'}), 400

    job.current_stage = 'production_supervisor'
    job.status = 'dispatch_review'
    job.completed_at = None
    db.session.commit()

    notify_department(
        'production_supervisor',
        f'Job {job.job_number} completed in CMT and is ready for dispatch review.',
        job_id=job.id,
        notification_type='routed'
    )
    db.session.commit()

    return jsonify({'success': True})

@cmt_bp.route('/update_task/<int:job_id>', methods=['POST'])
@login_required
def update_task(job_id):
    if current_user.department != 'cmt':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'cmt':
        return jsonify({'error': 'Job not in your queue'}), 400

    data = request.get_json() or {}
    task_key = data.get('task_key')
    done = bool(data.get('done', False))
    if not task_key:
        return jsonify({'error': 'Task key is required'}), 400

    checklist = _parse_json(job.cmt_checklist)
    checklist[task_key] = done
    job.cmt_checklist = _save_json(checklist)
    db.session.commit()
    return jsonify({'success': True})
