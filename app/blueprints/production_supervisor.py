from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify, current_app
from flask_login import login_required, current_user
from app.models import db, JobCard, SupervisorWeeklyReport, DepartmentWeeklyReport
from sqlalchemy import or_
from datetime import datetime
from werkzeug.utils import secure_filename
import os
from app.utils import (
    get_dashboard_route,
    get_notifications_for_user,
    get_total_unread_count,
    notify_department,
    production_supervisor_allowed_now,
    generate_job_number
)

production_supervisor_bp = Blueprint('production_supervisor', __name__)

@production_supervisor_bp.before_request
def enforce_work_hours():
    return

@production_supervisor_bp.route('/dashboard')
@login_required
def dashboard():
    if current_user.department != 'production_supervisor':
        return redirect(url_for(get_dashboard_route(current_user.department)))

    pending_jobs = JobCard.query.filter(
        JobCard.current_stage == 'production_supervisor',
        JobCard.status != 'dispatch_review'
    ).order_by(JobCard.created_at.desc()).all()
    dispatch_review_jobs = JobCard.query.filter_by(
        current_stage='production_supervisor',
        status='dispatch_review'
    ).order_by(JobCard.updated_at.desc()).all()
    returned_jobs = JobCard.query.filter(
        JobCard.status == 'returned',
        or_(JobCard.return_acknowledged == False, JobCard.return_acknowledged.is_(None))
    ).order_by(JobCard.returned_at.desc()).all()
    recent_weekly_reports = SupervisorWeeklyReport.query.order_by(SupervisorWeeklyReport.created_at.desc()).limit(6).all()
    specs_checked_count = sum(1 for j in pending_jobs if j.specs_checked)
    materials_confirmed_count = sum(1 for j in pending_jobs if j.materials_confirmed)
    priority_set_count = sum(1 for j in pending_jobs if j.priority_level)
    blocker_count = sum(1 for j in pending_jobs if j.blocker_note)
    today = datetime.utcnow().date()
    due_today = JobCard.query.filter(
        JobCard.current_stage == 'production_supervisor',
        JobCard.status != 'dispatch_review',
        JobCard.due_date == today
    ).count()
    overdue = JobCard.query.filter(
        JobCard.current_stage == 'production_supervisor',
        JobCard.status != 'dispatch_review',
        JobCard.due_date < today
    ).count()
    notifs = get_notifications_for_user(current_user.id)
    unread_count = get_total_unread_count(current_user.id)
    deleted_jobs = JobCard.query.filter_by(status='deleted').order_by(JobCard.updated_at.desc()).all()
    department_reports = DepartmentWeeklyReport.query.order_by(DepartmentWeeklyReport.created_at.desc()).all()

    return render_template(
        'production_supervisor/dashboard.html',
        pending_jobs=pending_jobs,
        dispatch_review_jobs=dispatch_review_jobs,
        returned_jobs=returned_jobs,
        recent_weekly_reports=recent_weekly_reports,
        specs_checked_count=specs_checked_count,
        materials_confirmed_count=materials_confirmed_count,
        priority_set_count=priority_set_count,
        blocker_count=blocker_count,
        due_today=due_today,
        overdue=overdue,
        notifications=notifs,
        unread_count=unread_count,
        deleted_jobs=deleted_jobs,
        department_reports=department_reports
    )

@production_supervisor_bp.route('/api/badges')
@login_required
def api_badges():
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    pending_jobs = JobCard.query.filter(
        JobCard.current_stage == 'production_supervisor',
        JobCard.status != 'dispatch_review'
    ).count()
    dispatch_review_count = JobCard.query.filter_by(
        current_stage='production_supervisor',
        status='dispatch_review'
    ).count()
    returned_jobs = JobCard.query.filter(
        JobCard.status == 'returned',
        or_(JobCard.return_acknowledged == False, JobCard.return_acknowledged.is_(None))
    ).count()
    priority_set = JobCard.query.filter(
        JobCard.current_stage == 'production_supervisor',
        JobCard.priority_level.isnot(None)
    ).count()
    blocker_count = JobCard.query.filter(
        JobCard.current_stage == 'production_supervisor',
        JobCard.blocker_note.isnot(None)
    ).count()
    coord_count = JobCard.query.filter(
        JobCard.current_stage == 'production_supervisor',
        JobCard.coordination_note.isnot(None)
    ).count()

    return jsonify({
        'pending': pending_jobs,
        'dispatch_review': dispatch_review_count,
        'priority': priority_set,
        'returns': returned_jobs,
        'blockers': blocker_count,
        'coord': coord_count
    })

@production_supervisor_bp.route('/route_job/<int:job_id>', methods=['POST'])
@login_required
def route_job(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    data = request.get_json() or {}
    process_type = data.get('process_type') or job.process_type
    routing_note = (data.get('routing_note') or '').strip()
    required_materials = (data.get('required_materials') or '').strip()
    admin_note_update = (data.get('admin_note') or '').strip()
    eco_option = (data.get('eco_option') or '').strip()
    dye_option = (data.get('dye_option') or '').strip()
    paper_option = (data.get('paper_option') or '').strip()
    technician_option = (data.get('technician_option') or '').strip()
    technician_welding_type = (data.get('technician_welding_type') or '').strip()
    technician_welding_material = (data.get('technician_welding_material') or '').strip()
    technician_welding_measurements = (data.get('technician_welding_measurements') or '').strip()
    technician_other_details = (data.get('technician_other_details') or '').strip()

    if not process_type:
        return jsonify({'error': 'Process type is required'}), 400
    if process_type == 'eco_solvent' and eco_option not in ['design_only', 'print_only', 'design_and_print']:
        return jsonify({'error': 'Eco work option is required'}), 400
    if process_type == 'dye_sublimation' and dye_option not in ['print_only', 'press_only', 'print_and_press']:
        return jsonify({'error': 'Dye work option is required'}), 400
    if process_type == 'paper_print' and paper_option not in ['paper_books', 'paper_receipts', 'paper_tickets', 'paper_other']:
        return jsonify({'error': 'Paper work option is required'}), 400
    if process_type == 'technician' and technician_option not in ['package', 'weld', 'install', 'other']:
        return jsonify({'error': 'Technician work option is required'}), 400
    if process_type == 'technician':
        if technician_option == 'weld' and (not technician_welding_type or not technician_welding_material or not technician_welding_measurements):
            return jsonify({'error': 'Welding type, material, and measurements are required'}), 400
        if technician_option == 'other' and not technician_other_details:
            return jsonify({'error': 'Other details are required'}), 400

    stage_map = {
        'eco_solvent': 'printing',
        'dye_sublimation': 'printing',
        'paper_print': 'printing',
        'cmt': 'cmt',
        'technician': 'technician'
    }

    next_stage = stage_map.get(process_type)
    if not next_stage:
        return jsonify({'error': 'Invalid process type'}), 400

    job.process_type = process_type
    if process_type == 'eco_solvent' and eco_option in ['design_only', 'print_only', 'design_and_print']:
        job.eco_work_option = eco_option
    if process_type == 'dye_sublimation' and dye_option in ['print_only', 'press_only', 'print_and_press']:
        job.dye_work_option = dye_option
        job.dye_substage = 'press' if dye_option == 'press_only' else 'print'
    if process_type == 'paper_print' and paper_option in ['paper_books', 'paper_receipts', 'paper_tickets', 'paper_other']:
        job.paper_work_option = paper_option
    if process_type == 'technician' and technician_option in ['package', 'weld', 'install', 'other']:
        job.technician_work_option = technician_option
        job.technician_welding_type = technician_welding_type
        job.technician_welding_material = technician_welding_material
        job.technician_welding_measurements = technician_welding_measurements
        job.technician_other_details = technician_other_details
    if routing_note:
        job.supervisor_note = routing_note
    if required_materials:
        job.required_materials = required_materials
    if admin_note_update:
        job.admin_note = admin_note_update
    job.current_stage = next_stage
    job.status = next_stage
    db.session.commit()

    notify_department(
        next_stage,
        f'Job {job.job_number} routed to your department.',
        job_id=job.id,
        notification_type='routed'
    )
    db.session.commit()

    return jsonify({'success': True, 'next_stage': next_stage})


@production_supervisor_bp.route('/create_technician_task', methods=['POST'])
@login_required
def create_technician_task():
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    data = request.get_json() or {}
    task_title = (data.get('task_title') or '').strip()
    task_details = (data.get('task_details') or '').strip()
    due_date_raw = (data.get('due_date') or '').strip()
    routing_note = (data.get('routing_note') or '').strip()
    required_materials = (data.get('required_materials') or '').strip()
    technician_option = (data.get('technician_option') or '').strip()
    technician_welding_type = (data.get('technician_welding_type') or '').strip()
    technician_welding_material = (data.get('technician_welding_material') or '').strip()
    technician_welding_measurements = (data.get('technician_welding_measurements') or '').strip()
    technician_other_details = (data.get('technician_other_details') or '').strip()

    if not task_title:
        return jsonify({'error': 'Task title is required'}), 400
    if technician_option not in ['package', 'weld', 'install', 'other']:
        return jsonify({'error': 'Technician work option is required'}), 400
    if technician_option == 'weld' and (not technician_welding_type or not technician_welding_material or not technician_welding_measurements):
        return jsonify({'error': 'Welding type, material, and measurements are required'}), 400
    if technician_option == 'other' and not technician_other_details:
        return jsonify({'error': 'Other technician details are required'}), 400

    due_date = None
    if due_date_raw:
        try:
            due_date = datetime.strptime(due_date_raw, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'error': 'Invalid due date format'}), 400

    job = JobCard(
        job_number=generate_job_number(),
        company_name='Internal Task',
        contact_person=current_user.username,
        order_date=datetime.utcnow().date(),
        due_date=due_date,
        product_name=task_title,
        product_description=task_details,
        admin_note='Standalone technician task created by supervisor',
        product_quantity=1,
        payment_status='pending',
        process_type='technician',
        status='technician',
        current_stage='technician',
        supervisor_note=routing_note or task_details,
        required_materials=required_materials,
        technician_work_option=technician_option,
        technician_welding_type=technician_welding_type,
        technician_welding_material=technician_welding_material,
        technician_welding_measurements=technician_welding_measurements,
        technician_other_details=technician_other_details,
        created_by=current_user.id
    )
    db.session.add(job)
    db.session.commit()

    notify_department(
        'technician',
        f'New standalone technician task: {job.job_number} - {task_title}',
        job_id=job.id,
        notification_type='new_job'
    )
    db.session.commit()
    return jsonify({'success': True, 'job_id': job.id, 'job_number': job.job_number})


@production_supervisor_bp.route('/approve_dispatch_review/<int:job_id>', methods=['POST'])
@login_required
def approve_dispatch_review(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor' or job.status != 'dispatch_review':
        return jsonify({'error': 'Job not in dispatch review queue'}), 400

    job.current_stage = 'completed'
    job.status = 'completed'
    job.completed_at = datetime.utcnow()
    db.session.commit()

    notify_department(
        'admin',
        f'Job {job.job_number} approved by supervisor and completed.',
        job_id=job.id,
        notification_type='routed'
    )
    db.session.commit()
    return jsonify({'success': True})


@production_supervisor_bp.route('/return_dispatch_review/<int:job_id>', methods=['POST'])
@login_required
def return_dispatch_review(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor' or job.status != 'dispatch_review':
        return jsonify({'error': 'Job not in dispatch review queue'}), 400

    data = request.get_json() or {}
    return_to_stage = (data.get('return_to_stage') or '').strip()
    reason = (data.get('reason') or '').strip()
    allowed = {'printing', 'cmt', 'technician', 'admin'}
    if return_to_stage not in allowed:
        return jsonify({'error': 'Return stage is required'}), 400
    if not reason:
        return jsonify({'error': 'Return reason is required'}), 400

    job.status = 'returned'
    job.current_stage = return_to_stage
    job.return_to_stage = return_to_stage
    job.return_reason = reason
    job.returned_at = datetime.utcnow()
    job.return_acknowledged = False
    job.return_acknowledged_at = None
    db.session.commit()

    notify_department(
        return_to_stage,
        f'Job {job.job_number} returned by supervisor dispatch review: {reason}',
        job_id=job.id,
        notification_type='returned'
    )
    notify_department(
        'admin',
        f'Job {job.job_number} returned to {return_to_stage.replace("_", " ")} during dispatch review.',
        job_id=job.id,
        notification_type='returned'
    )
    db.session.commit()
    return jsonify({'success': True})

@production_supervisor_bp.route('/weekly_report', methods=['POST'])
@login_required
def weekly_report():
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    data = request.get_json() or {}
    week_start = data.get('week_start')
    week_end = data.get('week_end')
    summary = (data.get('summary') or '').strip()
    blockers = (data.get('blockers') or '').strip()
    materials_issues = (data.get('materials_issues') or '').strip()
    needs = (data.get('needs') or '').strip()
    signature = (data.get('signature') or '').strip()

    if not week_start or not week_end or not signature:
        return jsonify({'error': 'Week start, week end and signature are required'}), 400

    try:
        ws = datetime.strptime(week_start, '%Y-%m-%d').date()
        we = datetime.strptime(week_end, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Invalid date format'}), 400

    report = SupervisorWeeklyReport(
        created_by=current_user.id,
        week_start=ws,
        week_end=we,
        summary=summary,
        blockers=blockers,
        materials_issues=materials_issues,
        needs=needs,
        signature=signature
    )
    db.session.add(report)
    db.session.commit()

    db.session.commit()

    return jsonify({'success': True})

@production_supervisor_bp.route('/message_admin', methods=['POST'])
@login_required
def message_admin():
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    data = request.get_json() or {}
    message = (data.get('message') or '').strip()
    if not message:
        return jsonify({'error': 'Message is required'}), 400

    db.session.commit()
    return jsonify({'success': True})

@production_supervisor_bp.route('/update_specs/<int:job_id>', methods=['POST'])
@login_required
def update_specs(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor':
        return jsonify({'error': 'Job not in routing queue'}), 400

    data = request.get_json() or {}
    pixelated = bool(data.get('pixelated', False))
    pixelation_note = (data.get('pixelation_note') or '').strip()

    job.specs_checked = True
    job.specs_checked_at = datetime.utcnow()
    if pixelated:
        job.pixelation_issues = pixelation_note or 'Pixelation detected'
    else:
        if pixelation_note:
            job.pixelation_issues = pixelation_note
        else:
            job.pixelation_issues = None
    db.session.commit()
    return jsonify({'success': True})

@production_supervisor_bp.route('/confirm_materials/<int:job_id>', methods=['POST'])
@login_required
def confirm_materials(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor':
        return jsonify({'error': 'Job not in routing queue'}), 400

    job.materials_confirmed = True
    job.materials_confirmed_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'success': True})

@production_supervisor_bp.route('/set_priority/<int:job_id>', methods=['POST'])
@login_required
def set_priority(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor':
        return jsonify({'error': 'Job not in routing queue'}), 400

    data = request.get_json() or {}
    level = (data.get('priority_level') or '').strip()
    if level not in ['normal', 'due_soon', 'overdue']:
        return jsonify({'error': 'Invalid priority level'}), 400

    job.priority_level = level
    db.session.commit()
    return jsonify({'success': True})

@production_supervisor_bp.route('/coordinate/<int:job_id>', methods=['POST'])
@login_required
def coordinate(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor':
        return jsonify({'error': 'Job not in routing queue'}), 400

    data = request.get_json() or {}
    dept = (data.get('department') or '').strip()
    note = (data.get('note') or '').strip()
    if not dept or not note:
        return jsonify({'error': 'Department and note are required'}), 400

    job.coordination_department = dept
    job.coordination_note = note
    db.session.commit()

    notify_department(
        dept,
        f'Coordination note for Job {job.job_number}: {note}',
        job_id=job.id,
        notification_type='coordination_note'
    )
    db.session.commit()
    return jsonify({'success': True})

@production_supervisor_bp.route('/ack_return/<int:job_id>', methods=['POST'])
@login_required
def ack_return(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.status != 'returned':
        return jsonify({'error': 'Job is not marked as returned'}), 400

    job.return_acknowledged = True
    job.return_acknowledged_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'success': True})

@production_supervisor_bp.route('/report_blocker/<int:job_id>', methods=['POST'])
@login_required
def report_blocker(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor':
        return jsonify({'error': 'Job not in routing queue'}), 400

    data = request.get_json() or {}
    note = (data.get('note') or '').strip()
    if not note:
        return jsonify({'error': 'Blocker note is required'}), 400

    job.blocker_note = note
    job.blocker_reported_at = datetime.utcnow()
    db.session.commit()

    db.session.commit()
    return jsonify({'success': True})

@production_supervisor_bp.route('/update_admin_note/<int:job_id>', methods=['POST'])
@login_required
def update_admin_note(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor':
        return jsonify({'error': 'Job not in routing queue'}), 400

    data = request.get_json() or {}
    admin_note = (data.get('admin_note') or '').strip()
    if not admin_note:
        return jsonify({'error': 'Admin note is required'}), 400

    job.admin_note = admin_note
    db.session.commit()
    return jsonify({'success': True})

@production_supervisor_bp.route('/job_details/<int:job_id>', methods=['GET'])
@login_required
def job_details(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor':
        return jsonify({'error': 'Job not in routing queue'}), 400

    data = {
        'job_number': job.job_number,
        'company_name': job.company_name,
        'contact_person': job.contact_person,
        'telephone': job.telephone,
        'email': job.email,
        'order_date': job.order_date.strftime('%Y-%m-%d') if job.order_date else None,
        'due_date': job.due_date.strftime('%Y-%m-%d') if job.due_date else None,
        'po_number': job.po_number,
        'product_name': job.product_name,
        'product_code': job.product_code,
        'product_material': job.product_material,
        'product_dimensions': job.product_dimensions,
        'product_description': job.product_description,
        'product_quantity': job.product_quantity,
        'payment_status': job.payment_status,
        'process_type': job.process_type,
        'admin_note': job.admin_note,
        'supervisor_note': job.supervisor_note,
        'required_materials': job.required_materials,
        'pixelation_issues': job.pixelation_issues,
        'client_design_url': url_for('static', filename=f"uploads/{job.client_design_path}") if job.client_design_path else None,
        'supervisor_design_url': url_for('static', filename=f"uploads/{job.supervisor_design_path}") if job.supervisor_design_path else None
    }

    return jsonify(data)

@production_supervisor_bp.route('/add_design/<int:job_id>', methods=['POST'])
@login_required
def add_design(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    if job.current_stage != 'production_supervisor':
        return jsonify({'error': 'Job not in routing queue'}), 400

    file = request.files.get('design_file')
    if not file or not file.filename:
        return jsonify({'error': 'Design file is required'}), 400

    filename = secure_filename(file.filename)
    if not filename:
        return jsonify({'error': 'Invalid filename'}), 400
    allowed = {'.jpg', '.jpeg', '.png', '.pdf', '.ai', '.psd'}
    ext = os.path.splitext(filename)[1].lower()
    if ext not in allowed:
        return jsonify({'error': 'Invalid file type'}), 400

    design_filename = f"supervisor_{job.job_number}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
    filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], design_filename)
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    file.save(filepath)

    job.supervisor_design_path = design_filename
    db.session.commit()

    return jsonify({
        'success': True,
        'design_url': url_for('static', filename=f"uploads/{design_filename}")
    })

@production_supervisor_bp.route('/forward_report_to_admin/<int:report_id>', methods=['POST'])
@login_required
def forward_report_to_admin(report_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    report = DepartmentWeeklyReport.query.get_or_404(report_id)
    
    report.forwarded_to_admin = True
    report.forwarded_at = datetime.utcnow()
    db.session.commit()

    db.session.commit()

    return jsonify({'success': True, 'message': 'Report forwarded to admin.'})

@production_supervisor_bp.route('/reschedule/<int:job_id>', methods=['POST'])
@login_required
def reschedule(job_id):
    if current_user.department != 'production_supervisor':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    data = request.get_json() or {}
    new_due_date = data.get('new_due_date')
    reason = (data.get('reason') or '').strip()

    if not new_due_date:
        return jsonify({'error': 'New due date is required'}), 400

    try:
        from datetime import datetime
        parsed_date = datetime.strptime(new_due_date, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Invalid date format'}), 400

    job.due_date = parsed_date
    if job.admin_stage:
        job.admin_stage.due_date = parsed_date
    db.session.commit()

    message = f'Job {job.job_number} deadline rescheduled to {parsed_date.strftime("%d/%m/%Y")}.'
    if reason:
        message += f' Reason: {reason}'

    notify_department('admin', message, job_id=job.id, notification_type='deadline_changed')
    db.session.commit()

    return jsonify({'success': True})
