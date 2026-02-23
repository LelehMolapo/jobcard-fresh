from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app.models import db, DepartmentWeeklyReport
from app.utils import notify_department, get_department_kpis
from datetime import datetime

reports_bp = Blueprint('reports', __name__)

@reports_bp.route('/submit_department_report', methods=['POST'])
@login_required
def submit_department_report():
    if current_user.department in ['admin']:
        return jsonify({'error': 'This function is not available for your department.'}), 403

    data = request.get_json() or {}
    week_start = data.get('week_start')
    week_end = data.get('week_end')
    summary = (data.get('summary') or '').strip()
    blockers = (data.get('blockers') or '').strip()
    needs = (data.get('needs') or '').strip()
    signature = (data.get('signature') or '').strip()

    if not all([week_start, week_end, signature]):
        return jsonify({'error': 'Week start, week end, and signature are required'}), 400

    try:
        ws = datetime.strptime(week_start, '%Y-%m-%d').date()
        we = datetime.strptime(week_end, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Invalid date format'}), 400

    report = DepartmentWeeklyReport(
        created_by=current_user.id,
        department=current_user.department,
        week_start=ws,
        week_end=we,
        summary=summary,
        blockers=blockers,
        needs=needs,
        signature=signature
    )
    db.session.add(report)
    db.session.commit()

    notify_department(
        'production_supervisor',
        f'A new weekly report from {current_user.department.replace("_", " ")} was submitted.',
        notification_type='dept_weekly_report'
    )
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Report submitted to supervisor successfully.',
        'submitted_by': current_user.username,
        'submitted_at': report.created_at.strftime('%Y-%m-%d %H:%M')
    })

@reports_bp.route('/api/department_kpis', methods=['GET'])
@login_required
def department_kpis():
    requested = (request.args.get('department') or current_user.department).strip()
    include_all = (request.args.get('include_all') or '').strip() in ['1', 'true', 'yes']

    if include_all and current_user.department in ['production_supervisor', 'admin']:
        departments = ['printing', 'cmt', 'technician']
        return jsonify({
            'success': True,
            'by_department': {d: get_department_kpis(d) for d in departments},
            'self': get_department_kpis(requested)
        })

    allowed = ['admin', 'production_supervisor']
    if requested != current_user.department and current_user.department not in allowed:
        return jsonify({'error': 'Unauthorized'}), 403

    return jsonify({'success': True, 'kpi': get_department_kpis(requested)})
