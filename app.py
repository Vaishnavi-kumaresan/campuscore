from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date
import os
import io

app = Flask(__name__)
app.config['SECRET_KEY'] = 'campuscore-sist-secret-2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///campuscore.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ─── Models ───────────────────────────────────────────────────────────────────

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='student')  # 'admin' or 'student'
    reg_number = db.Column(db.String(50))
    department = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    registrations = db.relationship('Registration', backref='user', lazy=True)
    attendances = db.relationship('Attendance', backref='user', lazy=True)

class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    date = db.Column(db.Date, nullable=False)
    time = db.Column(db.String(20))
    venue = db.Column(db.String(200))
    category = db.Column(db.String(50), default='General')
    max_participants = db.Column(db.Integer, default=100)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    registrations = db.relationship('Registration', backref='event', lazy=True)
    attendances = db.relationship('Attendance', backref='event', lazy=True)

class Registration(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey('event.id'), nullable=False)
    registered_at = db.Column(db.DateTime, default=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint('user_id', 'event_id'),)

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey('event.id'), nullable=False)
    status = db.Column(db.String(20), default='absent')  # 'present' or 'absent'
    marked_at = db.Column(db.DateTime, default=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint('user_id', 'event_id'),)

# ─── Helpers ──────────────────────────────────────────────────────────────────

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login to continue.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            flash('Admin access required.', 'danger')
            return redirect(url_for('student_dashboard'))
        return f(*args, **kwargs)
    return decorated

def get_current_user():
    if 'user_id' in session:
        return User.query.get(session['user_id'])
    return None

# ─── Auth Routes ──────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        if session.get('role') == 'admin':
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('student_dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['user_name'] = user.name
            session['role'] = user.role
            flash(f'Welcome back, {user.name}!', 'success')
            return redirect(url_for('admin_dashboard') if user.role == 'admin' else url_for('student_dashboard'))
        flash('Invalid email or password.', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        reg_number = request.form.get('reg_number', '').strip()
        department = request.form.get('department', '').strip()
        role = request.form.get('role', 'student')

        if not name or not email or not password:
            flash('All fields are required.', 'danger')
            return render_template('register.html')

        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return render_template('register.html')

        user = User(
            name=name, email=email,
            password=generate_password_hash(password),
            role=role, reg_number=reg_number, department=department
        )
        db.session.add(user)
        db.session.commit()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('login'))

# ─── Admin Routes ─────────────────────────────────────────────────────────────

@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    total_events = Event.query.count()
    total_students = User.query.filter_by(role='student').count()
    total_registrations = Registration.query.count()
    total_present = Attendance.query.filter_by(status='present').count()
    upcoming_events = Event.query.filter(Event.date >= date.today()).order_by(Event.date).limit(5).all()
    recent_regs = db.session.query(Registration, User, Event)\
        .join(User, Registration.user_id == User.id)\
        .join(Event, Registration.event_id == Event.id)\
        .order_by(Registration.registered_at.desc()).limit(5).all()
    return render_template('admin/dashboard.html',
        total_events=total_events, total_students=total_students,
        total_registrations=total_registrations, total_present=total_present,
        upcoming_events=upcoming_events, recent_regs=recent_regs,
        user=get_current_user())

@app.route('/admin/events')
@admin_required
def admin_events():
    search = request.args.get('search', '')
    category = request.args.get('category', '')
    query = Event.query
    if search:
        query = query.filter(Event.title.ilike(f'%{search}%'))
    if category:
        query = query.filter_by(category=category)
    events = query.order_by(Event.date.desc()).all()
    categories = db.session.query(Event.category).distinct().all()
    return render_template('admin/events.html', events=events,
        categories=[c[0] for c in categories], search=search,
        selected_category=category, today=date.today(), user=get_current_user())

@app.route('/admin/events/create', methods=['GET', 'POST'])
@admin_required
def create_event():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        event_date_str = request.form.get('date', '')
        time_str = request.form.get('time', '')
        venue = request.form.get('venue', '').strip()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', 'General')
        max_p = request.form.get('max_participants', 100)

        if not title or not event_date_str:
            flash('Title and date are required.', 'danger')
            return render_template('admin/event_form.html', event=None, user=get_current_user())

        event_date = datetime.strptime(event_date_str, '%Y-%m-%d').date()

        # Conflict detection
        conflicts = Event.query.filter_by(date=event_date, venue=venue).all()
        if conflicts and venue:
            flash(f'⚠️ Conflict detected: "{conflicts[0].title}" is already scheduled at {venue} on this date.', 'warning')

        event = Event(title=title, date=event_date, time=time_str, venue=venue,
            description=description, category=category,
            max_participants=int(max_p), created_by=session['user_id'])
        db.session.add(event)
        db.session.commit()
        flash('Event created successfully!', 'success')
        return redirect(url_for('admin_events'))
    return render_template('admin/event_form.html', event=None, user=get_current_user())

@app.route('/admin/events/<int:event_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_event(event_id):
    event = Event.query.get_or_404(event_id)
    if request.method == 'POST':
        event.title = request.form.get('title', '').strip()
        event.date = datetime.strptime(request.form.get('date'), '%Y-%m-%d').date()
        event.time = request.form.get('time', '')
        event.venue = request.form.get('venue', '').strip()
        event.description = request.form.get('description', '').strip()
        event.category = request.form.get('category', 'General')
        event.max_participants = int(request.form.get('max_participants', 100))
        db.session.commit()
        flash('Event updated successfully!', 'success')
        return redirect(url_for('admin_events'))
    return render_template('admin/event_form.html', event=event, user=get_current_user())

@app.route('/admin/events/<int:event_id>/delete', methods=['POST'])
@admin_required
def delete_event(event_id):
    event = Event.query.get_or_404(event_id)
    Registration.query.filter_by(event_id=event_id).delete()
    Attendance.query.filter_by(event_id=event_id).delete()
    db.session.delete(event)
    db.session.commit()
    flash('Event deleted.', 'info')
    return redirect(url_for('admin_events'))

@app.route('/admin/events/<int:event_id>/attendance', methods=['GET', 'POST'])
@admin_required
def manage_attendance(event_id):
    event = Event.query.get_or_404(event_id)
    registrations = db.session.query(Registration, User)\
        .join(User, Registration.user_id == User.id)\
        .filter(Registration.event_id == event_id).all()

    if request.method == 'POST':
        for reg, user in registrations:
            status = request.form.get(f'attendance_{user.id}', 'absent')
            att = Attendance.query.filter_by(user_id=user.id, event_id=event_id).first()
            if att:
                att.status = status
                att.marked_at = datetime.utcnow()
            else:
                att = Attendance(user_id=user.id, event_id=event_id, status=status)
                db.session.add(att)
        db.session.commit()
        flash('Attendance saved successfully!', 'success')
        return redirect(url_for('manage_attendance', event_id=event_id))

    attendance_map = {}
    for att in Attendance.query.filter_by(event_id=event_id).all():
        attendance_map[att.user_id] = att.status

    return render_template('admin/attendance.html', event=event,
        registrations=registrations, attendance_map=attendance_map, user=get_current_user())

@app.route('/admin/students')
@admin_required
def admin_students():
    students = User.query.filter_by(role='student').all()
    return render_template('admin/students.html', students=students, user=get_current_user())

# ─── Student Routes ───────────────────────────────────────────────────────────

@app.route('/student/dashboard')
@login_required
def student_dashboard():
    user = get_current_user()
    upcoming = Event.query.filter(Event.date >= date.today()).order_by(Event.date).all()
    reg_ids = [r.event_id for r in Registration.query.filter_by(user_id=user.id).all()]
    present_count = Attendance.query.filter_by(user_id=user.id, status='present').count()
    return render_template('student/dashboard.html', user=user, events=upcoming,
        registered_ids=reg_ids, present_count=present_count, reg_count=len(reg_ids))

@app.route('/student/events')
@login_required
def student_events():
    user = get_current_user()
    search = request.args.get('search', '')
    category = request.args.get('category', '')
    query = Event.query.filter(Event.date >= date.today())
    if search:
        query = query.filter(Event.title.ilike(f'%{search}%'))
    if category:
        query = query.filter_by(category=category)
    events = query.order_by(Event.date).all()
    reg_ids = [r.event_id for r in Registration.query.filter_by(user_id=user.id).all()]
    reg_counts = {}
    for e in events:
        reg_counts[e.id] = Registration.query.filter_by(event_id=e.id).count()
    categories = db.session.query(Event.category).distinct().all()
    return render_template('student/events.html', events=events, user=user,
        registered_ids=reg_ids, reg_counts=reg_counts,
        categories=[c[0] for c in categories], search=search,
        selected_category=category)

@app.route('/student/events/<int:event_id>/register', methods=['POST'])
@login_required
def register_event(event_id):
    user = get_current_user()
    event = Event.query.get_or_404(event_id)
    existing = Registration.query.filter_by(user_id=user.id, event_id=event_id).first()
    if existing:
        flash('Already registered for this event.', 'warning')
    else:
        count = Registration.query.filter_by(event_id=event_id).count()
        if count >= event.max_participants:
            flash('Event is full. Registration closed.', 'danger')
        else:
            reg = Registration(user_id=user.id, event_id=event_id)
            db.session.add(reg)
            db.session.commit()
            flash(f'Successfully registered for "{event.title}"!', 'success')
    return redirect(url_for('student_events'))

@app.route('/student/my-events')
@login_required
def my_events():
    user = get_current_user()
    regs = db.session.query(Registration, Event)\
        .join(Event, Registration.event_id == Event.id)\
        .filter(Registration.user_id == user.id)\
        .order_by(Event.date.desc()).all()
    attendance_map = {}
    for att in Attendance.query.filter_by(user_id=user.id).all():
        attendance_map[att.event_id] = att.status
    return render_template('student/my_events.html', user=user,
        registrations=regs, attendance_map=attendance_map, today=date.today())

@app.route('/student/certificate/<int:event_id>')
@login_required
def download_certificate(event_id):
    user = get_current_user()
    event = Event.query.get_or_404(event_id)
    att = Attendance.query.filter_by(user_id=user.id, event_id=event_id, status='present').first()
    if not att:
        flash('Certificate not available. Attendance not marked as present.', 'danger')
        return redirect(url_for('my_events'))
    pdf_buffer = generate_certificate(user, event)
    return send_file(pdf_buffer, as_attachment=True,
        download_name=f'Certificate_{user.name.replace(" ","_")}_{event.title.replace(" ","_")}.pdf',
        mimetype='application/pdf')

# ─── Certificate Generation ───────────────────────────────────────────────────

def generate_certificate(user, event):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.units import mm, cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader

    buffer = io.BytesIO()
    page_width, page_height = landscape(A4)

    c = canvas.Canvas(buffer, pagesize=landscape(A4))
    W, H = page_width, page_height

    # Background
    c.setFillColor(colors.HexColor('#FAFAF8'))
    c.rect(0, 0, W, H, fill=1, stroke=0)

    # Outer border (navy gold double border)
    border_margin = 18
    c.setStrokeColor(colors.HexColor('#1a3a6b'))
    c.setLineWidth(6)
    c.rect(border_margin, border_margin, W - 2*border_margin, H - 2*border_margin, fill=0)
    c.setStrokeColor(colors.HexColor('#C9A84C'))
    c.setLineWidth(2)
    c.rect(border_margin + 8, border_margin + 8, W - 2*(border_margin+8), H - 2*(border_margin+8), fill=0)

    # Gold top and bottom decorative band
    c.setFillColor(colors.HexColor('#1a3a6b'))
    c.rect(border_margin, H - border_margin - 48, W - 2*border_margin, 48, fill=1, stroke=0)
    c.rect(border_margin, border_margin, W - 2*border_margin, 48, fill=1, stroke=0)

    c.setFillColor(colors.HexColor('#C9A84C'))
    c.rect(border_margin, H - border_margin - 52, W - 2*border_margin, 4, fill=1, stroke=0)
    c.rect(border_margin, border_margin + 48, W - 2*border_margin, 4, fill=1, stroke=0)

    # University name in top band
    c.setFillColor(colors.HexColor('#FFFFFF'))
    c.setFont('Helvetica-Bold', 11)
    c.drawCentredString(W/2, H - border_margin - 30, 'SATHYABAMA INSTITUTE OF SCIENCE AND TECHNOLOGY')
    c.setFont('Helvetica', 9)
    c.drawCentredString(W/2, H - border_margin - 44, 'Deemed to be University | Accredited with "A+" Grade by NAAC')

    # Bottom band text
    c.setFillColor(colors.HexColor('#C9A84C'))
    c.setFont('Helvetica-Bold', 9)
    c.drawCentredString(W/2, border_margin + 18, 'Jeppiaar Nagar, Rajiv Gandhi Salai, Chennai - 600 119, Tamil Nadu, India')

    # Logo
    logo_path = os.path.join(os.path.dirname(__file__), 'static', 'images', 'sist_logo.png')
    if os.path.exists(logo_path):
        c.drawImage(logo_path, W/2 - 35, H - border_margin - 140, width=70, height=70, mask='auto')

    # Certificate title
    c.setFillColor(colors.HexColor('#C9A84C'))
    c.setFont('Helvetica-Bold', 28)
    c.drawCentredString(W/2, H - border_margin - 175, 'CERTIFICATE OF PARTICIPATION')

    # Decorative line
    c.setStrokeColor(colors.HexColor('#C9A84C'))
    c.setLineWidth(1.5)
    c.line(W/2 - 150, H - border_margin - 185, W/2 + 150, H - border_margin - 185)

    # Body text
    c.setFillColor(colors.HexColor('#2c2c2c'))
    c.setFont('Helvetica', 13)
    c.drawCentredString(W/2, H - border_margin - 215, 'This is to certify that')

    # Student name
    c.setFillColor(colors.HexColor('#1a3a6b'))
    c.setFont('Helvetica-Bold', 26)
    c.drawCentredString(W/2, H - border_margin - 250, user.name.upper())

    # Underline for name
    name_width = c.stringWidth(user.name.upper(), 'Helvetica-Bold', 26)
    c.setStrokeColor(colors.HexColor('#C9A84C'))
    c.setLineWidth(1)
    c.line(W/2 - name_width/2, H - border_margin - 255, W/2 + name_width/2, H - border_margin - 255)

    # Details
    c.setFillColor(colors.HexColor('#2c2c2c'))
    c.setFont('Helvetica', 13)
    dept_text = f'({user.department or "Student"}{", " + user.reg_number if user.reg_number else ""})'
    c.drawCentredString(W/2, H - border_margin - 275, dept_text)

    c.setFont('Helvetica', 13)
    c.drawCentredString(W/2, H - border_margin - 305,
        'has successfully participated in the event')

    # Event name
    c.setFillColor(colors.HexColor('#1a3a6b'))
    c.setFont('Helvetica-Bold', 20)
    c.drawCentredString(W/2, H - border_margin - 335, f'"{event.title}"')

    # Date and venue
    c.setFillColor(colors.HexColor('#2c2c2c'))
    c.setFont('Helvetica', 12)
    date_str = event.date.strftime('%d %B %Y')
    venue_info = f'held on {date_str}'
    if event.venue:
        venue_info += f' at {event.venue}'
    c.drawCentredString(W/2, H - border_margin - 360, venue_info)

    # Signatures
    sig_y = border_margin + 90
    # Left sig
    c.setFillColor(colors.HexColor('#2c2c2c'))
    c.setStrokeColor(colors.HexColor('#888888'))
    c.setLineWidth(0.8)
    c.line(W/4 - 50, sig_y + 25, W/4 + 50, sig_y + 25)
    c.setFont('Helvetica-Bold', 10)
    c.drawCentredString(W/4, sig_y + 10, 'Event Coordinator')
    c.setFont('Helvetica', 9)
    c.setFillColor(colors.HexColor('#555555'))
    c.drawCentredString(W/4, sig_y - 5, 'Sathyabama Institute of Science')
    c.drawCentredString(W/4, sig_y - 18, 'and Technology')

    # Right sig
    c.setFillColor(colors.HexColor('#2c2c2c'))
    c.line(3*W/4 - 50, sig_y + 25, 3*W/4 + 50, sig_y + 25)
    c.setFont('Helvetica-Bold', 10)
    c.drawCentredString(3*W/4, sig_y + 10, 'The Vice Chancellor')
    c.setFont('Helvetica', 9)
    c.setFillColor(colors.HexColor('#555555'))
    c.drawCentredString(3*W/4, sig_y - 5, 'Sathyabama Institute of Science')
    c.drawCentredString(3*W/4, sig_y - 18, 'and Technology')

    # Certificate number
    c.setFillColor(colors.HexColor('#888888'))
    c.setFont('Helvetica', 8)
    cert_no = f'SIST/CERT/{event.id:04d}/{user.id:04d}'
    c.drawString(border_margin + 16, border_margin + 60, f'Certificate No: {cert_no}')
    c.drawRightString(W - border_margin - 16, border_margin + 60,
        f'Issue Date: {datetime.now().strftime("%d %B %Y")}')

    c.save()
    buffer.seek(0)
    return buffer

# ─── API endpoints (for AJAX) ─────────────────────────────────────────────────

@app.route('/api/events/<int:event_id>/registrations')
@admin_required
def api_event_registrations(event_id):
    regs = db.session.query(Registration, User)\
        .join(User, Registration.user_id == User.id)\
        .filter(Registration.event_id == event_id).all()
    return jsonify([{
        'id': u.id, 'name': u.name, 'email': u.email,
        'reg_number': u.reg_number, 'department': u.department
    } for _, u in regs])

@app.route('/api/notifications')
@login_required
def api_notifications():
    user = get_current_user()
    notes = []
    if user.role == 'student':
        new_events = Event.query.filter(Event.date >= date.today())\
            .order_by(Event.created_at.desc()).limit(3).all()
        for e in new_events:
            notes.append({'msg': f'New event: {e.title} on {e.date.strftime("%d %b %Y")}', 'type': 'info'})
        certs = db.session.query(Attendance, Event)\
            .join(Event, Attendance.event_id == Event.id)\
            .filter(Attendance.user_id == user.id, Attendance.status == 'present').all()
        for att, e in certs:
            notes.append({'msg': f'Certificate ready for {e.title}!', 'type': 'success'})
    return jsonify(notes)

# ─── Init DB ──────────────────────────────────────────────────────────────────

def init_db():
    with app.app_context():
        db.create_all()
        # Create default admin
        if not User.query.filter_by(email='admin@sist.ac.in').first():
            admin = User(
                name='Admin SIST',
                email='admin@sist.ac.in',
                password=generate_password_hash('admin123'),
                role='admin'
            )
            db.session.add(admin)
        # Create demo student
        if not User.query.filter_by(email='student@sist.ac.in').first():
            student = User(
                name='Demo Student',
                email='student@sist.ac.in',
                password=generate_password_hash('student123'),
                role='student',
                reg_number='SIST2024001',
                department='Computer Science Engineering'
            )
            db.session.add(student)
        # Sample events
        if Event.query.count() == 0:
            from datetime import timedelta
            sample_events = [
                Event(title='Annual Tech Fest 2025', date=date.today() + timedelta(days=10),
                    time='09:00 AM', venue='Main Auditorium', category='Technical',
                    description='Annual technical festival with competitions and workshops.', created_by=1),
                Event(title='Cultural Night', date=date.today() + timedelta(days=15),
                    time='06:00 PM', venue='Open Air Theatre', category='Cultural',
                    description='A night of music, dance, and cultural performances.', created_by=1),
                Event(title='Hackathon 24H', date=date.today() + timedelta(days=5),
                    time='10:00 AM', venue='CS Block Lab', category='Technical',
                    description='24-hour coding hackathon for innovative solutions.', created_by=1),
                Event(title='Sports Day', date=date.today() + timedelta(days=20),
                    time='07:00 AM', venue='Sports Ground', category='Sports',
                    description='Annual inter-department sports competitions.', created_by=1),
            ]
            for e in sample_events:
                db.session.add(e)
        db.session.commit()
        print("✅ Database initialized with demo data.")
        print("   Admin: admin@sist.ac.in / admin123")
        print("   Student: student@sist.ac.in / student123")

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
