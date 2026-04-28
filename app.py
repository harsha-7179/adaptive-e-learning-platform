import os
import json
from datetime import date, datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import mysql.connector
from mysql.connector import pooling
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from config import Config

app = Flask(__name__)
app.config.from_object(Config)

# MySQL Connection Pool
db_pool = pooling.MySQLConnectionPool(
    pool_name="edupool",
    pool_size=5,
    host=Config.MYSQL_HOST,
    user=Config.MYSQL_USER,
    password=Config.MYSQL_PASSWORD,
    database=Config.MYSQL_DB
)

def get_db():
    conn = db_pool.get_connection()
    cur = conn.cursor(dictionary=True)
    return conn, cur

os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login first.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def faculty_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get('role') != 'faculty':
            flash('Access denied. Faculty only.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated

def student_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get('role') != 'student':
            flash('Access denied. Students only.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated

@app.context_processor
def inject_user():
    if 'user_id' in session:
        return {
            'current_user': {
                'id': session['user_id'],
                'name': session['full_name'],
                'role': session['role'],
                'email': session.get('email', '')
            }
        }
    return {'current_user': None}

@app.context_processor
def inject_unread_count():
    count = 0
    if 'user_id' in session:
        try:
            conn, cur = get_db()
            cur.execute("SELECT COUNT(*) as cnt FROM messages WHERE receiver_id = %s AND is_read = 0", (session['user_id'],))
            result = cur.fetchone()
            count = result['cnt'] if result else 0
            cur.close()
            conn.close()
        except Exception:
            pass
    return {'unread_message_count': count}

@app.context_processor
def inject_notification_count():
    ncount = 0
    if 'user_id' in session:
        try:
            conn, cur = get_db()
            cur.execute("SELECT COUNT(*) as cnt FROM notifications WHERE user_id = %s AND is_read = 0", (session['user_id'],))
            result = cur.fetchone()
            ncount = result['cnt'] if result else 0
            cur.close()
            conn.close()
        except Exception:
            pass
    return {'unread_notification_count': ncount}

# Load quiz data
with open(os.path.join(os.path.dirname(__file__), 'aptitude_quiz.json'), 'r') as f:
    QUIZ_DATA = json.load(f)

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        if not email or not password:
            flash('Please fill in all fields.', 'danger')
            return render_template('login.html')
        conn, cur = get_db()
        cur.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cur.fetchone()
        cur.close()
        conn.close()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['full_name'] = user['full_name']
            session['role'] = user['role']
            session['email'] = user['email']
            flash('Welcome back, ' + user['full_name'] + '!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password.', 'danger')
    return render_template('login.html')

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')
        if not email or not new_password or not confirm_password:
            flash('Please fill in all fields.', 'danger')
            return render_template('forgot_password.html')
        if new_password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return render_template('forgot_password.html')
        if len(new_password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return render_template('forgot_password.html')
        conn, cur = get_db()
        cur.execute("SELECT id FROM users WHERE email = %s", (email,))
        user = cur.fetchone()
        if not user:
            flash('No account found with that email.', 'danger')
            cur.close()
            conn.close()
            return render_template('forgot_password.html')
        hashed = generate_password_hash(new_password)
        cur.execute("UPDATE users SET password_hash = %s WHERE id = %s", (hashed, user['id']))
        conn.commit()
        cur.close()
        conn.close()
        flash('Password reset successful! Please login with your new password.', 'success')
        return redirect(url_for('login'))
    return render_template('forgot_password.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        role = request.form.get('role', 'student')
        if not all([full_name, email, password, confirm]):
            flash('Please fill in all fields.', 'danger')
            return render_template('register.html')
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return render_template('register.html')
        if role not in ('student', 'faculty'):
            flash('Invalid role selected.', 'danger')
            return render_template('register.html')
        conn, cur = get_db()
        cur.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cur.fetchone():
            flash('Email already registered.', 'danger')
            cur.close()
            conn.close()
            return render_template('register.html')
        hashed = generate_password_hash(password)
        cur.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, %s)", (full_name, email, hashed, role))
        conn.commit()
        cur.close()
        conn.close()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    conn, cur = get_db()
    if session['role'] == 'faculty':
        cur.execute("SELECT * FROM courses WHERE faculty_id = %s ORDER BY created_at DESC", (session['user_id'],))
        courses = cur.fetchall()
        for course in courses:
            cur.execute("SELECT COUNT(*) as cnt FROM enrollments WHERE course_id = %s", (course['id'],))
            course['student_count'] = cur.fetchone()['cnt']
        cur.close()
        conn.close()
        return render_template('faculty_dashboard.html', courses=courses)
    else:
        cur.execute("""
            SELECT c.*, u.full_name as faculty_name
            FROM courses c
            JOIN enrollments e ON c.id = e.course_id
            JOIN users u ON c.faculty_id = u.id
            WHERE e.student_id = %s
            ORDER BY e.enrolled_at DESC
        """, (session['user_id'],))
        enrolled = cur.fetchall()
        cur.execute("""
            SELECT c.*, u.full_name as faculty_name,
            (SELECT COUNT(*) FROM enrollments WHERE course_id = c.id) as student_count
            FROM courses c
            JOIN users u ON c.faculty_id = u.id
            WHERE c.id NOT IN (SELECT course_id FROM enrollments WHERE student_id = %s)
            ORDER BY c.created_at DESC
        """, (session['user_id'],))
        available = cur.fetchall()
        cur.close()
        conn.close()
        return render_template('student_dashboard.html', enrolled=enrolled, available=available)

@app.route('/course/create', methods=['GET', 'POST'])
@login_required
@faculty_required
def create_course():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', '').strip()
        if not title:
            flash('Course title is required.', 'danger')
            return render_template('create_course.html')
        conn, cur = get_db()
        cur.execute("INSERT INTO courses (title, description, category, faculty_id) VALUES (%s, %s, %s, %s)", (title, description, category, session['user_id']))
        conn.commit()
        cur.close()
        conn.close()
        flash('Course created successfully!', 'success')
        return redirect(url_for('dashboard'))
    return render_template('create_course.html')

@app.route('/course/<int:course_id>')
@login_required
def view_course(course_id):
    conn, cur = get_db()
    cur.execute("SELECT c.*, u.full_name as faculty_name FROM courses c JOIN users u ON c.faculty_id = u.id WHERE c.id = %s", (course_id,))
    course = cur.fetchone()
    if not course:
        flash('Course not found.', 'danger')
        cur.close()
        conn.close()
        return redirect(url_for('dashboard'))
    is_faculty = (course['faculty_id'] == session['user_id'])
    is_enrolled = False
    if not is_faculty:
        cur.execute("SELECT id FROM enrollments WHERE student_id = %s AND course_id = %s", (session['user_id'], course_id))
        is_enrolled = cur.fetchone() is not None
    if not is_faculty and not is_enrolled:
        flash('You need to enroll in this course first.', 'warning')
        cur.close()
        conn.close()
        return redirect(url_for('dashboard'))
    cur.execute("SELECT * FROM lessons WHERE course_id = %s ORDER BY order_num", (course_id,))
    lessons = cur.fetchall()
    cur.execute("SELECT * FROM assignments WHERE course_id = %s ORDER BY due_date", (course_id,))
    assignments = cur.fetchall()
    cur.execute("SELECT a.*, u.full_name as author FROM announcements a JOIN users u ON a.faculty_id = u.id WHERE a.course_id = %s ORDER BY a.created_at DESC", (course_id,))
    announcements = cur.fetchall()
    cur.execute("SELECT COUNT(*) as cnt FROM enrollments WHERE course_id = %s", (course_id,))
    student_count = cur.fetchone()['cnt']
    students = []
    if is_faculty:
        cur.execute("SELECT u.id, u.full_name, u.email FROM users u JOIN enrollments e ON u.id = e.student_id WHERE e.course_id = %s", (course_id,))
        students = cur.fetchall()
    cur.execute("SELECT * FROM scheduled_classes WHERE course_id = %s ORDER BY class_date DESC, start_time DESC", (course_id,))
    scheduled_classes = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('course_detail.html', course=course, lessons=lessons, assignments=assignments, announcements=announcements, is_faculty=is_faculty, student_count=student_count, students=students, scheduled_classes=scheduled_classes)

@app.route('/course/<int:course_id>/enroll')
@login_required
@student_required
def enroll_course(course_id):
    conn, cur = get_db()
    cur.execute("SELECT c.*, u.full_name as faculty_name FROM courses c JOIN users u ON c.faculty_id = u.id WHERE c.id = %s", (course_id,))
    course = cur.fetchone()
    if not course:
        flash('Course not found.', 'danger')
        cur.close()
        conn.close()
        return redirect(url_for('dashboard'))
    cur.execute("SELECT id FROM enrollments WHERE student_id = %s AND course_id = %s", (session['user_id'], course_id))
    if cur.fetchone():
        flash('Already enrolled.', 'info')
    else:
        cur.execute("INSERT INTO enrollments (student_id, course_id) VALUES (%s, %s)", (session['user_id'], course_id))
        conn.commit()
        # Notify faculty about new enrollment
        cur.execute("INSERT INTO notifications (user_id, title, message, type, link) VALUES (%s, %s, %s, 'general', %s)",
                   (course['faculty_id'],
                    f"New Student Enrolled!",
                    f"{session['full_name']} has enrolled in your course '{course['title']}'",
                    url_for('view_course', course_id=course_id)))
        conn.commit()
        flash('Enrolled successfully!', 'success')
    cur.close()
    conn.close()
    return redirect(url_for('view_course', course_id=course_id))

@app.route('/course/<int:course_id>/unenroll')
@login_required
@student_required
def unenroll_course(course_id):
    conn, cur = get_db()
    cur.execute("DELETE FROM enrollments WHERE student_id = %s AND course_id = %s", (session['user_id'], course_id))
    conn.commit()
    cur.close()
    conn.close()
    flash('Unenrolled from course.', 'info')
    return redirect(url_for('dashboard'))

@app.route('/course/<int:course_id>/lesson/add', methods=['GET', 'POST'])
@login_required
@faculty_required
def add_lesson(course_id):
    conn, cur = get_db()
    cur.execute("SELECT * FROM courses WHERE id = %s AND faculty_id = %s", (course_id, session['user_id']))
    course = cur.fetchone()
    if not course:
        flash('Access denied.', 'danger')
        cur.close()
        conn.close()
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        video_url = request.form.get('video_url', '').strip()
        order_num = request.form.get('order_num', 0, type=int)
        if not title:
            flash('Lesson title is required.', 'danger')
            cur.close()
            conn.close()
            return render_template('add_lesson.html', course=course)
        cur.execute("INSERT INTO lessons (course_id, title, content, video_url, order_num) VALUES (%s, %s, %s, %s, %s)", (course_id, title, content, video_url or None, order_num))
        conn.commit()
        cur.close()
        conn.close()
        flash('Lesson added!', 'success')
        return redirect(url_for('view_course', course_id=course_id))
    cur.close()
    conn.close()
    return render_template('add_lesson.html', course=course)

@app.route('/course/<int:course_id>/assignment/add', methods=['GET', 'POST'])
@login_required
@faculty_required
def add_assignment(course_id):
    conn, cur = get_db()
    cur.execute("SELECT * FROM courses WHERE id = %s AND faculty_id = %s", (course_id, session['user_id']))
    course = cur.fetchone()
    if not course:
        flash('Access denied.', 'danger')
        cur.close()
        conn.close()
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        due_date = request.form.get('due_date', '').strip()
        max_marks = request.form.get('max_marks', 100, type=int)
        if not title:
            flash('Assignment title is required.', 'danger')
            cur.close()
            conn.close()
            return render_template('add_assignment.html', course=course)
        cur.execute("INSERT INTO assignments (course_id, title, description, due_date, max_marks) VALUES (%s, %s, %s, %s, %s)", (course_id, title, description, due_date or None, max_marks))
        conn.commit()
        cur.close()
        conn.close()
        flash('Assignment added!', 'success')
        return redirect(url_for('view_course', course_id=course_id))
    cur.close()
    conn.close()
    return render_template('add_assignment.html', course=course)

@app.route('/assignment/<int:assignment_id>/submit', methods=['POST'])
@login_required
@student_required
def submit_assignment(assignment_id):
    content = request.form.get('content', '').strip()
    conn, cur = get_db()
    cur.execute("SELECT * FROM assignments WHERE id = %s", (assignment_id,))
    assignment = cur.fetchone()
    if not assignment:
        flash('Assignment not found.', 'danger')
        cur.close()
        conn.close()
        return redirect(url_for('dashboard'))
    cur.execute("SELECT id FROM submissions WHERE assignment_id = %s AND student_id = %s", (assignment_id, session['user_id']))
    existing = cur.fetchone()
    if existing:
        cur.execute("UPDATE submissions SET content = %s, submitted_at = NOW() WHERE id = %s", (content, existing['id']))
    else:
        cur.execute("INSERT INTO submissions (assignment_id, student_id, content) VALUES (%s, %s, %s)", (assignment_id, session['user_id'], content))
    conn.commit()
    cur.close()
    conn.close()
    flash('Assignment submitted!', 'success')
    return redirect(url_for('view_course', course_id=assignment['course_id']))

@app.route('/assignment/<int:assignment_id>/submissions')
@login_required
@faculty_required
def view_submissions(assignment_id):
    conn, cur = get_db()
    cur.execute("SELECT a.*, c.title as course_title, c.faculty_id FROM assignments a JOIN courses c ON a.course_id = c.id WHERE a.id = %s", (assignment_id,))
    assignment = cur.fetchone()
    if not assignment or assignment['faculty_id'] != session['user_id']:
        flash('Access denied.', 'danger')
        cur.close()
        conn.close()
        return redirect(url_for('dashboard'))
    cur.execute("SELECT s.*, u.full_name, u.email FROM submissions s JOIN users u ON s.student_id = u.id WHERE s.assignment_id = %s ORDER BY s.submitted_at DESC", (assignment_id,))
    submissions = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('submissions.html', assignment=assignment, submissions=submissions)

@app.route('/submission/<int:submission_id>/grade', methods=['POST'])
@login_required
@faculty_required
def grade_submission(submission_id):
    grade = request.form.get('grade', type=int)
    feedback = request.form.get('feedback', '').strip()
    conn, cur = get_db()
    cur.execute("UPDATE submissions SET grade = %s, feedback = %s WHERE id = %s", (grade, feedback, submission_id))
    conn.commit()
    cur.execute("SELECT assignment_id FROM submissions WHERE id = %s", (submission_id,))
    sub = cur.fetchone()
    cur.close()
    conn.close()
    flash('Grade saved!', 'success')
    if sub:
        return redirect(url_for('view_submissions', assignment_id=sub['assignment_id']))
    return redirect(url_for('dashboard'))

@app.route('/course/<int:course_id>/announce', methods=['POST'])
@login_required
@faculty_required
def add_announcement(course_id):
    title = request.form.get('title', '').strip()
    content = request.form.get('content', '').strip()
    if not title or not content:
        flash('Title and content are required.', 'danger')
        return redirect(url_for('view_course', course_id=course_id))
    conn, cur = get_db()
    cur.execute("INSERT INTO announcements (course_id, faculty_id, title, content) VALUES (%s, %s, %s, %s)", (course_id, session['user_id'], title, content))
    conn.commit()
    cur.close()
    conn.close()
    flash('Announcement posted!', 'success')
    return redirect(url_for('view_course', course_id=course_id))

@app.route('/chat')
@login_required
def chat():
    conn, cur = get_db()
    cur.execute("SELECT DISTINCT CASE WHEN sender_id = %s THEN receiver_id ELSE sender_id END as other_id FROM messages WHERE sender_id = %s OR receiver_id = %s", (session['user_id'], session['user_id'], session['user_id']))
    chat_user_ids = [row['other_id'] for row in cur.fetchall()]
    if session['role'] == 'student':
        cur.execute("SELECT DISTINCT c.faculty_id as uid FROM courses c JOIN enrollments e ON c.id = e.course_id WHERE e.student_id = %s", (session['user_id'],))
    else:
        cur.execute("SELECT DISTINCT e.student_id as uid FROM enrollments e JOIN courses c ON e.course_id = c.id WHERE c.faculty_id = %s", (session['user_id'],))
    for row in cur.fetchall():
        if row['uid'] not in chat_user_ids and row['uid'] != session['user_id']:
            chat_user_ids.append(row['uid'])
    contacts = []
    for uid in chat_user_ids:
        cur.execute("SELECT id, full_name, role FROM users WHERE id = %s", (uid,))
        u = cur.fetchone()
        if u:
            cur.execute("SELECT content, created_at, sender_id FROM messages WHERE (sender_id = %s AND receiver_id = %s) OR (sender_id = %s AND receiver_id = %s) ORDER BY created_at DESC LIMIT 1", (session['user_id'], uid, uid, session['user_id']))
            last = cur.fetchone()
            cur.execute("SELECT COUNT(*) as cnt FROM messages WHERE sender_id = %s AND receiver_id = %s AND is_read = 0", (uid, session['user_id']))
            unread = cur.fetchone()['cnt']
            contacts.append({'id': u['id'], 'name': u['full_name'], 'role': u['role'], 'last_message': last['content'][:50] if last else '', 'last_time': last['created_at'] if last else None, 'unread': unread})
    contacts.sort(key=lambda x: x['last_time'] or '', reverse=True)
    cur.close()
    conn.close()
    return render_template('chat.html', contacts=contacts)

@app.route('/chat/<int:user_id>')
@login_required
def chat_with(user_id):
    conn, cur = get_db()
    cur.execute("SELECT id, full_name, role FROM users WHERE id = %s", (user_id,))
    other = cur.fetchone()
    if not other:
        flash('User not found.', 'danger')
        cur.close()
        conn.close()
        return redirect(url_for('chat'))
    cur.execute("UPDATE messages SET is_read = 1 WHERE sender_id = %s AND receiver_id = %s", (user_id, session['user_id']))
    conn.commit()
    cur.execute("SELECT m.*, u.full_name as sender_name FROM messages m JOIN users u ON m.sender_id = u.id WHERE (m.sender_id = %s AND m.receiver_id = %s) OR (m.sender_id = %s AND m.receiver_id = %s) ORDER BY m.created_at ASC", (session['user_id'], user_id, user_id, session['user_id']))
    messages = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('chat_conversation.html', other=other, messages=messages)

@app.route('/chat/<int:user_id>/send', methods=['POST'])
@login_required
def send_message(user_id):
    content = request.form.get('content', '').strip()
    if not content:
        return redirect(url_for('chat_with', user_id=user_id))
    conn, cur = get_db()
    cur.execute("INSERT INTO messages (sender_id, receiver_id, content) VALUES (%s, %s, %s)", (session['user_id'], user_id, content))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('chat_with', user_id=user_id))

@app.route('/api/messages/<int:user_id>')
@login_required
def api_get_messages(user_id):
    conn, cur = get_db()
    cur.execute("UPDATE messages SET is_read = 1 WHERE sender_id = %s AND receiver_id = %s", (user_id, session['user_id']))
    conn.commit()
    cur.execute("SELECT m.*, u.full_name as sender_name FROM messages m JOIN users u ON m.sender_id = u.id WHERE (m.sender_id = %s AND m.receiver_id = %s) OR (m.sender_id = %s AND m.receiver_id = %s) ORDER BY m.created_at ASC", (session['user_id'], user_id, user_id, session['user_id']))
    messages = cur.fetchall()
    cur.close()
    conn.close()
    result = []
    for msg in messages:
        result.append({'id': msg['id'], 'sender_id': msg['sender_id'], 'sender_name': msg['sender_name'], 'content': msg['content'], 'created_at': msg['created_at'].strftime('%I:%M %p'), 'is_mine': msg['sender_id'] == session['user_id']})
    return jsonify(result)

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    conn, cur = get_db()
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        phone = request.form.get('phone', '').strip()
        bio = request.form.get('bio', '').strip()
        if full_name:
            cur.execute("UPDATE users SET full_name = %s, phone = %s, bio = %s WHERE id = %s", (full_name, phone, bio, session['user_id']))
            conn.commit()
            session['full_name'] = full_name
            flash('Profile updated!', 'success')
    cur.execute("SELECT * FROM users WHERE id = %s", (session['user_id'],))
    user = cur.fetchone()
    cur.close()
    conn.close()
    return render_template('profile.html', user=user)

@app.route('/courses')
@login_required
def browse_courses():
    search = request.args.get('search', '').strip()
    category = request.args.get('category', '').strip()
    conn, cur = get_db()
    query = "SELECT c.*, u.full_name as faculty_name, (SELECT COUNT(*) FROM enrollments WHERE course_id = c.id) as student_count FROM courses c JOIN users u ON c.faculty_id = u.id WHERE 1=1"
    params = []
    if search:
        query += " AND (c.title LIKE %s OR c.description LIKE %s)"
        params.extend(['%' + search + '%', '%' + search + '%'])
    if category:
        query += " AND c.category = %s"
        params.append(category)
    query += " ORDER BY c.created_at DESC"
    cur.execute(query, params)
    courses = cur.fetchall()
    cur.execute("SELECT DISTINCT category FROM courses WHERE category IS NOT NULL AND category != ''")
    categories = [row['category'] for row in cur.fetchall()]
    if session['role'] == 'student':
        cur.execute("SELECT course_id FROM enrollments WHERE student_id = %s", (session['user_id'],))
        enrolled_ids = [row['course_id'] for row in cur.fetchall()]
    else:
        enrolled_ids = []
    cur.close()
    conn.close()
    return render_template('courses.html', courses=courses, categories=categories, search=search, selected_category=category, enrolled_ids=enrolled_ids)

# ============================================
# Schedule Classes
# ============================================
@app.route('/course/<int:course_id>/schedule', methods=['GET', 'POST'])
@login_required
@faculty_required
def schedule_class(course_id):
    conn, cur = get_db()
    cur.execute("SELECT * FROM courses WHERE id = %s AND faculty_id = %s", (course_id, session['user_id']))
    course = cur.fetchone()
    if not course:
        flash('Access denied.', 'danger')
        cur.close()
        conn.close()
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        class_date = request.form.get('class_date', '').strip()
        start_time = request.form.get('start_time', '').strip()
        end_time = request.form.get('end_time', '').strip()
        meeting_link = request.form.get('meeting_link', '').strip()
        if not title or not class_date or not start_time or not end_time:
            flash('Please fill in all required fields.', 'danger')
            cur.close()
            conn.close()
            return render_template('schedule_class.html', course=course)
        cur.execute("INSERT INTO scheduled_classes (course_id, faculty_id, title, description, class_date, start_time, end_time, meeting_link) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (course_id, session['user_id'], title, description, class_date, start_time, end_time, meeting_link or None))
        conn.commit()
        # Send notifications to all enrolled students
        cur.execute("SELECT student_id FROM enrollments WHERE course_id = %s", (course_id,))
        students = cur.fetchall()
        for s in students:
            cur.execute("INSERT INTO notifications (user_id, title, message, type, link) VALUES (%s, %s, %s, 'class', %s)",
                       (s['student_id'],
                        f"New Class: {title}",
                        f"{session['full_name']} scheduled a class for {course['title']} on {class_date} from {start_time} to {end_time}",
                        url_for('view_course', course_id=course_id)))
        conn.commit()
        cur.close()
        conn.close()
        flash('Class scheduled and students notified!', 'success')
        return redirect(url_for('view_course', course_id=course_id))
    cur.close()
    conn.close()
    return render_template('schedule_class.html', course=course)

# ============================================
# Notifications
# ============================================
@app.route('/notifications')
@login_required
def notifications():
    conn, cur = get_db()
    cur.execute("SELECT * FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 50", (session['user_id'],))
    notifs = cur.fetchall()
    # Mark all as read
    cur.execute("UPDATE notifications SET is_read = 1 WHERE user_id = %s AND is_read = 0", (session['user_id'],))
    conn.commit()
    cur.close()
    conn.close()
    return render_template('notifications.html', notifications=notifs)

# ============================================
# Daily Aptitude Quiz
# ============================================
@app.route('/quiz')
@login_required
@student_required
def quiz():
    today = date.today().isoformat()
    conn, cur = get_db()
    cur.execute("SELECT * FROM quiz_attempts WHERE student_id = %s AND quiz_date = %s", (session['user_id'], today))
    attempt = cur.fetchone()
    cur.close()
    conn.close()
    if attempt:
        return render_template('quiz_result.html', attempt=attempt, quiz=QUIZ_DATA)
    return render_template('quiz.html', quiz=QUIZ_DATA)

@app.route('/quiz/submit', methods=['POST'])
@login_required
@student_required
def submit_quiz():
    today = date.today().isoformat()
    conn, cur = get_db()
    cur.execute("SELECT id FROM quiz_attempts WHERE student_id = %s AND quiz_date = %s", (session['user_id'], today))
    if cur.fetchone():
        flash('You already completed today\'s quiz!', 'info')
        cur.close()
        conn.close()
        return redirect(url_for('quiz'))
    questions = QUIZ_DATA['questions']
    total = len(questions)
    score = 0
    answers = {}
    for q in questions:
        selected = request.form.get(f'q_{q["id"]}', None)
        if selected is not None:
            selected = int(selected)
            answers[str(q['id'])] = selected
            if selected == q['correct']:
                score += 1
        else:
            answers[str(q['id'])] = -1
    cur.execute("INSERT INTO quiz_attempts (student_id, quiz_date, score, total, answers) VALUES (%s, %s, %s, %s, %s)",
               (session['user_id'], today, score, total, json.dumps(answers)))
    conn.commit()
    cur.close()
    conn.close()
    flash(f'Quiz completed! You scored {score}/{total}', 'success')
    return redirect(url_for('quiz'))

# ============================================
# Quiz Analytics (Faculty)
# ============================================
@app.route('/quiz-analytics')
@login_required
@faculty_required
def quiz_analytics():
    conn, cur = get_db()
    # Get all students enrolled in faculty's courses
    cur.execute("""
        SELECT DISTINCT u.id, u.full_name, u.email
        FROM users u
        JOIN enrollments e ON u.id = e.student_id
        JOIN courses c ON e.course_id = c.id
        WHERE c.faculty_id = %s
        ORDER BY u.full_name
    """, (session['user_id'],))
    students = cur.fetchall()
    # Get quiz stats for each student
    for student in students:
        cur.execute("SELECT COUNT(*) as attempts, COALESCE(AVG(score), 0) as avg_score, COALESCE(MAX(score), 0) as best_score, COALESCE(SUM(total), 0) as total_qs FROM quiz_attempts WHERE student_id = %s", (student['id'],))
        stats = cur.fetchone()
        student['attempts'] = stats['attempts']
        student['avg_score'] = round(float(stats['avg_score']), 1)
        student['best_score'] = stats['best_score']
        # Get last 7 attempts
        cur.execute("SELECT quiz_date, score, total FROM quiz_attempts WHERE student_id = %s ORDER BY quiz_date DESC LIMIT 7", (student['id'],))
        student['recent'] = cur.fetchall()
    # Overall stats
    cur.execute("""
        SELECT COUNT(DISTINCT qa.student_id) as active_students,
               COUNT(*) as total_attempts,
               COALESCE(AVG(qa.score), 0) as overall_avg
        FROM quiz_attempts qa
        JOIN enrollments e ON qa.student_id = e.student_id
        JOIN courses c ON e.course_id = c.id
        WHERE c.faculty_id = %s
    """, (session['user_id'],))
    overall = cur.fetchone()
    overall['overall_avg'] = round(float(overall['overall_avg']), 1)
    # Today's participation
    today = date.today().isoformat()
    cur.execute("""
        SELECT COUNT(*) as today_count
        FROM quiz_attempts qa
        JOIN enrollments e ON qa.student_id = e.student_id
        JOIN courses c ON e.course_id = c.id
        WHERE c.faculty_id = %s AND qa.quiz_date = %s
    """, (session['user_id'], today))
    overall['today_count'] = cur.fetchone()['today_count']
    cur.close()
    conn.close()
    return render_template('quiz_analytics.html', students=students, overall=overall, quiz=QUIZ_DATA)

# ============================================
# AI Assistant (Smart Keyword-Based Responses)
# ============================================
@app.route('/api/ai-chat', methods=['POST'])
@login_required
def ai_chat():
    data = request.get_json(silent=True) or {}
    message = data.get('message', '').lower().strip()

    MAIN_MENU = ['📚 My Courses', '🧠 Quiz Help', '📝 Assignments', '📅 Schedule', '📈 Progress', '💡 Study Tips']

    rules = [
        # Greetings
        (['hello', 'hi', 'hey', 'start'],
         "Hello! 👋 I'm **EduAI**, your smart learning assistant. How can I help you today?",
         MAIN_MENU),

        # How are you / small talk
        (['how are you', 'how r you', 'how are u', 'what\'s up', 'whats up', 'sup'],
         "I'm doing great, always ready to help you learn! 😊 What would you like help with?",
         MAIN_MENU),

        # What can you do
        (['what can', 'what do', 'help me', 'options', 'features', 'capabilities'],
         "I can help you with a lot! Here's what I can assist you with:",
         MAIN_MENU),

        # Courses
        (['course', 'enroll', 'lesson', 'learn', 'my courses'],
         "Great choice! 📚 Consistent learners who complete lessons daily score 45% higher. Did you know you can revisit lessons anytime? Want tips on how to study more effectively?",
         ['✅ Yes, give me tips', '📖 View my courses', '🔙 Main Menu']),

        # Quiz
        (['quiz', 'test', 'score', 'result', 'aptitude'],
         "🧠 Daily quizzes are key to long-term retention! Learners who take the daily quiz consistently improve by 40% in 2 weeks. Have you taken today's quiz yet?",
         ['✅ Yes, I did it!', '❌ Not yet', '📊 Check my score', '🔙 Main Menu']),

        # Quiz done
        (['yes, i did', 'yes i did', 'already done', 'completed quiz'],
         "Awesome! 🎉 Great job completing today's quiz! Your brain is actively building knowledge. Check the result page for your AI Performance Analysis.",
         ['📈 View my progress', '💡 Study tips', '🔙 Main Menu']),

        # Not done quiz
        (['not yet', 'not done', 'haven\'t', 'havent'],
         "No worries! The quiz only takes ~5 minutes. Taking it now will keep your daily streak alive and boost your overall score. Ready to go?",
         ['🚀 Take quiz now', '⏰ Remind me later', '🔙 Main Menu']),

        # Assignments
        (['assignment', 'submit', 'homework', 'deadline', 'due'],
         "📝 Assignments help solidify your learning. Are you working on a submission or looking for help managing deadlines?",
         ['📤 How to submit', '⏰ Deadline tips', '🔙 Main Menu']),

        # Submit how
        (['how to submit', 'submit assignment', 'upload', 'submission'],
         "To submit: Go to your course → scroll to Assignments → click the assignment → write or paste your answer → hit Submit. Easy! Need anything else?",
         ['✅ Got it, thanks!', '🔙 Main Menu']),

        # Deadline tips
        (['deadline', 'time management', 'manage time'],
         "⏰ Pro tip: Break your work into small daily goals. If the deadline is 4 days away, complete 25% each day. This prevents last-minute panic and improves quality!",
         ['💡 More study tips', '🔙 Main Menu']),

        # Schedule
        (['schedule', 'class', 'live class', 'when', 'timetable'],
         "📅 Your scheduled live classes are listed in each course page under 'Live Classes'. Faculty send a notification before each class. Want tips on how to prepare?",
         ['✅ Yes, how to prepare?', '🔔 Check notifications', '🔙 Main Menu']),

        # Prepare for class
        (['how to prepare', 'prepare', 'before class', 'ready'],
         "Before a live class: ✅ Review the previous lesson, ✅ Note down your questions, ✅ Join 2 min early, ✅ Have water & a notebook ready. You'll get much more out of it!",
         ['👍 Thanks!', '🔙 Main Menu']),

        # Progress
        (['progress', 'improve', 'better', 'performance', 'analytics'],
         "📈 Your activity shows you're an engaged learner! Focus on topics where your quiz scores are lower — those are hidden opportunities for rapid growth. Want a study plan?",
         ['✅ Yes, make a plan', '📊 Quiz analytics', '🔙 Main Menu']),

        # Study plan
        (['study plan', 'make a plan', 'planning', 'routine'],
         "Here's an AI-suggested daily plan:\n☀️ Morning: Review 1 lesson (20 min)\n🧠 Afternoon: Take the daily quiz (5 min)\n🌙 Evening: Revise wrong answers (10 min)\nTotal: just 35 min a day for great results!",
         ['💡 More tips', '🔙 Main Menu']),

        # Study tips
        (['study', 'tip', 'advice', 'strategy', 'technique', 'focus'],
         "💡 Top study techniques AI recommends:\n1️⃣ Pomodoro (25 min on, 5 min off)\n2️⃣ Spaced repetition — review after 1, 3, 7 days\n3️⃣ Teach it back — explain concepts aloud\n4️⃣ Active recall — test yourself before re-reading",
         ['📅 Create a study plan', '🧠 Quiz tips', '🔙 Main Menu']),

        # Grades / feedback
        (['grade', 'marks', 'feedback', 'score', 'result'],
         "📊 Grades show your current understanding, not your potential! Use faculty feedback as your personal improvement map. Every comment is a hint to your next breakthrough.",
         ['📈 How to improve?', '🔙 Main Menu']),

        # Notifications
        (['notification', 'notify', 'bell', 'alert', 'remind'],
         "🔔 Notifications keep you on track! You'll get alerts for new classes, assignments, and announcements. Check the bell icon in the top menu anytime.",
         ['✅ Got it', '🔙 Main Menu']),

        # Thanks / done
        (['thank', 'thanks', 'got it', 'okay', 'ok', 'cool', 'great', 'awesome', 'nice'],
         "You're welcome! 😊 Remember, I'm always here if you need help. Keep learning — every day is a step closer to your goal! 🎓",
         MAIN_MENU),

        # Main menu / back
        (['menu', 'main menu', 'back', 'home', 'restart'],
         "Sure! Here's what I can help you with:",
         MAIN_MENU),
    ]

    response = "I've analyzed your query. Consistent learners achieve 3x better outcomes on this platform. Here's what I can help you with:"
    quick_replies = MAIN_MENU
    for keywords, reply, qr in rules:
        if any(kw in message for kw in keywords):
            response = reply
            quick_replies = qr
            break

    return jsonify({'response': response, 'quick_replies': quick_replies})


if __name__ == '__main__':
    app.run(debug=True, port=5000)
