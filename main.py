from flask import Flask, request, jsonify, session, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db, init_db
from datetime import datetime, timedelta
import secrets
import os
app = Flask(__name__, static_folder='.')
app.secret_key = 'your-secret-key-change-in-production'
init_db()
@app.route('/')
def index():
    return send_from_directory('.', 'admin.html')
@app.route('/<path:filename>')
def static_files(filename):
    return send_from_directory('.', filename)
@app.route('/api/signup', methods=['POST'])
def signup():
    data = request.get_json()
    name = data.get('full_name', '').strip()
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    confirm = data.get('confirm_password', '')

    if not all([name, email, password, confirm]):
        return jsonify({'error': 'All fields are required'}), 400
    if len(password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400
    if password != confirm:
        return jsonify({'error': 'Passwords do not match'}), 400

    db = get_db()
    existing = db.execute('SELECT id FROM admins WHERE email = ?', (email,)).fetchone()
    if existing:
        db.close()
        return jsonify({'error': 'An account with this email already exists'}), 409

    db.execute(
        'INSERT INTO admins (full_name, email, password_hash) VALUES (?, ?, ?)',
        (name, email, generate_password_hash(password))
    )
    db.commit()
    db.close()
    return jsonify({'message': 'Account created successfully'}), 201
@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    remember = data.get('remember_me', False)

    db = get_db()
    admin = db.execute('SELECT * FROM admins WHERE email = ?', (email,)).fetchone()
    db.close()

    if not admin or not check_password_hash(admin['password_hash'], password):
        return jsonify({'error': 'Invalid email or password'}), 401

    session['admin_id'] = admin['id']
    session['admin_email'] = admin['email']
    session['admin_name'] = admin['full_name']
    session.permanent = remember

    return jsonify({
        'message': 'Login successful',
        'admin': {'name': admin['full_name'], 'email': admin['email']}
    }), 200
@app.route('/api/forgot-password', methods=['POST'])
def forgot_password():
    data = request.get_json()
    email = data.get('email', '').strip().lower()

    db = get_db()
    admin = db.execute('SELECT id FROM admins WHERE email = ?', (email,)).fetchone()

    if admin:
        token = secrets.token_urlsafe(32)
        expires = datetime.utcnow() + timedelta(hours=1)
        db.execute(
            'INSERT INTO password_resets (email, token, expires_at) VALUES (?, ?, ?)',
            (email, token, expires)
        )
        db.commit()
        print(f"[RESET LINK] http://localhost:5000/reset-password?token={token}")

    db.close()
    return jsonify({'message': 'If this email is registered, a reset link has been sent'}), 200
@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logged out'}), 200
def get_current_admin():
    return session.get('admin_id')
@app.route('/api/opportunities', methods=['GET'])
def get_opportunities():
    admin_id = get_current_admin()
    if not admin_id:
        return jsonify({'error': 'Unauthorized'}), 401

    db = get_db()
    rows = db.execute(
        'SELECT * FROM opportunities WHERE admin_id = ? ORDER BY created_at DESC',
        (admin_id,)
    ).fetchall()
    db.close()

    return jsonify([dict(r) for r in rows]), 200
@app.route('/api/opportunities', methods=['POST'])
def add_opportunity():
    admin_id = get_current_admin()
    if not admin_id:
        return jsonify({'error': 'Unauthorized'}), 401

    data = request.get_json()
    required = ['name', 'duration', 'start_date', 'description', 'skills', 'category', 'future_opportunities']
    for field in required:
        if not data.get(field, '').strip():
            return jsonify({'error': f'{field} is required'}), 400

    db = get_db()
    cur = db.execute(
        '''INSERT INTO opportunities 
           (admin_id, name, duration, start_date, description, skills, category, future_opportunities, max_applicants)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (admin_id, data['name'], data['duration'], data['start_date'],
         data['description'], data['skills'], data['category'],
         data['future_opportunities'], data.get('max_applicants'))
    )
    db.commit()
    new_id = cur.lastrowid
    row = db.execute('SELECT * FROM opportunities WHERE id = ?', (new_id,)).fetchone()
    db.close()

    return jsonify(dict(row)), 201
@app.route('/api/opportunities/<int:opp_id>', methods=['PUT'])
def edit_opportunity(opp_id):
    admin_id = get_current_admin()
    if not admin_id:
        return jsonify({'error': 'Unauthorized'}), 401

    db = get_db()
    opp = db.execute('SELECT * FROM opportunities WHERE id = ? AND admin_id = ?', (opp_id, admin_id)).fetchone()
    if not opp:
        db.close()
        return jsonify({'error': 'Not found or access denied'}), 404

    data = request.get_json()
    required = ['name', 'duration', 'start_date', 'description', 'skills', 'category', 'future_opportunities']
    for field in required:
        if not data.get(field, '').strip():
            return jsonify({'error': f'{field} is required'}), 400

    db.execute(
        '''UPDATE opportunities SET name=?, duration=?, start_date=?, description=?,
           skills=?, category=?, future_opportunities=?, max_applicants=? WHERE id=?''',
        (data['name'], data['duration'], data['start_date'], data['description'],
         data['skills'], data['category'], data['future_opportunities'],
         data.get('max_applicants'), opp_id)
    )
    db.commit()
    updated = db.execute('SELECT * FROM opportunities WHERE id = ?', (opp_id,)).fetchone()
    db.close()

    return jsonify(dict(updated)), 200
@app.route('/api/opportunities/<int:opp_id>', methods=['DELETE'])
def delete_opportunity(opp_id):
    admin_id = get_current_admin()
    if not admin_id:
        return jsonify({'error': 'Unauthorized'}), 401

    db = get_db()
    opp = db.execute('SELECT * FROM opportunities WHERE id = ? AND admin_id = ?', (opp_id, admin_id)).fetchone()
    if not opp:
        db.close()
        return jsonify({'error': 'Not found or access denied'}), 404

    db.execute('DELETE FROM opportunities WHERE id = ?', (opp_id,))
    db.commit()
    db.close()

    return jsonify({'message': 'Deleted successfully'}), 200
@app.route('/api/me', methods=['GET'])
def me():
    admin_id = get_current_admin()
    if not admin_id:
        return jsonify({'error': 'Not logged in'}), 401
    return jsonify({
        'name': session.get('admin_name'),
        'email': session.get('admin_email')
    }), 200
if __name__ == '__main__':
    app.run(debug=True)