from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, PasswordField, SubmitField, BooleanField, DateField, TextAreaField, SelectField, IntegerField
from wtforms.validators import DataRequired, Length, Optional, ValidationError
from datetime import datetime
import re

def email_validator(form, field):
    """Simple email validation without external dependencies"""
    email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    if not re.match(email_pattern, field.data):
        raise ValidationError('Invalid email address')

class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Remember Me')
    submit = SubmitField('Login')

class RegistrationForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[DataRequired(), email_validator])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('Confirm Password', validators=[DataRequired()])
    department = SelectField('Department', choices=[
        ('admin', 'Admin'),
        ('production_supervisor', 'Production Supervisor'),
        ('printing', 'Printing Department'),
        ('cmt', 'CMT (Cut Make Trim)'),
        ('technician', 'Technician')
    ], validators=[DataRequired()])
    submit = SubmitField('Register')
    
    def validate_confirm_password(self, field):
        if field.data != self.password.data:
            raise ValidationError('Passwords must match')

class JobCardForm(FlaskForm):
    # Client Information
    company_name = StringField('Company Name', validators=[DataRequired()])
    contact_person = StringField('Contact Person', validators=[DataRequired()])
    telephone = StringField('Telephone', validators=[DataRequired()])
    email = StringField('Email', validators=[DataRequired(), email_validator])
    order_date = DateField('Order Date', format='%Y-%m-%d', default=datetime.today, validators=[DataRequired()])
    due_date = DateField('Due Date', format='%Y-%m-%d', validators=[DataRequired()])
    po_number = StringField('Job Card Number (Auto-generated)', validators=[Optional()])
    
    # Product Information
    product_name = StringField('Product Name', validators=[DataRequired()])
    product_code = StringField('Product Code')
    product_material = StringField('Product Material')
    product_dimensions = StringField('Product Dimensions')
    product_description = TextAreaField('Description / Notes')
    admin_note = TextAreaField('Admin Note to Supervisor')
    product_quantity = IntegerField('Quantity', validators=[DataRequired()])
    payment_status = SelectField('Payment Status', choices=[
        ('pending', 'Pending'),
        ('paid', 'Paid')
    ], validators=[DataRequired()])
    process_type = SelectField('Process Type', choices=[
        ('eco_solvent', 'Printing - Eco Solvent'),
        ('dye_sublimation', 'Printing - Dye Sublimation'),
        ('paper_print', 'Paper Print'),
        ('cmt', 'CMT (Cut Make Trim)'),
        ('technician', 'Straight to Technicians')
    ], validators=[DataRequired()])
    
    client_design = FileField('Client Design File', validators=[FileAllowed(['jpg', 'jpeg', 'png', 'pdf', 'ai', 'psd'], 'Images and design files only!')])
    
    submit = SubmitField('Create Job Card')

class ProfileForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80)])
    full_name = StringField('Full Name', validators=[Length(max=120)])
    email = StringField('Email', validators=[DataRequired(), email_validator])
    employee_id = StringField('Employee ID', validators=[Length(max=50)])
    id_number = StringField('ID / Passport Number', validators=[Length(max=50)])
    job_title = StringField('Job Title', validators=[Length(max=100)])
    work_phone = StringField('Work Phone', validators=[Length(max=50)])
    work_location = StringField('Work Location', validators=[Length(max=100)])
    profile_image = FileField('Profile Photo', validators=[FileAllowed(['jpg', 'jpeg', 'png', 'webp'], 'Image files only!')])
    password = PasswordField('New Password (leave blank to keep current)')
    submit = SubmitField('Update Profile')
