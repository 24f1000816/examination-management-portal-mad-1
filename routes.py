from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import date, datetime
import math
import re
from models import db, User, Course, Examination, ExaminerAssignment, ExamRubric, ExamSlot, Booking, EvaluationScore

main_bp = Blueprint('main', __name__)

def _parse_iso_date(value):
    if not value:
        return None
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return None
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None


def _within_window(today, start_value, end_value):
    start = _parse_iso_date(start_value)
    end = _parse_iso_date(end_value)
    return start is not None and end is not None and start <= today <= end


def _validate_slot_details(exam, slot_date, start_time, end_time):
    parsed_date = _parse_iso_date(slot_date)
    if parsed_date is None:
        return 'Slot date must use YYYY-MM-DD format.'
    if (
        not isinstance(start_time, str)
        or not re.fullmatch(r'\d{2}:\d{2}', start_time)
        or not isinstance(end_time, str)
        or not re.fullmatch(r'\d{2}:\d{2}', end_time)
    ):
        return 'Start and end times must use HH:MM format.'
    try:
        parsed_start = datetime.strptime(start_time or '', '%H:%M')
        parsed_end = datetime.strptime(end_time or '', '%H:%M')
    except (TypeError, ValueError):
        return 'Start and end times must use HH:MM format.'
    if parsed_start >= parsed_end:
        return 'Slot start time must be before the end time.'
    window_start = _parse_iso_date(exam.slot_start)
    window_end = _parse_iso_date(exam.slot_end)
    if window_start is None or window_end is None or not window_start <= parsed_date <= window_end:
        return 'Slot date must be within the examination slot window.'
    return None


def login_required(role=None):
    def wrapper(fn):
        @wraps(fn)
        def decorated_view(*args, **kwargs):
            user_id = session.get('user_id')
            user = db.session.get(User, user_id) if user_id is not None else None
            if not user or user.status != 'Active':
                session.clear()
                if user and user.status != 'Active':
                    flash('Your account is inactive or has been deactivated.', 'danger')
                else:
                    flash('Please log in to continue.', 'warning')
                return redirect(url_for('main.login'))
            session['role'] = user.role
            session['username'] = user.username
            session['full_name'] = user.full_name
            if role and user.role != role:
                flash('Unauthorized access.', 'danger')
                return redirect(url_for('main.login'))
            return fn(*args, **kwargs)
        return decorated_view
    return wrapper

@main_bp.route('/')
def auth():
    return redirect(url_for('main.login'))

@main_bp.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        role = session.get('role')
        if role == 'Admin':
            return redirect(url_for('main.admin_dashboard'))
        elif role == 'Examiner':
            return redirect(url_for('main.examiner_dashboard'))
        elif role == 'Student':
            return redirect(url_for('main.student_dashboard'))

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'login':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            user = User.query.filter_by(username=username).first()

            if user and check_password_hash(user.password, password):
                if user.role == 'Examiner' and user.status != 'Active':
                    flash('Your account is pending approval or has been deactivated by Admin.', 'danger')
                    return redirect(url_for('main.login'))
                if user.status == 'Deactivated':
                    flash('Your account has been deactivated.', 'danger')
                    return redirect(url_for('main.login'))

                session['user_id'] = user.id
                session['username'] = user.username
                session['role'] = user.role
                session['full_name'] = user.full_name

                if user.role == 'Admin':
                    return redirect(url_for('main.admin_dashboard'))
                elif user.role == 'Examiner':
                    return redirect(url_for('main.examiner_dashboard'))
                else:
                    return redirect(url_for('main.student_dashboard'))
            else:
                flash('Invalid username or password.', 'danger')

    return render_template('login.html')

@main_bp.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        role = session.get('role')
        if role == 'Admin':
            return redirect(url_for('main.admin_dashboard'))
        elif role == 'Examiner':
            return redirect(url_for('main.examiner_dashboard'))
        elif role == 'Student':
            return redirect(url_for('main.student_dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        role = request.form.get('role', 'Student')
        department = request.form.get('department', '').strip()
        contact = request.form.get('contact', '').strip()

        if role not in ['Examiner', 'Student']:
            flash('Invalid role selected.', 'danger')
            return redirect(url_for('main.register'))

        existing_user = User.query.filter((User.username == username) | (User.email == email)).first()
        if existing_user:
            flash('Username or email already exists.', 'danger')
            return redirect(url_for('main.register'))

        initial_status = 'Pending' if role == 'Examiner' else 'Active'
        new_user = User(
            username=username,
            password=generate_password_hash(password),
            full_name=full_name,
            email=email,
            role=role,
            department=department,
            contact=contact,
            status=initial_status
        )
        db.session.add(new_user)
        db.session.commit()

        if role == 'Examiner':
            flash('Registration submitted. Please wait for Admin approval.', 'info')
        else:
            flash('Registration successful. You can now log in.', 'success')
        return redirect(url_for('main.login'))

    return render_template('register.html')

@main_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('main.login'))

@main_bp.route('/admin/dashboard')
@login_required('Admin')
def admin_dashboard():
    q = request.args.get('q', '').strip()
    edit_course_id = request.args.get('edit_course_id', type=int)
    edit_exam_id = request.args.get('edit_exam_id', type=int)
    editing_course = db.session.get(Course, edit_course_id) if edit_course_id else None
    editing_exam = db.session.get(Examination, edit_exam_id) if edit_exam_id else None

    courses = Course.query.all()
    exams = Examination.query.all()
    examiners = User.query.filter_by(role='Examiner').all()
    students = User.query.filter_by(role='Student').all()
    slots = ExamSlot.query.all()
    bookings = Booking.query.all()

    search_results = None
    if q:
        matched_students = User.query.filter(
            User.role == 'Student',
            (User.full_name.ilike(f'%{q}%')) | (User.username.ilike(f'%{q}%')) | (User.id.cast(db.String).ilike(f'%{q}%'))
        ).all()
        matched_examiners = User.query.filter(
            User.role == 'Examiner',
            (User.full_name.ilike(f'%{q}%')) | (User.username.ilike(f'%{q}%')) | (User.id.cast(db.String).ilike(f'%{q}%'))
        ).all()
        matched_exams = Examination.query.filter(
            (Examination.name.ilike(f'%{q}%')) | (Examination.id.cast(db.String).ilike(f'%{q}%'))
        ).all()
        matched_courses = Course.query.filter(
            (Course.name.ilike(f'%{q}%')) |
            (Course.code.ilike(f'%{q}%')) |
            (Course.id.cast(db.String).ilike(f'%{q}%'))
        ).all()
        matched_bookings = (
            Booking.query
            .join(User, Booking.student_id == User.id)
            .join(ExamSlot, Booking.slot_id == ExamSlot.id)
            .join(Examination, ExamSlot.exam_id == Examination.id)
            .join(Course, Examination.course_id == Course.id)
            .filter(
                (Booking.id.cast(db.String).ilike(f'%{q}%')) |
                (User.full_name.ilike(f'%{q}%')) |
                (User.username.ilike(f'%{q}%')) |
                (User.id.cast(db.String).ilike(f'%{q}%')) |
                (Examination.name.ilike(f'%{q}%')) |
                (Examination.id.cast(db.String).ilike(f'%{q}%')) |
                (Course.name.ilike(f'%{q}%')) |
                (Course.code.ilike(f'%{q}%')) |
                (Course.id.cast(db.String).ilike(f'%{q}%'))
            )
            .all()
        )
        search_results = {
            'students': matched_students,
            'examiners': matched_examiners,
            'exams': matched_exams,
            'courses': matched_courses,
            'bookings': matched_bookings
        }

    stats = {
        'total_courses': len(courses),
        'total_exams': len(exams),
        'total_examiners': len(examiners),
        'total_students': len(students),
        'total_slots': len(slots),
        'total_bookings': len(bookings)
    }

    return render_template(
        'admin_dashboard.html',
        stats=stats,
        courses=courses,
        exams=exams,
        examiners=examiners,
        students=students,
        slots=slots,
        bookings=bookings,
        search_results=search_results,
        q=q,
        editing_course=editing_course,
        editing_exam=editing_exam
    )

@main_bp.route('/admin/course/save', methods=['GET', 'POST'])
@login_required('Admin')
def admin_save_course():
    if request.method == 'GET':
        return redirect(url_for('main.admin_dashboard'))

    course_id = request.form.get('course_id', '').strip()
    code = request.form.get('code', '').strip()
    name = request.form.get('name', '').strip()
    description = request.form.get('description', '').strip()
    status = request.form.get('status', 'Active')

    if not code or not name:
        flash('Course code and course name are required.', 'danger')
        return redirect(url_for('main.admin_dashboard'))

    if course_id:
        try:
            course_id_int = int(course_id)
        except (TypeError, ValueError):
            flash('Course ID must be a valid number.', 'danger')
            return redirect(url_for('main.admin_dashboard'))
        course = db.session.get(Course, course_id_int)
        if not course:
            flash(f'Course #{course_id} was not found. Please leave Course ID blank when creating a new course.', 'danger')
            return redirect(url_for('main.admin_dashboard'))
        existing = Course.query.filter(Course.code == code, Course.id != course.id).first()
        if existing:
            flash('Course code already exists.', 'danger')
            return redirect(url_for('main.admin_dashboard'))
        course.code = code
        course.name = name
        course.description = description
        course.status = status
        flash('Course updated.', 'success')
    else:
        existing = Course.query.filter_by(code=code).first()
        if existing:
            flash('Course code already exists.', 'danger')
            return redirect(url_for('main.admin_dashboard'))
        new_course = Course(code=code, name=name, description=description, status=status)
        db.session.add(new_course)
        flash('Course created.', 'success')

    db.session.commit()
    return redirect(url_for('main.admin_dashboard'))

@main_bp.route('/admin/course/delete/<int:course_id>', methods=['POST'])
@login_required('Admin')
def admin_delete_course(course_id):
    course = db.get_or_404(Course, course_id)
    db.session.delete(course)
    db.session.commit()
    flash('Course deleted.', 'info')
    return redirect(url_for('main.admin_dashboard'))

@main_bp.route('/admin/exam/save', methods=['GET', 'POST'])
@login_required('Admin')
def admin_save_exam():
    if request.method == 'GET':
        return redirect(url_for('main.admin_dashboard'))

    exam_id = request.form.get('exam_id', '').strip()
    course_id_raw = request.form.get('course_id')
    if not course_id_raw:
        flash('Please select or create a course first.', 'danger')
        return redirect(url_for('main.admin_dashboard'))

    name = request.form.get('name', '').strip()
    if not name:
        flash('Examination name is required.', 'danger')
        return redirect(url_for('main.admin_dashboard'))

    try:
        course_id = int(course_id_raw)
        duration = int(request.form.get('duration', 30))
        max_marks = float(request.form.get('max_marks', 100))
    except (ValueError, TypeError):
        flash('Duration and max marks must be valid numbers.', 'danger')
        return redirect(url_for('main.admin_dashboard'))

    exam_type = request.form.get('exam_type', 'Viva')
    slot_start = request.form.get('slot_start', '')
    slot_end = request.form.get('slot_end', '')
    booking_start = request.form.get('booking_start', '')
    booking_end = request.form.get('booking_end', '')
    status = request.form.get('status', 'Draft')

    if exam_id:
        try:
            exam_id_int = int(exam_id)
        except (TypeError, ValueError):
            flash('Examination ID must be a valid number.', 'danger')
            return redirect(url_for('main.admin_dashboard'))
        exam = db.session.get(Examination, exam_id_int)
        if not exam:
            flash(f'Examination #{exam_id} was not found. Please leave Exam ID blank when creating a new examination.', 'danger')
            return redirect(url_for('main.admin_dashboard'))
        exam.course_id = course_id
        exam.name = name
        exam.exam_type = exam_type
        exam.duration = duration
        exam.max_marks = max_marks
        exam.slot_start = slot_start
        exam.slot_end = slot_end
        exam.booking_start = booking_start
        exam.booking_end = booking_end
        exam.status = status
        flash('Examination updated.', 'success')
    else:
        new_exam = Examination(
            course_id=course_id,
            name=name,
            exam_type=exam_type,
            duration=duration,
            max_marks=max_marks,
            slot_start=slot_start,
            slot_end=slot_end,
            booking_start=booking_start,
            booking_end=booking_end,
            status=status
        )
        db.session.add(new_exam)
        flash('Examination created.', 'success')

    db.session.commit()
    return redirect(url_for('main.admin_dashboard'))

@main_bp.route('/admin/exam/delete/<int:exam_id>', methods=['POST'])
@login_required('Admin')
def admin_delete_exam(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    db.session.delete(exam)
    db.session.commit()
    flash('Examination removed.', 'info')
    return redirect(url_for('main.admin_dashboard'))

@main_bp.route('/admin/exam/<int:exam_id>', methods=['GET', 'POST'])
@login_required('Admin')
def admin_exam_detail(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    courses = Course.query.all()
    active_examiners = User.query.filter_by(role='Examiner', status='Active').all()
    assigned_ids = [a.examiner_id for a in exam.assignments]

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'update_status':
            try:
                duration = int(request.form.get('duration') or exam.duration)
                max_marks = float(request.form.get('max_marks') or exam.max_marks)
            except (ValueError, TypeError):
                flash('Duration and max marks must be valid numbers.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))

            exam.status = request.form.get('status', exam.status)
            exam.slot_start = request.form.get('slot_start', exam.slot_start)
            exam.slot_end = request.form.get('slot_end', exam.slot_end)
            exam.booking_start = request.form.get('booking_start', exam.booking_start)
            exam.booking_end = request.form.get('booking_end', exam.booking_end)
            name = request.form.get('name', '').strip()
            if name:
                exam.name = name
            if request.form.get('exam_type'):
                exam.exam_type = request.form.get('exam_type')
            exam.duration = duration
            exam.max_marks = max_marks
            db.session.commit()
            flash('Examination details and status updated.', 'success')

        elif action == 'add_rubric':
            criterion_name = request.form.get('criterion_name', '').strip()
            try:
                max_marks = float(request.form.get('max_marks', ''))
                weightage = float(request.form.get('weightage', ''))
            except (TypeError, ValueError):
                flash('Max marks and weightage must be valid numbers.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            if (
                not criterion_name
                or not math.isfinite(max_marks)
                or not math.isfinite(weightage)
                or max_marks < 0
                or weightage < 0
            ):
                flash('Enter a criterion and non-negative marks and weightage.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            description = request.form.get('description', '').strip()
            rubric = ExamRubric(
                exam_id=exam.id,
                criterion_name=criterion_name,
                max_marks=max_marks,
                weightage=weightage,
                description=description
            )
            db.session.add(rubric)
            db.session.commit()
            flash('Rubric criterion added.', 'success')

        elif action == 'edit_rubric':
            try:
                rubric_id = int(request.form.get('rubric_id'))
            except (TypeError, ValueError):
                flash('Rubric ID must be a valid number.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            rubric = db.get_or_404(ExamRubric, rubric_id)
            if rubric.exam_id != exam.id:
                flash('That rubric does not belong to this examination.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))

            criterion_name = request.form.get('criterion_name', '').strip()
            try:
                max_marks = float(request.form.get('max_marks', ''))
                weightage = float(request.form.get('weightage', ''))
            except (TypeError, ValueError):
                flash('Max marks and weightage must be valid numbers.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))

            if (
                not criterion_name
                or not math.isfinite(max_marks)
                or not math.isfinite(weightage)
                or max_marks < 0
                or weightage < 0
            ):
                flash('Enter a criterion and non-negative marks and weightage.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))

            rubric.criterion_name = criterion_name
            rubric.max_marks = max_marks
            rubric.weightage = weightage
            rubric.description = request.form.get('description', '').strip()
            db.session.commit()
            flash('Rubric updated.', 'success')

        elif action == 'delete_rubric':
            try:
                rubric_id = int(request.form.get('rubric_id'))
            except (TypeError, ValueError):
                flash('Rubric ID must be a valid number.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            rubric = db.get_or_404(ExamRubric, rubric_id)
            if rubric.exam_id != exam.id:
                flash('That rubric does not belong to this examination.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            db.session.delete(rubric)
            db.session.commit()
            flash('Rubric criterion removed.', 'info')

        elif action == 'assign_examiner':
            try:
                examiner_id = int(request.form.get('examiner_id'))
            except (TypeError, ValueError):
                flash('Examiner ID must be a valid number.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            examiner = User.query.filter_by(id=examiner_id, role='Examiner', status='Active').first()
            if not examiner:
                flash('Select an active examiner.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            if examiner_id not in assigned_ids:
                assignment = ExaminerAssignment(exam_id=exam.id, examiner_id=examiner_id)
                db.session.add(assignment)
                db.session.commit()
                flash('Examiner assigned to examination.', 'success')

        elif action == 'remove_assignment':
            try:
                assignment_id = int(request.form.get('assignment_id'))
            except (TypeError, ValueError):
                flash('Assignment ID must be a valid number.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            assignment = db.get_or_404(ExaminerAssignment, assignment_id)
            if assignment.exam_id != exam.id:
                flash('That assignment does not belong to this examination.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            db.session.delete(assignment)
            db.session.commit()
            flash('Examiner unassigned.', 'info')

        elif action == 'change_slot_examiner':
            try:
                slot_id = int(request.form.get('slot_id'))
            except (TypeError, ValueError):
                flash('Slot ID must be a valid number.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            slot = db.get_or_404(ExamSlot, slot_id)
            if slot.exam_id != exam.id:
                flash('That slot does not belong to this examination.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            try:
                new_examiner_id = int(request.form.get('new_examiner_id'))
            except (TypeError, ValueError):
                flash('Select an active examiner.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            new_examiner = User.query.filter_by(
                id=new_examiner_id, role='Examiner', status='Active'
            ).first()
            if not new_examiner:
                flash('Select an active examiner.', 'danger')
                return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))
            slot.examiner_id = new_examiner_id
            if new_examiner_id not in assigned_ids:
                db.session.add(ExaminerAssignment(exam_id=exam.id, examiner_id=new_examiner_id))
            db.session.commit()
            flash('Slot examiner reassigned.', 'success')

        return redirect(url_for('main.admin_exam_detail', exam_id=exam.id))

    return render_template(
        'admin_exam_detail.html',
        exam=exam,
        courses=courses,
        active_examiners=active_examiners,
        assigned_ids=assigned_ids
    )

@main_bp.route('/admin/examiner/status/<int:user_id>', methods=['POST'])
@login_required('Admin')
def admin_examiner_status(user_id):
    user = User.query.filter_by(id=user_id, role='Examiner').first()
    if not user:
        flash('Only Examiner users can have examiner status changed.', 'danger')
        return redirect(url_for('main.admin_dashboard'))
    new_status = request.form.get('status')
    if new_status in ['Active', 'Deactivated', 'Pending']:
        user.status = new_status
        db.session.commit()
        flash(f'Examiner {user.full_name} status changed to {new_status}.', 'success')
    return redirect(url_for('main.admin_dashboard'))

@main_bp.route('/admin/examiner/add', methods=['POST'])
@login_required('Admin')
def admin_add_examiner():
    username = request.form.get('username', '').strip()
    password = request.form.get('password', 'examiner123')
    full_name = request.form.get('full_name', '').strip()
    email = request.form.get('email', '').strip()
    department = request.form.get('department', '').strip()
    contact = request.form.get('contact', '').strip()

    if User.query.filter((User.username == username) | (User.email == email)).first():
        flash('Username or email already exists.', 'danger')
        return redirect(url_for('main.admin_dashboard'))

    examiner = User(
        username=username,
        password=generate_password_hash(password),
        full_name=full_name,
        email=email,
        role='Examiner',
        department=department,
        contact=contact,
        status='Active'
    )
    db.session.add(examiner)
    db.session.commit()
    flash('Examiner created and activated.', 'success')
    return redirect(url_for('main.admin_dashboard'))

@main_bp.route('/admin/booking/reschedule/<int:booking_id>', methods=['GET', 'POST'])
@login_required('Admin')
def admin_reschedule_booking(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    current_slot = booking.slot
    exam = current_slot.examination
    if booking.status != 'Booked':
        flash('Only Booked bookings can be rescheduled.', 'danger')
        return redirect(url_for('main.admin_dashboard'))
    available_slots = ExamSlot.query.filter(
        ExamSlot.exam_id == exam.id,
        ExamSlot.id != current_slot.id,
        ExamSlot.available_seats > 0,
        ExamSlot.status == 'Available'
    ).all()

    if request.method == 'POST':
        new_slot_id_raw = request.form.get('new_slot_id')
        if not new_slot_id_raw:
            flash('Please select a valid slot to reschedule.', 'danger')
            return redirect(url_for('main.admin_reschedule_booking', booking_id=booking.id))
        try:
            new_slot_id = int(new_slot_id_raw)
        except (TypeError, ValueError):
            flash('Please select a valid destination slot.', 'danger')
            return redirect(url_for('main.admin_reschedule_booking', booking_id=booking.id))
        new_slot = db.get_or_404(ExamSlot, new_slot_id)

        if new_slot.exam_id != exam.id:
            flash('Selected slot belongs to a different examination.', 'danger')
            return redirect(url_for('main.admin_reschedule_booking', booking_id=booking.id))
        if new_slot.id == current_slot.id:
            flash('Choose a different destination slot.', 'danger')
            return redirect(url_for('main.admin_reschedule_booking', booking_id=booking.id))

        if new_slot.status != 'Available' or new_slot.available_seats <= 0:
            flash('Selected slot is not Available or has no available seats.', 'danger')
            return redirect(url_for('main.admin_reschedule_booking', booking_id=booking.id))
        if (
            current_slot.available_seats < 0
            or current_slot.available_seats >= current_slot.capacity
            or new_slot.available_seats < 0
            or new_slot.available_seats > new_slot.capacity
            or current_slot.available_seats
               != current_slot.capacity - sum(
                   b.status != 'Cancelled' for b in current_slot.bookings
               )
            or new_slot.available_seats
               != new_slot.capacity - sum(
                   b.status != 'Cancelled' for b in new_slot.bookings
               )
        ):
            flash('Slot seat accounting is invalid; rescheduling was not completed.', 'danger')
            return redirect(url_for('main.admin_reschedule_booking', booking_id=booking.id))

        current_slot.available_seats += 1
        if current_slot.status == 'Full' and current_slot.available_seats > 0:
            current_slot.status = 'Available'

        booking.slot_id = new_slot.id
        booking.booking_date = datetime.now().strftime('%Y-%m-%d %H:%M')
        new_slot.available_seats -= 1
        if new_slot.available_seats == 0:
            new_slot.status = 'Full'

        db.session.commit()
        flash('Booking rescheduled successfully.', 'success')
        return redirect(url_for('main.admin_dashboard'))

    return render_template('admin_reschedule.html', booking=booking, exam=exam, available_slots=available_slots)

@main_bp.route('/examiner/dashboard', methods=['GET', 'POST'])
@login_required('Examiner')
def examiner_dashboard():
    examiner = db.get_or_404(User, session['user_id'])
    assignments = ExaminerAssignment.query.filter_by(examiner_id=examiner.id).all()
    assigned_exams = [a.examination for a in assignments]
    today = date.today()
    slot_creation_eligibility = {
        exam.id: {
            'phase': exam.status,
            'window_open': _within_window(today, exam.slot_start, exam.slot_end),
            'eligible': (
                exam.status == 'Slot Creation'
                and _within_window(today, exam.slot_start, exam.slot_end)
            ),
        }
        for exam in assigned_exams
    }
    slot_creation_available = any(
        eligibility['eligible']
        for eligibility in slot_creation_eligibility.values()
    )
    my_slots = ExamSlot.query.filter_by(examiner_id=examiner.id).all()

    slot_ids = [s.id for s in my_slots]
    my_bookings = Booking.query.filter(Booking.slot_id.in_(slot_ids)).all() if slot_ids else []
    active_bookings = [b for b in my_bookings if b.status != 'Cancelled']
    pending_evaluations = [b for b in active_bookings if b.status == 'Booked']

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'update_profile':
            examiner.full_name = request.form.get('full_name', examiner.full_name).strip()
            examiner.department = request.form.get('department', examiner.department).strip()
            examiner.contact = request.form.get('contact', examiner.contact).strip()
            db.session.commit()
            session['full_name'] = examiner.full_name
            flash('Profile updated.', 'success')

        elif action == 'create_slot':
            try:
                exam_id = int(request.form.get('exam_id'))
            except (TypeError, ValueError):
                flash('Examination ID must be a valid number.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))
            exam = db.get_or_404(Examination, exam_id)
            assigned_exam_ids = [e.id for e in assigned_exams]

            if exam.id not in assigned_exam_ids:
                flash('You are not assigned to this examination.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            if exam.status != 'Slot Creation':
                flash('Slot creation is not currently open for this examination.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            if not _within_window(date.today(), exam.slot_start, exam.slot_end):
                flash('Slot creation is outside the configured slot creation window.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            slot_date = request.form.get('slot_date')
            start_time = request.form.get('start_time')
            end_time = request.form.get('end_time')
            try:
                capacity = int(request.form.get('capacity', 1))
            except (TypeError, ValueError):
                flash('Capacity must be a valid whole number.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            if capacity < 1:
                flash('Capacity must be at least 1.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))
            slot_error = _validate_slot_details(exam, slot_date, start_time, end_time)
            if slot_error:
                flash(slot_error, 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            new_slot = ExamSlot(
                exam_id=exam.id,
                examiner_id=examiner.id,
                slot_date=slot_date,
                start_time=start_time,
                end_time=end_time,
                capacity=capacity,
                available_seats=capacity,
                status='Available'
            )
            db.session.add(new_slot)
            db.session.commit()
            flash('Examination slot created.', 'success')

        elif action == 'update_slot':
            try:
                slot_id = int(request.form.get('slot_id'))
            except (TypeError, ValueError):
                flash('Slot ID must be a valid number.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))
            slot = db.get_or_404(ExamSlot, slot_id)
            if slot.examiner_id != examiner.id:
                flash('Unauthorized slot modification.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            exam = slot.examination
            if exam.status != 'Slot Creation':
                flash('Slots cannot be modified once booking starts.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            if not _within_window(date.today(), exam.slot_start, exam.slot_end):
                flash('Slot creation is outside the configured slot creation window.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            try:
                new_capacity = int(request.form.get('capacity', slot.capacity))
            except (TypeError, ValueError):
                flash('Capacity must be a valid whole number.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))
            booked_count = slot.capacity - slot.available_seats
            if new_capacity < booked_count:
                flash('New capacity cannot be less than already booked seats.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            new_slot_date = request.form.get('slot_date', slot.slot_date)
            new_start_time = request.form.get('start_time', slot.start_time)
            new_end_time = request.form.get('end_time', slot.end_time)
            slot_error = _validate_slot_details(exam, new_slot_date, new_start_time, new_end_time)
            if slot_error:
                flash(slot_error, 'danger')
                return redirect(url_for('main.examiner_dashboard'))
            slot.slot_date = new_slot_date
            slot.start_time = new_start_time
            slot.end_time = new_end_time
            slot.available_seats = new_capacity - booked_count
            slot.capacity = new_capacity
            slot.status = 'Full' if slot.available_seats == 0 else 'Available'
            db.session.commit()
            flash('Slot updated.', 'success')

        elif action == 'delete_slot':
            try:
                slot_id = int(request.form.get('slot_id'))
            except (TypeError, ValueError):
                flash('Slot ID must be a valid number.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))
            slot = db.get_or_404(ExamSlot, slot_id)
            if slot.examiner_id != examiner.id:
                flash('Unauthorized slot deletion.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            exam = slot.examination
            if exam.status != 'Slot Creation':
                flash('Slots cannot be deleted once booking starts.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            if not _within_window(date.today(), exam.slot_start, exam.slot_end):
                flash('Slot creation is outside the configured slot creation window.', 'danger')
                return redirect(url_for('main.examiner_dashboard'))

            db.session.delete(slot)
            db.session.commit()
            flash('Slot deleted.', 'info')

        return redirect(url_for('main.examiner_dashboard'))

    return render_template(
        'examiner_dashboard.html',
        examiner=examiner,
        assigned_exams=assigned_exams,
        my_slots=my_slots,
        active_bookings=active_bookings,
        pending_evaluations=pending_evaluations,
        slot_creation_eligibility=slot_creation_eligibility,
        slot_creation_available=slot_creation_available
    )

@main_bp.route('/examiner/evaluate/<int:booking_id>', methods=['GET', 'POST'])
@login_required('Examiner')
def examiner_evaluate(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    slot = booking.slot

    if slot.examiner_id != session['user_id']:
        flash('You can only evaluate students booked into your own slots.', 'danger')
        return redirect(url_for('main.examiner_dashboard'))

    if booking.status == 'Cancelled':
        flash('Cannot evaluate a cancelled booking.', 'danger')
        return redirect(url_for('main.examiner_dashboard'))

    exam = slot.examination
    rubrics = exam.rubrics
    existing_scores = {s.rubric_id: s.marks_obtained for s in booking.scores}

    if request.method == 'POST':
        EvaluationScore.query.filter_by(booking_id=booking.id).delete()
        total_calculated = 0.0

        try:
            if rubrics:
                for r in rubrics:
                    raw_val = float(request.form.get(f'rubric_{r.id}', 0) or 0)
                    if not math.isfinite(raw_val) or raw_val < 0 or raw_val > r.max_marks:
                        db.session.rollback()
                        flash(f'Marks for {r.criterion_name} must be between 0 and {r.max_marks}.', 'danger')
                        return redirect(url_for('main.examiner_evaluate', booking_id=booking.id))
                    score_entry = EvaluationScore(booking_id=booking.id, rubric_id=r.id, marks_obtained=raw_val)
                    db.session.add(score_entry)
                    total_calculated += raw_val
                if total_calculated > exam.max_marks:
                    db.session.rollback()
                    flash(f'Total marks must not exceed {exam.max_marks}.', 'danger')
                    return redirect(url_for('main.examiner_evaluate', booking_id=booking.id))
            else:
                total_calculated = float(request.form.get('direct_marks', 0) or 0)
                if (
                    not math.isfinite(total_calculated)
                    or total_calculated < 0
                    or total_calculated > exam.max_marks
                ):
                    db.session.rollback()
                    flash(f'Total marks must be between 0 and {exam.max_marks}.', 'danger')
                    return redirect(url_for('main.examiner_evaluate', booking_id=booking.id))
        except (ValueError, TypeError):
            db.session.rollback()
            flash('Invalid marks entered. Please enter valid numeric values.', 'danger')
            return redirect(url_for('main.examiner_evaluate', booking_id=booking.id))

        booking.total_marks = round(total_calculated, 2)
        booking.remarks = request.form.get('remarks', '').strip()
        booking.status = 'Completed'
        booking.published = True

        all_slot_bookings = [b for b in slot.bookings if b.status != 'Cancelled']
        if all_slot_bookings and all(b.status == 'Completed' for b in all_slot_bookings):
            slot.status = 'Completed'

        db.session.commit()
        flash('Evaluation submitted and published.', 'success')
        return redirect(url_for('main.examiner_dashboard'))

    return render_template(
        'examiner_evaluate.html',
        booking=booking,
        slot=slot,
        exam=exam,
        rubrics=rubrics,
        existing_scores=existing_scores
    )

@main_bp.route('/student/dashboard', methods=['GET', 'POST'])
@login_required('Student')
def student_dashboard():
    student = db.get_or_404(User, session['user_id'])
    q = request.args.get('q', '').strip()
    exam_type_filter = request.args.get('exam_type', '').strip()

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'update_profile':
            student.full_name = request.form.get('full_name', student.full_name).strip()
            student.department = request.form.get('department', student.department).strip()
            student.contact = request.form.get('contact', student.contact).strip()
            db.session.commit()
            session['full_name'] = student.full_name
            flash('Profile updated.', 'success')

        elif action == 'book_slot':
            try:
                slot_id = int(request.form.get('slot_id'))
            except (TypeError, ValueError):
                flash('Slot ID must be a valid number.', 'danger')
                return redirect(url_for('main.student_dashboard'))
            slot = db.get_or_404(ExamSlot, slot_id)
            exam = slot.examination

            if exam.status != 'Booking Open':
                flash('Slot booking is closed for this examination.', 'danger')
                return redirect(url_for('main.student_dashboard'))

            if not _within_window(date.today(), exam.booking_start, exam.booking_end):
                flash('Slot booking is outside the configured booking window.', 'danger')
                return redirect(url_for('main.student_dashboard'))

            if slot.available_seats <= 0 or slot.status != 'Available':
                flash('This slot is already full or unavailable.', 'danger')
                return redirect(url_for('main.student_dashboard'))

            existing_active = Booking.query.join(ExamSlot).filter(
                Booking.student_id == student.id,
                ExamSlot.exam_id == exam.id,
                Booking.status.in_(['Booked', 'Completed'])
            ).first()

            if existing_active:
                flash('You already have an active or completed booking for this examination.', 'danger')
                return redirect(url_for('main.student_dashboard'))

            booking = Booking(student_id=student.id, slot_id=slot.id, status='Booked')
            slot.available_seats -= 1
            if slot.available_seats == 0:
                slot.status = 'Full'

            db.session.add(booking)
            db.session.commit()
            flash('Examination slot booked successfully.', 'success')

        elif action == 'cancel_booking':
            try:
                booking_id = int(request.form.get('booking_id'))
            except (TypeError, ValueError):
                flash('Booking ID must be a valid number.', 'danger')
                return redirect(url_for('main.student_dashboard'))
            booking = db.get_or_404(Booking, booking_id)

            if booking.student_id != student.id:
                flash('Unauthorized action.', 'danger')
                return redirect(url_for('main.student_dashboard'))

            slot = booking.slot
            exam = slot.examination

            if exam.status != 'Booking Open' or booking.status != 'Booked':
                flash('Bookings can only be cancelled while the booking window is open.', 'danger')
                return redirect(url_for('main.student_dashboard'))

            if not _within_window(date.today(), exam.booking_start, exam.booking_end):
                flash('Booking cancellation is outside the configured booking window.', 'danger')
                return redirect(url_for('main.student_dashboard'))

            booking.status = 'Cancelled'
            slot.available_seats += 1
            if slot.status == 'Full' and slot.available_seats > 0:
                slot.status = 'Available'

            db.session.commit()
            flash('Booking cancelled.', 'info')

        return redirect(url_for('main.student_dashboard'))

    exam_query = Examination.query.join(Course)
    if q:
        exam_query = exam_query.filter(
            (Examination.name.ilike(f'%{q}%')) | (Course.name.ilike(f'%{q}%')) | (Course.code.ilike(f'%{q}%'))
        )
    if exam_type_filter:
        exam_query = exam_query.filter(Examination.exam_type == exam_type_filter)

    exams = exam_query.all()
    today = date.today()
    booking_eligibility = {
        exam.id: {
            'phase': exam.status,
            'window_open': _within_window(today, exam.booking_start, exam.booking_end),
            'eligible': (
                exam.status == 'Booking Open'
                and _within_window(today, exam.booking_start, exam.booking_end)
            ),
        }
        for exam in Examination.query.all()
    }
    my_bookings = Booking.query.filter_by(student_id=student.id).order_by(Booking.id.desc()).all()
    upcoming_bookings = [b for b in my_bookings if b.status == 'Booked']
    completed_bookings = [b for b in my_bookings if b.status == 'Completed' and b.published]

    booked_exam_ids = [b.slot.exam_id for b in my_bookings if b.status in ['Booked', 'Completed']]
    available_slots_count = sum(
        len([s for s in exam.slots if s.status == 'Available' and s.available_seats > 0])
        for exam in exams
        if booking_eligibility.get(exam.id, {}).get('eligible')
    )

    return render_template(
        'student_dashboard.html',
        student=student,
        exams=exams,
        my_bookings=my_bookings,
        upcoming_bookings=upcoming_bookings,
        completed_bookings=completed_bookings,
        booked_exam_ids=booked_exam_ids,
        available_slots_count=available_slots_count,
        q=q,
        exam_type_filter=exam_type_filter,
        booking_eligibility=booking_eligibility
    )

@main_bp.route('/student/scorecard/<int:booking_id>')
@login_required()
def student_scorecard(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    user_id = session.get('user_id')
    role = session.get('role')
    if role == 'Student' and booking.student_id != user_id:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('main.student_dashboard'))
    if role == 'Examiner' and booking.slot.examiner_id != user_id:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('main.examiner_dashboard'))
    if not booking.published and role == 'Student':
        flash('Results have not been published yet.', 'warning')
        return redirect(url_for('main.student_dashboard'))
    return render_template('scorecard.html', booking=booking)