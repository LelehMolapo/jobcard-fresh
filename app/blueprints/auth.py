from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app
from flask_login import login_user, logout_user, login_required, current_user
from app.models import db, User
from app.forms import LoginForm, RegistrationForm, ProfileForm
from app.utils import get_dashboard_route
from werkzeug.utils import secure_filename
from datetime import datetime
import os

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(get_dashboard_route(current_user.department)))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            next_page = request.args.get('next')
            if not next_page:
                if user.department == 'admin':
                    next_page = url_for('admin.dashboard')
                elif user.department == 'production_supervisor':
                    next_page = url_for('production_supervisor.dashboard')
                elif user.department == 'printing':
                    next_page = url_for('printing.dashboard')
                elif user.department == 'cmt':
                    next_page = url_for('cmt.dashboard')
                elif user.department == 'technician':
                    next_page = url_for('technician.dashboard')
                else:
                    next_page = url_for('index')
            return redirect(next_page)
        flash('Invalid username or password. Please try again.', 'error')
    
    return render_template('auth/login.html', form=form)

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = RegistrationForm()
    if form.validate_on_submit():
        if User.query.filter_by(username=form.username.data).first():
            flash('Username already exists. Please choose a different username.', 'error')
            return render_template('auth/register.html', form=form)
        
        if User.query.filter_by(email=form.email.data).first():
            flash('Email already registered. Please use a different email.', 'error')
            return render_template('auth/register.html', form=form)
        
        user = User(
            username=form.username.data,
            email=form.email.data,
            department=form.department.data
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        
        flash(f'Registration successful for {form.username.data}! You can now login.', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/register.html', form=form)

@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))


@auth_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    form = ProfileForm(obj=current_user)
    back_url = url_for(get_dashboard_route(current_user.department))
    if form.validate_on_submit():
        if form.username.data != current_user.username:
            if User.query.filter_by(username=form.username.data).first():
                flash('Username already exists. Please choose a different username.', 'error')
                return render_template('auth/profile.html', form=form)
        if form.email.data != current_user.email:
            if User.query.filter_by(email=form.email.data).first():
                flash('Email already registered. Please use a different email.', 'error')
                return render_template('auth/profile.html', form=form)

        current_user.username = (form.username.data or '').strip()
        current_user.full_name = (form.full_name.data or '').strip()
        current_user.email = form.email.data
        current_user.employee_id = (form.employee_id.data or '').strip()
        current_user.id_number = (form.id_number.data or '').strip()
        current_user.job_title = (form.job_title.data or '').strip()
        current_user.work_phone = (form.work_phone.data or '').strip()
        current_user.work_location = (form.work_location.data or '').strip()

        if form.password.data:
            current_user.set_password(form.password.data)

        if form.profile_image.data and getattr(form.profile_image.data, 'filename', ''):
            filename = secure_filename(form.profile_image.data.filename)
            if filename:
                upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'profiles')
                os.makedirs(upload_dir, exist_ok=True)
                stamped = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
                save_name = f"profile_{current_user.id}_{stamped}_{filename}"
                filepath = os.path.join(upload_dir, save_name)
                form.profile_image.data.save(filepath)
                current_user.profile_image = f"profiles/{save_name}"

        db.session.commit()
        flash('Profile updated successfully.', 'success')
        return redirect(url_for('auth.profile'))

    return render_template('auth/profile.html', form=form, back_url=back_url)
