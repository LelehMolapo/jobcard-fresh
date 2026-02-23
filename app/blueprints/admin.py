from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for, current_app, make_response, send_file
from flask_login import login_required, current_user
from app.models import db, JobCard, AdminStage, Comment, SupervisorWeeklyReport, DepartmentWeeklyReport
from datetime import datetime, timedelta, date, time
from app.forms import JobCardForm
from app.utils import get_due_date_status, get_dashboard_route, get_notifications_for_user, get_total_unread_count, notify_department
from werkzeug.utils import secure_filename
import os
import csv
from io import BytesIO, StringIO
from app.models import User
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors

admin_bp = Blueprint('admin', __name__)

def is_working_hours():
    """Check if current time is within working hours (08:00-13:00 and 14:00-17:00)"""
    now = datetime.now().time()
    # Allowed morning session: 08:00 to 13:00
    if time(8, 0) <= now < time(13, 0):
        return True
    # Allowed afternoon session: 14:00 to 17:00
    if time(14, 0) <= now < time(17, 0):
        return True
    return False

@admin_bp.route('/dashboard')
@login_required
def dashboard():
    if current_user.department != 'admin':
        return redirect(url_for(get_dashboard_route(current_user.department)))
    
    # Get all pending jobs (exclude completed/deleted)
    pending_jobs = JobCard.query.filter(
        JobCard.status.notin_(['completed', 'deleted'])
    ).all()
    completed_jobs = JobCard.query.filter_by(status='completed').all()
    
    # Get all jobs for the admin list
    all_jobs = JobCard.query.order_by(JobCard.created_at.desc()).all()
    
    # Get all jobs for statistics
    total_jobs = JobCard.query.count()
    active_jobs = JobCard.query.filter(JobCard.status != 'completed').count()
    completed_jobs_count = len(completed_jobs)
    
    # Returned jobs from Dispatch (or other returns)
    returned_jobs = JobCard.query.filter(
        JobCard.status == 'returned'
    ).order_by(JobCard.returned_at.desc()).all()
    returned_jobs_count = len(returned_jobs)
    
    # Calculate status colors and additional metrics
    jobs_with_status = []
    due_today_count = 0
    overdue_count = 0
    
    today = date.today()
    
    for job in pending_jobs:
        status_color = get_due_date_status(job.due_date)
        jobs_with_status.append({
            'job': job,
            'status_color': status_color
        })
        
        # Count due today and overdue based on actual dates
        if job.due_date:
            if job.due_date == today:
                due_today_count += 1
            elif job.due_date < today:
                overdue_count += 1
    
    # Build recent activities (job created + returned events)
    activities = []
    recent_jobs = JobCard.query.order_by(JobCard.created_at.desc()).limit(5).all()
    for job in recent_jobs:
        activities.append({
            'type': 'job_created',
            'message': f'New job created - {job.job_number}',
            'time': job.created_at.strftime('%d/%m/%y %H:%M'),
            'job_id': job.id
        })

    # Add returned job events
    for job in returned_jobs[:5]:
        activities.append({
            'type': 'job_returned',
            'message': f'Job returned - {job.job_number}: {job.return_reason or ""}',
            'time': job.returned_at.strftime('%d/%m/%y %H:%M') if job.returned_at else '',
            'job_id': job.id
        })

    # Sort activities newest first
    activities = sorted(activities, key=lambda x: x.get('time',''), reverse=True)
    
    # Get notifications from admin
    notifs = get_notifications_for_user(current_user.id)
    unread_count = get_total_unread_count(current_user.id)
    
    # Admin analytics
    recent_weekly_reports = SupervisorWeeklyReport.query.order_by(SupervisorWeeklyReport.created_at.desc()).limit(6).all()
    department_reports = DepartmentWeeklyReport.query.order_by(DepartmentWeeklyReport.created_at.desc()).limit(10).all()
    
    # Department stats for overview
    dept_stats = {
        'printing': JobCard.query.filter_by(current_stage='printing').count(),
        'cmt': JobCard.query.filter_by(current_stage='cmt').count(),
        'technician': JobCard.query.filter_by(current_stage='technician').count()
    }

    # Check if submission to supervisor is allowed right now
    can_submit_to_supervisor = is_working_hours()

    deleted_jobs = JobCard.query.filter_by(status='deleted').order_by(JobCard.updated_at.desc()).all()

    return render_template('admin/dashboard.html', 
                         pending_jobs=jobs_with_status,
                         completed_jobs=completed_jobs,
                         total_jobs=total_jobs,
                         active_jobs=active_jobs,
                         completed_jobs_count=completed_jobs_count,
                         due_today_count=due_today_count,
                         overdue_count=overdue_count,
                         returned_jobs_count=returned_jobs_count,
                         returned_jobs=returned_jobs,
                         all_jobs=all_jobs,
                         can_submit_to_supervisor=can_submit_to_supervisor,
                         recent_weekly_reports=recent_weekly_reports,
                         department_reports=department_reports,
                         dept_stats=dept_stats,
                         activities=activities,
                         notifications=notifs,
                         unread_count=unread_count,
                         deleted_jobs=deleted_jobs)


@admin_bp.route('/api/returned_jobs')
@login_required
def api_returned_jobs():
    if current_user.department != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403

    returned = JobCard.query.filter(JobCard.status == 'returned').order_by(JobCard.returned_at.desc()).all()
    results = []
    for job in returned:
        results.append({
            'id': job.id,
            'job_number': job.job_number,
            'company_name': job.company_name,
            'returned_to_stage': job.return_to_stage,
            'rejection_reason': job.return_reason,
            'approval_date': job.returned_at.strftime('%d/%m/%y %H:%M') if job.returned_at else ''
        })
    return jsonify(results)


@admin_bp.route('/api/all_jobs')
@login_required
def api_all_jobs():
    if current_user.department not in ['admin', 'production_supervisor']:
        return jsonify({'error': 'Unauthorized'}), 403

    q = request.args.get('q', '').strip()
    filter_key = (request.args.get('filter') or '').strip().lower()
    today = date.today()

    query = JobCard.query

    if filter_key == 'pending':
        query = query.filter(JobCard.status.notin_(['completed', 'deleted']))
    elif filter_key == 'completed':
        query = query.filter(JobCard.status == 'completed')
    elif filter_key == 'due_today':
        query = query.filter(JobCard.due_date == today, JobCard.status != 'deleted')
    elif filter_key == 'overdue':
        query = query.filter(JobCard.due_date < today, JobCard.status.notin_(['completed', 'deleted']))
    elif filter_key == 'all':
        query = query.filter(JobCard.status != 'deleted')
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(
            JobCard.job_number.ilike(like),
            JobCard.company_name.ilike(like),
            JobCard.contact_person.ilike(like),
            JobCard.product_name.ilike(like)
        ))

    jobs = query.order_by(JobCard.created_at.desc()).limit(200).all()
    results = []
    for job in jobs:
        results.append({
            'id': job.id,
            'job_number': job.job_number,
            'company_name': job.company_name,
            'contact_person': job.contact_person,
            'product_name': job.product_name,
            'current_stage': job.current_stage,
            'status': job.status,
            'due_date': job.due_date.strftime('%d/%m/%y') if job.due_date else ''
        })

    return jsonify(results)

@admin_bp.route('/job_details/<int:job_id>')
@login_required
def job_details(job_id):
    if current_user.department != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    return jsonify({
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
        'status': job.status,
        'current_stage': job.current_stage,
        'admin_note': job.admin_note,
        'supervisor_note': job.supervisor_note,
        'required_materials': job.required_materials,
        'return_reason': job.return_reason,
        'client_design_url': url_for('static', filename=f"uploads/{job.client_design_path}") if job.client_design_path else None,
        'supervisor_design_url': url_for('static', filename=f"uploads/{job.supervisor_design_path}") if job.supervisor_design_path else None
    })

@admin_bp.route('/create_job', methods=['GET', 'POST'])
@login_required
def create_job():
    if current_user.department != 'admin':
        return redirect(url_for(get_dashboard_route(current_user.department)))
    
    form = JobCardForm()
    if form.validate_on_submit():
        from app.utils import generate_job_number
        
        # Generate job number
        job_num = generate_job_number()
        
        # Handle client design upload
        client_design_filename = None
        if form.client_design.data:
            filename = secure_filename(form.client_design.data.filename)
            if filename:
                client_design_filename = f"client_{job_num}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
                filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], client_design_filename)
                
                # Create directory if it doesn't exist
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                
                form.client_design.data.save(filepath)
        
        job = JobCard(
            job_number=job_num,
            company_name=form.company_name.data,
            contact_person=form.contact_person.data,
            telephone=form.telephone.data,
            email=form.email.data,
            order_date=form.order_date.data,
            due_date=form.due_date.data,
            po_number=form.po_number.data,
            product_name=form.product_name.data,
            product_code=form.product_code.data,
            product_material=form.product_material.data,
            product_dimensions=form.product_dimensions.data,
            product_description=form.product_description.data,
            admin_note=form.admin_note.data,
            product_quantity=form.product_quantity.data,
            payment_status=form.payment_status.data,
            process_type=form.process_type.data,
            client_design_path=client_design_filename,
            created_by=current_user.id,
            current_stage='admin'
        )
        
        db.session.add(job)
        db.session.flush()  # Get the job ID
        
        # Create admin stage (but don't complete it automatically)
        admin_stage = AdminStage(
            job_card_id=job.id,
            order_date=form.order_date.data,
            due_date=form.due_date.data,
            po_rcp=form.po_number.data,
            signature=current_user.username,
            admin_date=datetime.now().date(),
            admin_time=datetime.now().time()
        )
        
        db.session.add(admin_stage)
        
        # Keep job in admin stage initially
        job.current_stage = 'admin'
        job.status = 'created'
        
        db.session.commit()

        # Notify Production Supervisor that a job is ready
        notify_department(
            'production_supervisor',
            f'New job {job.job_number} ready for routing.',
            job_id=job.id,
            notification_type='new_job'
        )
        db.session.commit()
        
        flash(f'Job card {job_num} created successfully!', 'success')
        return redirect(url_for('admin.dashboard'))
    else:
        # If POST and not valid, show field errors to the user
        if request.method == 'POST':
            for field, errors in form.errors.items():
                for err in errors:
                    flash(f"{getattr(form, field).label.text}: {err}", 'danger')
    
    return render_template('admin/create_job.html', form=form)

@admin_bp.route('/export_data')
@login_required
def export_data():
    if current_user.department != 'admin':
        return redirect(url_for(get_dashboard_route(current_user.department)))
    
    # Use StringIO for csv writer which works with strings
    output = StringIO()
    writer = csv.writer(output)

    # Write header
    writer.writerow(['Job Number', 'Company', 'Contact', 'Product', 'Status', 'Due Date', 'Created Date'])
    
    # Write job data
    jobs = JobCard.query.all()
    for job in jobs:
        row = [
            job.job_number or '',
            job.company_name or '',
            job.contact_person or '',
            job.product_name or '',
            job.status or '',
            job.due_date.strftime('%d/%m/%y') if job.due_date else '',
            job.created_at.strftime('%d/%m/%y') if job.created_at else ''
        ]
        writer.writerow(row)
    
    # Create response
    response = make_response(output.getvalue().encode('utf-8'))
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=job_cards_{datetime.now().strftime("%d%m%y")}.csv'
    
    return response

@admin_bp.route('/reports')
@login_required
def reports():
    if current_user.department != 'admin':
        return redirect(url_for(get_dashboard_route(current_user.department)))
    notifs = get_notifications_for_user(current_user.id)
    unread_count = get_total_unread_count(current_user.id)
    return render_template('admin/reports.html', notifications=notifs, unread_count=unread_count)


@admin_bp.route('/view_jobs')
@login_required
def view_jobs():
    if current_user.department != 'admin':
        return redirect(url_for(get_dashboard_route(current_user.department)))

    initial_filter = (request.args.get('filter') or 'all').strip().lower()
    if initial_filter not in {'all', 'pending', 'completed', 'due_today', 'overdue'}:
        initial_filter = 'all'

    notifs = get_notifications_for_user(current_user.id)
    unread_count = get_total_unread_count(current_user.id)
    return render_template(
        'admin/view_jobs.html',
        initial_filter=initial_filter,
        notifications=notifs,
        unread_count=unread_count
    )

def _reports_summary_payload():
    today = date.today()
    total_jobs = JobCard.query.count()
    completed_jobs = JobCard.query.filter_by(status='completed').count()
    returned_jobs = JobCard.query.filter_by(status='returned').count()
    active_jobs = JobCard.query.filter(JobCard.status != 'completed').count()
    due_today = JobCard.query.filter(JobCard.due_date == today).count()
    overdue = JobCard.query.filter(JobCard.due_date < today, JobCard.status != 'completed').count()

    stage_counts = db.session.query(JobCard.current_stage, db.func.count(JobCard.id)).group_by(JobCard.current_stage).all()
    by_stage = {stage or 'unknown': count for stage, count in stage_counts}

    months = []
    now = datetime.utcnow()
    y = now.year
    m = now.month
    for i in range(5, -1, -1):
        mm = m - i
        yy = y
        while mm <= 0:
            mm += 12
            yy -= 1
        months.append(f"{yy:04d}-{mm:02d}")

    completed_by_month = {m: 0 for m in months}
    rows = db.session.query(db.func.strftime('%Y-%m', JobCard.completed_at), db.func.count(JobCard.id)) \
        .filter(JobCard.completed_at.isnot(None)) \
        .group_by(db.func.strftime('%Y-%m', JobCard.completed_at)).all()
    for month, count in rows:
        if month in completed_by_month:
            completed_by_month[month] = count

    return {
        'totals': {
            'total': total_jobs,
            'active': active_jobs,
            'completed': completed_jobs,
            'returned': returned_jobs,
            'due_today': due_today,
            'overdue': overdue
        },
        'by_stage': by_stage,
        'completed_by_month': completed_by_month
    }

@admin_bp.route('/settings')
@login_required
def settings():
    if current_user.department != 'admin':
        return redirect(url_for(get_dashboard_route(current_user.department)))
    
    return render_template('admin/settings.html')

@admin_bp.route('/api/dashboard_stats')
@login_required
def dashboard_stats():
    """API endpoint for real-time dashboard statistics"""
    if current_user.department != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    
    from datetime import date
    today = date.today()
    
    # Get statistics
    pending_jobs = JobCard.query.filter_by(current_stage='admin').count()
    completed_jobs = JobCard.query.filter_by(status='completed').count()
    due_today = JobCard.query.filter_by(due_date=today).count()
    overdue = JobCard.query.filter(JobCard.due_date < today).count()
    
    # Get recent activity (last 10 activities)
    recent_jobs = JobCard.query.order_by(JobCard.created_at.desc()).limit(5).all()
    activities = []
    for job in recent_jobs:
        activities.append({
            'type': 'job_created',
            'message': f'New job created - {job.job_number}',
            'time': job.created_at.strftime('%d/%m/%y %H:%M'),
            'job_id': job.id
        })

    # Include returned jobs events (Dispatch returns)
    returned_jobs = JobCard.query.filter(JobCard.status == 'returned').order_by(JobCard.returned_at.desc()).limit(5).all()
    for job in returned_jobs:
        activities.append({
            'type': 'job_returned',
            'message': f'Job returned - {job.job_number}: {job.return_reason or ""}',
            'time': job.returned_at.strftime('%d/%m/%y %H:%M') if job.returned_at else '',
            'job_id': job.id
        })
    
    return jsonify({
        'pending_jobs': pending_jobs,
        'completed_jobs': completed_jobs,
        'due_today': due_today,
        'overdue': overdue,
        'activities': activities
    })


@admin_bp.route('/api/reports_summary')
@login_required
def reports_summary():
    if current_user.department != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    return jsonify(_reports_summary_payload())

@admin_bp.route('/reports.pdf')
@login_required
def reports_pdf():
    if current_user.department != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403

    payload = _reports_summary_payload()
    totals = payload['totals']
    by_stage = payload['by_stage']
    completed_by_month = payload['completed_by_month']

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    pdf.setFillColor(colors.HexColor("#4db8ff"))
    pdf.rect(0, height - 70, width, 70, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(40, height - 40, "Admin Reports Summary")
    pdf.setFont("Helvetica", 10)
    pdf.drawString(40, height - 58, f"Generated: {datetime.utcnow().strftime('%d/%m/%Y %H:%M UTC')}")

    y = height - 90
    pdf.setFillColor(colors.black)
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "Key Metrics")
    y -= 16
    pdf.setFont("Helvetica", 10)
    metrics = [
        ("Total Jobs", totals.get('total', 0)),
        ("Active Jobs", totals.get('active', 0)),
        ("Completed Jobs", totals.get('completed', 0)),
        ("Returned Jobs", totals.get('returned', 0)),
        ("Due Today", totals.get('due_today', 0)),
        ("Overdue", totals.get('overdue', 0))
    ]
    for label, value in metrics:
        pdf.drawString(40, y, f"{label}: {value}")
        y -= 12

    y -= 8
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "Jobs By Stage")
    y -= 14
    pdf.setFont("Helvetica", 10)
    if not by_stage:
        pdf.drawString(40, y, "No stage data available.")
        y -= 12
    else:
        for stage, count in by_stage.items():
            if y < 90:
                pdf.showPage()
                y = height - 60
                pdf.setFont("Helvetica", 10)
            pdf.drawString(40, y, f"{(stage or 'unknown').replace('_',' ')}: {count}")
            y -= 12

    y -= 8
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "Completion Trend (Last 6 Months)")
    y -= 14
    pdf.setFont("Helvetica", 10)
    for month, count in completed_by_month.items():
        if y < 90:
            pdf.showPage()
            y = height - 60
            pdf.setFont("Helvetica", 10)
        pdf.drawString(40, y, f"{month}: {count}")
        y -= 12

    pdf.showPage()
    pdf.save()
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name="admin_reports_summary.pdf", mimetype="application/pdf")

@admin_bp.route('/complete_admin/<int:job_id>', methods=['POST'])
@login_required
def complete_admin(job_id):
    if current_user.department != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    
    if not is_working_hours():
        return jsonify({'error': 'Submission to supervisor is restricted during break (13:00-14:00) and off-hours (17:00-08:00).'}), 403

    try:
        job = JobCard.query.get_or_404(job_id)
        admin_stage = AdminStage.query.filter_by(job_card_id=job_id).first()
        
        if admin_stage:
            admin_stage.completed = True
            admin_stage.completed_at = datetime.now()
            
            # Move to Production Supervisor for routing
            job.current_stage = 'production_supervisor'
            job.status = 'production_supervisor'

            notify_department(
                'production_supervisor',
                f'Job {job.job_number} ready for routing.',
                job_id=job.id,
                notification_type='routed'
            )
            
            db.session.commit()
            return jsonify({'success': True, 'message': f'Job {job.job_number} successfully submitted to Production Supervisor!'})
        else:
            return jsonify({'error': 'Admin stage not found'}), 404
            
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@admin_bp.route('/edit_job/<int:job_id>', methods=['GET', 'POST'])
@login_required
def edit_job(job_id):
    if current_user.department != 'admin':
        return redirect(url_for('admin.dashboard'))
    
    job = JobCard.query.get_or_404(job_id)
    form = JobCardForm(obj=job)
    form.submit.label.text = 'Update Job Card'
    
    if form.validate_on_submit():
        form.populate_obj(job)
        
        if form.client_design.data:
            filename = secure_filename(form.client_design.data.filename)
            if filename:
                client_design_filename = f"client_{job.job_number}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
                filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], client_design_filename)
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                form.client_design.data.save(filepath)
                job.client_design_path = client_design_filename
        
        db.session.commit()
        flash(f'Job {job.job_number} updated successfully.', 'success')
        return redirect(url_for('admin.dashboard'))
        
    return render_template('admin/edit_job.html', form=form, job=job)

@admin_bp.route('/delete_job/<int:job_id>', methods=['POST'])
@login_required
def delete_job(job_id):
    if current_user.department != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403

    job = JobCard.query.get_or_404(job_id)
    data = request.get_json() or {}
    reason = (data.get('reason') or '').strip()
    supervisor_username = (data.get('supervisor_username') or '').strip()
    supervisor_password = data.get('supervisor_password') or ''

    if not reason:
        return jsonify({'error': 'Deletion reason is required'}), 400

    if not supervisor_username or not supervisor_password:
        return jsonify({'error': 'Production supervisor confirmation is required'}), 400

    supervisor = User.query.filter_by(username=supervisor_username, department='production_supervisor').first()
    if not supervisor or not supervisor.check_password(supervisor_password):
        return jsonify({'error': 'Invalid production supervisor credentials'}), 403

    job.status = 'deleted'
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
    prefix = f"[DELETED {timestamp}] By: {current_user.username}. Confirmed by supervisor: {supervisor.username}. Reason: {reason}"
    job.admin_note = f"{prefix} {job.admin_note or ''}".strip()

    db.session.commit()
    return jsonify({'success': True})
