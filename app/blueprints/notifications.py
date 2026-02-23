from flask import Blueprint, jsonify
from flask_login import login_required, current_user
from app.models import Notification, Comment, db

notifications_bp = Blueprint('notifications', __name__)

@notifications_bp.route('/api/mark_notification_read/<int:notification_id>', methods=['POST'])
@login_required
def mark_notification_read(notification_id):
    notif = Notification.query.get_or_404(notification_id)
    if notif.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    notif.is_read = True
    db.session.commit()
    return jsonify({'success': True})

@notifications_bp.route('/api/mark_all_read', methods=['POST'])
@login_required
def mark_all_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update(
        {'is_read': True}, synchronize_session=False
    )
    db.session.commit()
    return jsonify({'success': True})

@notifications_bp.route('/api/mark_comment_read/<int:comment_id>', methods=['POST'])
@login_required
def mark_comment_read(comment_id):
    comment = Comment.query.get_or_404(comment_id)
    if comment.recipient_department != current_user.department:
        return jsonify({'error': 'Unauthorized'}), 403
    comment.mark_as_read()
    return jsonify({'success': True})