from flask import Blueprint, render_template, request, jsonify, redirect, url_for, current_app
from flask_login import login_required, current_user
from app.models import db, DepartmentMessage, Notification, User
from datetime import datetime
from werkzeug.utils import secure_filename
import os
from app.utils import get_dashboard_route

communication_bp = Blueprint('communication', __name__)


@communication_bp.route('/')
@login_required
def chat():
    # Mark existing department message notifications as read on open
    Notification.query.filter_by(
        user_id=current_user.id,
        notification_type='dept_message',
        is_read=False
    ).update({'is_read': True}, synchronize_session=False)
    db.session.commit()

    messages = DepartmentMessage.query.order_by(DepartmentMessage.created_at.asc()).limit(200).all()
    back_url = url_for(get_dashboard_route(current_user.department))
    return render_template('communication/chat.html', messages=messages, back_url=back_url)


@communication_bp.route('/send', methods=['POST'])
@login_required
def send_message():
    data = request.get_json(silent=True) or request.form
    message = (data.get('message') or '').strip()
    upload = request.files.get('attachment')

    if not message and not upload:
        return jsonify({'error': 'Message or attachment is required'}), 400

    attachment_path = None
    attachment_name = None
    attachment_type = None
    if upload and getattr(upload, 'filename', ''):
        filename = secure_filename(upload.filename)
        if not filename:
            return jsonify({'error': 'Invalid attachment filename'}), 400
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
        allowed = {'pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt', 'csv'}
        if ext not in allowed:
            return jsonify({'error': 'Unsupported attachment type'}), 400
        upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'communications')
        os.makedirs(upload_dir, exist_ok=True)
        stamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        safe_name = f"chat_{current_user.id}_{stamp}_{filename}"
        filepath = os.path.join(upload_dir, safe_name)
        upload.save(filepath)
        attachment_path = f"communications/{safe_name}"
        attachment_name = filename
        attachment_type = upload.mimetype or ext

    msg = DepartmentMessage(
        sender_id=current_user.id,
        sender_department=current_user.department,
        message=message or '(attachment)',
        attachment_path=attachment_path,
        attachment_name=attachment_name,
        attachment_type=attachment_type
    )
    db.session.add(msg)
    db.session.flush()

    # Notify all users except sender
    recipients = User.query.filter(User.id != current_user.id).all()
    preview = message if len(message) <= 120 else message[:120] + '...'
    for user in recipients:
        notif = Notification(
            user_id=user.id,
            job_card_id=None,
            message=f'Announcement from {current_user.department}: {preview}',
            notification_type='dept_message'
        )
        db.session.add(notif)

    db.session.commit()

    return jsonify({
        'success': True,
        'id': msg.id,
        'sender': current_user.username,
        'department': current_user.department,
        'message': msg.message,
        'created_at': msg.created_at.strftime('%Y-%m-%d %H:%M:%S'),
        'attachment_url': url_for('static', filename=f"uploads/{msg.attachment_path}") if msg.attachment_path else None,
        'attachment_name': msg.attachment_name,
        'attachment_type': msg.attachment_type
    })


@communication_bp.route('/api/messages', methods=['GET'])
@login_required
def api_messages():
    since_id = request.args.get('since_id', type=int)
    query = DepartmentMessage.query
    if since_id:
        query = query.filter(DepartmentMessage.id > since_id)
    messages = query.order_by(DepartmentMessage.created_at.asc()).limit(200).all()
    return jsonify([
        {
            'id': m.id,
            'sender': m.sender.username if m.sender else 'Unknown',
            'department': m.sender_department,
            'message': m.message,
            'created_at': m.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'attachment_url': url_for('static', filename=f"uploads/{m.attachment_path}") if m.attachment_path else None,
            'attachment_name': m.attachment_name,
            'attachment_type': m.attachment_type
        }
        for m in messages
    ])
