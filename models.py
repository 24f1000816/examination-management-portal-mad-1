from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    role = db.Column(db.String(20), nullable=False)
    department = db.Column(db.String(100), nullable=True)
    contact = db.Column(db.String(30), nullable=True)
    status = db.Column(db.String(20), default='Active')

    slots = db.relationship('ExamSlot', backref='examiner', lazy=True, foreign_keys='ExamSlot.examiner_id')
    bookings = db.relationship('Booking', backref='student', lazy=True, foreign_keys='Booking.student_id')

class Course(db.Model):
    __tablename__ = 'courses'
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default='Active')

    exams = db.relationship('Examination', backref='course', cascade='all, delete-orphan', lazy=True)

class Examination(db.Model):
    __tablename__ = 'examinations'
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('courses.id'), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    exam_type = db.Column(db.String(50), nullable=False)
    duration = db.Column(db.Integer, nullable=False)
    max_marks = db.Column(db.Float, nullable=False)
    slot_start = db.Column(db.String(20), nullable=True)
    slot_end = db.Column(db.String(20), nullable=True)
    booking_start = db.Column(db.String(20), nullable=True)
    booking_end = db.Column(db.String(20), nullable=True)
    status = db.Column(db.String(30), default='Draft')

    rubrics = db.relationship('ExamRubric', backref='examination', cascade='all, delete-orphan', lazy=True)
    slots = db.relationship('ExamSlot', backref='examination', cascade='all, delete-orphan', lazy=True)
    assignments = db.relationship('ExaminerAssignment', backref='examination', cascade='all, delete-orphan', lazy=True)

class ExaminerAssignment(db.Model):
    __tablename__ = 'examiner_assignments'
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('examinations.id'), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    examiner_user = db.relationship('User', foreign_keys=[examiner_id])

class ExamRubric(db.Model):
    __tablename__ = 'exam_rubrics'
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('examinations.id'), nullable=False)
    criterion_name = db.Column(db.String(100), nullable=False)
    max_marks = db.Column(db.Float, nullable=False)
    weightage = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text, nullable=True)

class ExamSlot(db.Model):
    __tablename__ = 'exam_slots'
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('examinations.id'), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    slot_date = db.Column(db.String(20), nullable=False)
    start_time = db.Column(db.String(10), nullable=False)
    end_time = db.Column(db.String(10), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    available_seats = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default='Available')

    bookings = db.relationship('Booking', backref='slot', cascade='all, delete-orphan', lazy=True)

class Booking(db.Model):
    __tablename__ = 'bookings'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    slot_id = db.Column(db.Integer, db.ForeignKey('exam_slots.id'), nullable=False)
    booking_date = db.Column(db.String(30), default=lambda: datetime.now().strftime('%Y-%m-%d %H:%M'))
    status = db.Column(db.String(20), default='Booked')
    total_marks = db.Column(db.Float, nullable=True)
    remarks = db.Column(db.Text, nullable=True)
    published = db.Column(db.Boolean, default=False)

    scores = db.relationship('EvaluationScore', backref='booking', cascade='all, delete-orphan', lazy=True)

class EvaluationScore(db.Model):
    __tablename__ = 'evaluation_scores'
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('bookings.id'), nullable=False)
    rubric_id = db.Column(db.Integer, db.ForeignKey('exam_rubrics.id'), nullable=False)
    marks_obtained = db.Column(db.Float, nullable=False)
    rubric = db.relationship('ExamRubric', foreign_keys=[rubric_id])