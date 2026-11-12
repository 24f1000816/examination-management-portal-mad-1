from functools import wraps
from flask import Blueprint, jsonify, request, session
from models import db, User, Course, Examination, ExamSlot, Booking

api_bp = Blueprint('api', __name__)

def admin_api_required(fn):
    @wraps(fn)
    def decorated(*args, **kwargs):
        if session.get('role') != 'Admin':
            return jsonify({'error': 'Admin authentication required'}), 401
        return fn(*args, **kwargs)
    return decorated

@api_bp.route('/examinations', methods=['GET', 'POST'])
@admin_api_required
def api_examinations():
    if request.method == 'GET':
        exams = Examination.query.all()
        data = []
        for e in exams:
            data.append({
                'id': e.id,
                'course_id': e.course_id,
                'course_name': e.course.name,
                'name': e.name,
                'exam_type': e.exam_type,
                'duration': e.duration,
                'max_marks': e.max_marks,
                'status': e.status
            })
        return jsonify(data), 200

    payload = request.get_json(silent=True) or {}
    try:
        course_id = int(payload['course_id'])
        duration = int(payload.get('duration', 30))
        max_marks = float(payload.get('max_marks', 100.0))
    except (KeyError, TypeError, ValueError):
        return jsonify({'error': 'course_id, duration, and max_marks must be valid numbers'}), 400

    if not db.session.get(Course, course_id):
        return jsonify({'error': 'Course not found'}), 404
    if not payload.get('name') or duration < 1 or max_marks <= 0:
        return jsonify({'error': 'name is required and numeric values must be positive'}), 400

    new_exam = Examination(
        course_id=course_id,
        name=str(payload['name']).strip(),
        exam_type=payload.get('exam_type', 'Viva'),
        duration=duration,
        max_marks=max_marks,
        status=payload.get('status', 'Draft')
    )
    db.session.add(new_exam)
    db.session.commit()
    return jsonify({'message': 'Examination created', 'id': new_exam.id}), 201

@api_bp.route('/examinations/<int:exam_id>', methods=['GET', 'PUT', 'DELETE'])
@admin_api_required
def api_examination_detail(exam_id):
    exam = db.get_or_404(Examination, exam_id)

    if request.method == 'GET':
        return jsonify({
            'id': exam.id,
            'course_id': exam.course_id,
            'name': exam.name,
            'exam_type': exam.exam_type,
            'duration': exam.duration,
            'max_marks': exam.max_marks,
            'status': exam.status
        }), 200

    if request.method == 'PUT':
        payload = request.get_json(silent=True) or {}
        exam.name = payload.get('name', exam.name)
        exam.status = payload.get('status', exam.status)
        exam.max_marks = payload.get('max_marks', exam.max_marks)
        db.session.commit()
        return jsonify({'message': 'Examination updated'}), 200

    db.session.delete(exam)
    db.session.commit()
    return jsonify({'message': 'Examination deleted'}), 200

@api_bp.route('/slots', methods=['GET'])
@admin_api_required
def api_slots():
    slots = ExamSlot.query.all()
    return jsonify([{
        'id': s.id,
        'exam_id': s.exam_id,
        'exam_name': s.examination.name,
        'examiner_id': s.examiner_id,
        'examiner_name': s.examiner.full_name,
        'date': s.slot_date,
        'start_time': s.start_time,
        'end_time': s.end_time,
        'capacity': s.capacity,
        'available_seats': s.available_seats,
        'status': s.status
    } for s in slots]), 200

@api_bp.route('/bookings', methods=['GET'])
@admin_api_required
def api_bookings():
    bookings = Booking.query.all()
    return jsonify([{
        'id': b.id,
        'student_id': b.student_id,
        'student_name': b.student.full_name,
        'slot_id': b.slot_id,
        'exam_name': b.slot.examination.name,
        'booking_date': b.booking_date,
        'status': b.status,
        'total_marks': b.total_marks,
        'remarks': b.remarks
    } for b in bookings]), 200

@api_bp.route('/users', methods=['GET'])
@admin_api_required
def api_users():
    role = request.args.get('role')
    query = User.query
    if role:
        query = query.filter_by(role=role)
    users = query.all()
    return jsonify([{
        'id': u.id,
        'username': u.username,
        'full_name': u.full_name,
        'email': u.email,
        'role': u.role,
        'department': u.department,
        'status': u.status
    } for u in users]), 200