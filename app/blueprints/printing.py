from flask import Blueprint, render_template, redirect, url_for, request, jsonify, current_app
from flask_login import login_required, current_user
from app.models import db, JobCard, PrintingTaskLog
from app.utils import get_dashboard_route, get_notifications_for_user, get_total_unread_count, notify_department
from datetime import datetime
from werkzeug.utils import secure_filename
import os
import json

PRINTING_TASKS = {
    'design_only': [
        {'key': 'specs_check', 'label': 'Verify specs & dimensions', 'upload': False},
        {'key': 'client_file_quality', 'label': 'Check client file quality', 'upload': False},
        {'key': 'design_layout', 'label': 'Prepare design layout', 'upload': True},
        {'key': 'design_approval', 'label': 'Final approval for design', 'upload': False},
    ],
    'print_only': [
        {'key': 'materials_loaded', 'label': 'Load materials & inks', 'upload': False},
        {'key': 'test_sample', 'label': 'Print test sample', 'upload': False},
        {'key': 'final_print', 'label': 'Final print run', 'upload': False},
        {'key': 'quality_check', 'label': 'Quality check', 'upload': False},
    ],
    'press_only': [
        {'key': 'press_setup', 'label': 'Heat press setup', 'upload': False},
        {'key': 'press_test', 'label': 'Press test sample', 'upload': False},
        {'key': 'press_complete', 'label': 'Heat press completed', 'upload': False},
        {'key': 'final_qc', 'label': 'Final quality check', 'upload': False},
    ],
    'print_and_press': [
        {'key': 'materials_loaded', 'label': 'Load materials & inks', 'upload': False},
        {'key': 'test_sample', 'label': 'Print test sample', 'upload': False},
        {'key': 'final_print', 'label': 'Final print run', 'upload': False},
        {'key': 'press_setup', 'label': 'Heat press setup', 'upload': False},
        {'key': 'press_complete', 'label': 'Heat press completed', 'upload': False},
        {'key': 'quality_check', 'label': 'Quality check', 'upload': False},
    ],
    'paper_books': [
        {'key': 'paper_specs', 'label': 'Confirm pagination & specs', 'upload': False},
        {'key': 'imposition', 'label': 'Imposition & layout setup', 'upload': False},
        {'key': 'proof_print', 'label': 'Proof print approval', 'upload': True},
        {'key': 'print_run', 'label': 'Print run', 'upload': False},
        {'key': 'fold_gather', 'label': 'Fold & gather sections', 'upload': False},
        {'key': 'binding', 'label': 'Binding & finishing', 'upload': False},
        {'key': 'final_qc', 'label': 'Final quality check', 'upload': False},
    ],
    'paper_receipts': [
        {'key': 'sequence_check', 'label': 'Numbering & sequence check', 'upload': False},
        {'key': 'duplicate_sets', 'label': 'Duplicate set alignment', 'upload': False},
        {'key': 'perforation', 'label': 'Perforation setup', 'upload': False},
        {'key': 'proof_print', 'label': 'Proof print approval', 'upload': True},
        {'key': 'print_run', 'label': 'Print run', 'upload': False},
        {'key': 'padding', 'label': 'Padding & glue', 'upload': False},
        {'key': 'final_qc', 'label': 'Final quality check', 'upload': False},
    ],
    'paper_tickets': [
        {'key': 'numbering', 'label': 'Numbering / variable data', 'upload': False},
        {'key': 'security', 'label': 'Security marks / features', 'upload': False},
        {'key': 'perforation', 'label': 'Perforation setup', 'upload': False},
        {'key': 'proof_print', 'label': 'Proof print approval', 'upload': True},
        {'key': 'print_run', 'label': 'Print run', 'upload': False},
        {'key': 'cutting', 'label': 'Cutting & trimming', 'upload': False},
        {'key': 'final_qc', 'label': 'Final quality check', 'upload': False},
    ],
    'paper_other': [
        {'key': 'paper_specs', 'label': 'Confirm specs & stock', 'upload': False},
        {'key': 'setup', 'label': 'Machine setup', 'upload': False},
        {'key': 'proof_print', 'label': 'Proof print approval', 'upload': True},
        {'key': 'print_run', 'label': 'Print run', 'upload': False},
        {'key': 'finishing', 'label': 'Finishing', 'upload': False},
        {'key': 'final_qc', 'label': 'Final quality check', 'upload': False},
    ],
    'design_and_print': [
        {'key': 'specs_check', 'label': 'Verify specs & dimensions', 'upload': False},
        {'key': 'design_layout', 'label': 'Prepare design layout', 'upload': True},
        {'key': 'materials_loaded', 'label': 'Load materials & inks', 'upload': False},
        {'key': 'test_sample', 'label': 'Print test sample', 'upload': False},
        {'key': 'final_print', 'label': 'Final print run', 'upload': False},
        {'key': 'quality_check', 'label': 'Quality check', 'upload': False},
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

printing_bp = Blueprint('printing', __name__)

@printing_bp.route('/dashboard')
@login_required
def dashboard():
    if current_user.department != 'printing':
        return redirect(url_for(get_dashboard_route(current_user.department)))

    dept = current_user.department
    pending_jobs = JobCard.query.filter_by(current_stage='printing').order_by(JobCard.created_at.desc()).all()
    notifs = get_notifications_for_user(current_user.id)
    unread_count = get_total_unread_count(current_user.id)

    job_meta = {}
    for job in pending_jobs:
        checklist = _parse_json(job.printing_checklist)
        files = _parse_json(job.printing_task_files)
        progress = {}
        for option, tasks in PRINTING_TASKS.items():
            total = len(tasks)
            done = sum(1 for t in tasks if checklist.get(t['key']))
            pct = int((done / total) * 100) if total else 0
            progress[option] = {'done': done, 'total': total, 'pct': pct}
        logs = PrintingTaskLog.query.filter_by(job_id=job.id).order_by(PrintingTaskLog.created_at.desc()).limit(5).all()
        job_meta[job.id] = {'checklist': checklist, 'files': files, 'progress': progress, 'logs': logs}

    return render_template(
        'printing/dashboard.html',
        department=dept,
        pending_jobs=pending_jobs,
        tasks=PRINTING_TASKS,
        job_meta=job_meta,
        notifications=notifs,
        unread_count=unread_count
    )

@printing_bp.route('/complete/<int:job_id>', methods=['POST'])
@login_required
def complete(job_id):
    if current_user.department != 'printing':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'printing':
        return jsonify({'error': 'Job not in your queue'}), 400

    data = request.get_json() or {}
    option = data.get('option')
    completion_note = (data.get('completion_note') or '').strip()

    if not option or option not in PRINTING_TASKS:
        return jsonify({'error': 'Work option is required'}), 400
    
    # Validate based on process type/work option
    if job.process_type == 'eco_solvent':
        if job.eco_work_option not in ['design_only', 'print_only', 'design_and_print']:
            return jsonify({'error': 'Supervisor must set eco work option'}), 400
        if option != job.eco_work_option:
            return jsonify({'error': 'This job is assigned to a different eco tab'}), 400
    elif job.process_type == 'dye_sublimation':
        if job.dye_work_option not in ['print_only', 'press_only', 'print_and_press']:
            return jsonify({'error': 'Supervisor must set dye work option'}), 400
        if job.dye_work_option == 'print_only' and option != 'print_only':
            return jsonify({'error': 'This job is assigned to Print Only'}), 400
        if job.dye_work_option == 'press_only' and option != 'press_only':
            return jsonify({'error': 'This job is assigned to Press Only'}), 400
        # Logic for print_and_press phases handled below
    elif job.process_type == 'paper_print':
        if job.paper_work_option not in ['paper_books', 'paper_receipts', 'paper_tickets', 'paper_other']:
            return jsonify({'error': 'Supervisor must set paper work option'}), 400
        if option != job.paper_work_option:
            return jsonify({'error': 'This job is assigned to a different paper tab'}), 400

    checklist = _parse_json(job.printing_checklist)
    for t in PRINTING_TASKS[option]:
        if not checklist.get(t['key']):
            return jsonify({'error': 'Complete the checklist before marking done'}), 400
    if not completion_note:
        return jsonify({'error': 'Completion note is required'}), 400

    if job.process_type == 'dye_sublimation':
        job.printing_method = job.dye_work_option or option
    elif job.process_type == 'eco_solvent':
        job.printing_method = job.eco_work_option or option
    elif job.process_type == 'paper_print':
        job.printing_method = job.paper_work_option or option
    else:
        job.printing_method = option

    # Dye: print+press is two-phase
    if job.process_type == 'dye_sublimation' and job.dye_work_option == 'print_and_press':
        if job.dye_substage != 'press':
            # complete print phase, move to press phase
            job.dye_substage = 'press'
            db.session.commit()
            log = PrintingTaskLog(
                job_id=job.id,
                user_id=current_user.id,
                task_key='print_and_press',
                action='phase_complete',
                note=completion_note
            )
            db.session.add(log)
            db.session.commit()
            return jsonify({'success': True, 'next_phase': 'press'})
        # press phase completes the job
    if job.process_type == 'eco_solvent' and option in ['design_only', 'print_only', 'design_and_print']:
        job.printing_method = option

    job.current_stage = 'production_supervisor'
    job.status = 'dispatch_review'
    job.completed_at = None
    db.session.commit()

    log = PrintingTaskLog(
        job_id=job.id,
        user_id=current_user.id,
        task_key=option,
        action='completed',
        note=completion_note
    )
    db.session.add(log)
    db.session.commit()

    notify_department(
        'production_supervisor',
        f'Job {job.job_number} completed in printing and is ready for dispatch review.',
        job_id=job.id,
        notification_type='routed'
    )
    db.session.commit()

    return jsonify({'success': True})

@printing_bp.route('/update_task/<int:job_id>', methods=['POST'])
@login_required
def update_task(job_id):
    if current_user.department != 'printing':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'printing':
        return jsonify({'error': 'Job not in your queue'}), 400

    data = request.get_json() or {}
    task_key = data.get('task_key')
    done = bool(data.get('done', False))
    if not task_key:
        return jsonify({'error': 'Task key is required'}), 400

    checklist = _parse_json(job.printing_checklist)
    checklist[task_key] = done
    job.printing_checklist = _save_json(checklist)
    db.session.commit()
    log = PrintingTaskLog(
        job_id=job.id,
        user_id=current_user.id,
        task_key=task_key,
        action='checked' if done else 'unchecked'
    )
    db.session.add(log)
    db.session.commit()
    return jsonify({'success': True})

@printing_bp.route('/upload_task_file/<int:job_id>', methods=['POST'])
@login_required
def upload_task_file(job_id):
    if current_user.department != 'printing':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'printing':
        return jsonify({'error': 'Job not in your queue'}), 400

    task_key = request.form.get('task_key')
    file = request.files.get('file')
    if not task_key or not file or not file.filename:
        return jsonify({'error': 'Task and file are required'}), 400

    filename = secure_filename(file.filename)
    if not filename:
        return jsonify({'error': 'Invalid filename'}), 400
    ext = os.path.splitext(filename)[1].lower()
    if ext not in {'.jpg', '.jpeg', '.png', '.gif', '.pdf'}:
        return jsonify({'error': 'Invalid file type'}), 400

    upload_dir = current_app.config.get('UPLOAD_FOLDER')
    os.makedirs(upload_dir, exist_ok=True)
    save_name = f"printing_{job.job_number}_{task_key}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
    filepath = os.path.join(upload_dir, save_name)
    file.save(filepath)

    files = _parse_json(job.printing_task_files)
    files[task_key] = save_name
    job.printing_task_files = _save_json(files)
    db.session.commit()
    log = PrintingTaskLog(
        job_id=job.id,
        user_id=current_user.id,
        task_key=task_key,
        action='file_uploaded'
    )
    db.session.add(log)
    db.session.commit()

    return jsonify({
        'success': True,
        'file_url': url_for('static', filename=f"uploads/{save_name}")
    })
