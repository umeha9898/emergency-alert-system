from flask import Flask, render_template, request, jsonify, flash, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from flask_mail import Mail, Message
from pymongo import MongoClient
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "super_secret_key_123")

# MongoDB connection
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/")
client = MongoClient(MONGO_URI)
db = client['emergency_alert_db']
alerts_collection = db['alerts']
contacts_collection = db['contacts']
users_collection = db['users']
detailed_alerts_collection = db['detailed_alerts']

# Flask-Mail configuration
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.environ.get("MAIL_USERNAME") # e.g. your_email@gmail.com
app.config['MAIL_PASSWORD'] = os.environ.get("MAIL_PASSWORD") # Gmail App Password
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get("MAIL_USERNAME")

mail = Mail(app)

@app.route('/')
def landing():
    # If user is already logged in, redirect to home
    if 'user_id' in session:
        return redirect(url_for('home'))
    return render_template('landing.html')

@app.route('/home')
def home():
    return render_template('index.html')

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/services')
def services():
    return render_template('services.html')

@app.route('/instruction')
def instruction():
    return render_template('instruction.html')

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        message = request.form.get('message')
        
        # Save to MongoDB
        contacts_collection.insert_one({
            "name": name,
            "email": email,
            "phone": phone,
            "message": message,
            "timestamp": datetime.now()
        })
        flash("Thank you for contacting us. We will get back to you shortly.", "success")
        return redirect(url_for('contact'))
        
    return render_template('contact.html')

@app.route('/alert', methods=['GET', 'POST'])
def alert():
    if request.method == 'POST':
        data = request.json
        lat = data.get('lat')
        lng = data.get('lng')
        
        # Save alert to MongoDB
        alert_doc = {
            "latitude": lat,
            "longitude": lng,
            "user_email": session.get('user_email', 'unknown'),
            "timestamp": datetime.now(),
            "status": "Active"
        }
        alerts_collection.insert_one(alert_doc)
        
        # Send Email Alert
        try:
            if app.config['MAIL_USERNAME'] == 'your_email@gmail.com' or not app.config['MAIL_PASSWORD'] or app.config['MAIL_PASSWORD'] == 'your_app_password':
                return jsonify({"status": "warning", "message": "SOS saved to database! (Email skipped because real credentials are not set)."})
            
            msg = Message("EMERGENCY SOS ALERT", recipients=[app.config['MAIL_USERNAME']])
            msg.body = f"Emergency Alert Triggered!\n\nLocation:\nLatitude: {lat}\nLongitude: {lng}\n\nGoogle Maps Link: https://www.google.com/maps?q={lat},{lng}"
            mail.send(msg)
            return jsonify({"status": "success", "message": "Emergency Alert Sent!"})
        except Exception as e:
            # If email fails (e.g. wrong password), still return success for the SOS trigger so the UI flow continues
            return jsonify({"status": "warning", "message": "SOS saved to database! (Note: Email failed to send due to invalid credentials)."})
            
    return render_template('alert.html')

@app.route('/submit_detailed_alert', methods=['POST'])
def submit_detailed_alert():
    data = request.json
    lat = data.get('lat')
    lng = data.get('lng')
    incident_type = data.get('incident_type')
    area = data.get('area')
    description = data.get('description')
    
    # Save detailed alert to MongoDB
    alert_doc = {
        "latitude": lat,
        "longitude": lng,
        "incident_type": incident_type,
        "area": area,
        "description": description,
        "user_email": session.get('user_email', 'unknown'),
        "timestamp": datetime.now(),
        "status": "Active"
    }
    detailed_alerts_collection.insert_one(alert_doc)
    
    # Send Email Alert
    try:
        if app.config['MAIL_USERNAME'] == 'your_email@gmail.com' or not app.config['MAIL_PASSWORD']:
            return jsonify({"status": "warning", "message": "Detailed Alert saved to DB! (Email skipped)."})
        
        msg = Message(f"EMERGENCY ALERT: {incident_type.upper()}", recipients=[app.config['MAIL_USERNAME']])
        msg.body = f"Emergency Alert Triggered!\n\nType: {incident_type}\nArea: {area}\nDetails: {description}\n\nLocation:\nLatitude: {lat}\nLongitude: {lng}\n\nGoogle Maps Link: https://www.google.com/maps?q={lat},{lng}"
        mail.send(msg)
        return jsonify({"status": "success", "message": "Detailed Emergency Alert Sent!"})
    except Exception as e:
        return jsonify({"status": "warning", "message": "Detailed Alert saved to DB! (Email failed to send)."})

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        env_username = os.environ.get("ADMIN_USERNAME", "admin")
        env_password = os.environ.get("ADMIN_PASSWORD", "admin123")
        
        if username == env_username and password == env_password:
            session['is_admin'] = True
            flash('Logged into Command Center.', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid Admin Credentials.', 'danger')
            return redirect(url_for('admin_login'))
            
    return render_template('admin_login.html')

@app.route('/admin/logout')
def admin_logout():
    session.pop('is_admin', None)
    flash('Logged out of Admin Portal.', 'info')
    return redirect(url_for('admin_login'))

@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('is_admin'):
        flash('Unauthorized Access.', 'danger')
        return redirect(url_for('admin_login'))
    return render_template('admin_dashboard.html')

@app.route('/admin/api/alerts')
def admin_api_alerts():
    if not session.get('is_admin'):
        return jsonify([])
        
    # Fetch all quick alerts
    quick_alerts = list(alerts_collection.find().sort('timestamp', -1))
    
    # Fetch all detailed alerts
    detailed_alerts = list(detailed_alerts_collection.find().sort('timestamp', -1))
    
    # Combine and format
    combined = []
    for a in quick_alerts:
        combined.append({
            'type': 'Quick SOS',
            'area': 'GPS Location (See Map)',
            'description': 'Emergency button pressed from dashboard.',
            'lat': a.get('latitude'),
            'lng': a.get('longitude'),
            'user_email': a.get('user_email', 'unknown'),
            'timestamp': a.get('timestamp').isoformat() if a.get('timestamp') else ''
        })
        
    for a in detailed_alerts:
        combined.append({
            'type': a.get('incident_type', 'Unknown'),
            'area': a.get('area', 'Unknown'),
            'description': a.get('description', ''),
            'lat': a.get('latitude'),
            'lng': a.get('longitude'),
            'user_email': a.get('user_email', 'unknown'),
            'timestamp': a.get('timestamp').isoformat() if a.get('timestamp') else ''
        })
        
    # Sort by newest first
    combined.sort(key=lambda x: x['timestamp'], reverse=True)
    
    return jsonify(combined)

@app.route('/admin/api/users')
def admin_api_users():
    if not session.get('is_admin'):
        return jsonify([])
        
    users = list(users_collection.find().sort('created_at', -1))
    
    formatted_users = []
    for u in users:
        formatted_users.append({
            'id': str(u.get('_id')),
            'name': u.get('name', 'Unknown'),
            'email': u.get('email', 'Unknown'),
            'created_at': u.get('created_at').isoformat() if u.get('created_at') else ''
        })
        
    return jsonify(formatted_users)

@app.route('/admin/api/contacts')
def admin_api_contacts():
    if not session.get('is_admin'):
        return jsonify([])
        
    contacts = list(contacts_collection.find().sort('timestamp', -1))
    
    formatted_contacts = []
    for c in contacts:
        formatted_contacts.append({
            'id': str(c.get('_id')),
            'name': c.get('name', 'Unknown'),
            'email': c.get('email', 'Unknown'),
            'phone': c.get('phone', 'Unknown'),
            'message': c.get('message', ''),
            'timestamp': c.get('timestamp').isoformat() if c.get('timestamp') else ''
        })
        
    return jsonify(formatted_contacts)

@app.route('/admin/send_eta_email', methods=['POST'])
def send_eta_email():
    if not session.get('is_admin'):
        return jsonify({"status": "error", "message": "Unauthorized"}), 403
        
    data = request.json
    user_email = data.get('email')
    
    if not user_email or user_email == 'unknown':
        return jsonify({"status": "error", "message": "No valid email found for this alert."})
        
    try:
        msg = Message("Emergency Unit En Route", recipients=[user_email])
        msg.body = "Stay calm. We are arriving to your location within 5 minutes."
        mail.send(msg)
        return jsonify({"status": "success", "message": f"ETA sent to {user_email}"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})

@app.route('/signup', methods=['POST'])
def signup():
    name = request.form.get('name')
    email = request.form.get('email')
    password = request.form.get('password')
    
    if users_collection.find_one({'email': email}):
        flash('Email already exists. Please login.', 'danger')
        return redirect(url_for('login_page'))
        
    hashed_password = generate_password_hash(password)
    users_collection.insert_one({
        'name': name,
        'email': email,
        'password': hashed_password,
        'created_at': datetime.now()
    })
    flash('Registration successful! Please login.', 'success')
    return redirect(url_for('login_page'))

@app.route('/login', methods=['GET', 'POST'])
def login_page():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = users_collection.find_one({'email': email})
        
        if user and check_password_hash(user['password'], password):
            session['user_id'] = str(user['_id'])
            session['user_name'] = user['name']
            session['user_email'] = user['email']
            flash(f'Welcome back, {user["name"]}!', 'success')
            return redirect(url_for('home'))
        else:
            flash('Invalid email or password.', 'danger')
            return redirect(url_for('login_page'))
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('landing'))

if __name__ == '__main__':
    app.run(debug=True)
