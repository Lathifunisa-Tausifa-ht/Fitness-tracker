import os
from datetime import datetime, timedelta, date
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
CORS(app)  # CORS is optional for Postman, but harmless

# Health check endpoint for Postman or monitoring
@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok'}), 200

# Config
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'mysql+mysqlconnector://root:root@localhost/fitness_db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = os.getenv('SECRET_KEY', 'your-secret-key')

db = SQLAlchemy(app)
jwt = JWTManager(app)

# Models
class User(db.Model):
    __tablename__ = 'users'
    user_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255))
    email = db.Column(db.String(255), unique=True, index=True)
    password = db.Column(db.String(255))
    age = db.Column(db.Integer)
    weight = db.Column(db.Float)
    workouts = db.relationship('Workout', backref='user', lazy=True)

class Workout(db.Model):
    __tablename__ = 'workouts'
    workout_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=False)
    date = db.Column(db.Date)
    exercise_type = db.Column(db.String(255))
    duration = db.Column(db.Integer)
    calories = db.Column(db.Float)

# Uncomment this line to create tables on first run
# To create tables, uncomment the above line and run this file once. Then comment it again.
# Use Postman to test endpoints. For JWT-protected routes, first POST to /login, copy the access_token, and add it as a Bearer token in Authorization header.

# Routes
@app.route('/', methods=['GET'])
def index():
    return jsonify({'message': 'Welcome to the Fitness Tracker API!'}), 200


@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'msg': 'Email already registered'}), 400
    hashed_password = generate_password_hash(data['password'])
    user = User(
        name=data['name'],
        email=data['email'],
        password=hashed_password,
        age=data['age'],
        weight=data['weight']
    )
    db.session.add(user)
    db.session.commit()
    return jsonify({
        'user_id': user.user_id,
        'name': user.name,
        'email': user.email,
        'age': user.age,
        'weight': user.weight
    }), 201

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    user = User.query.filter_by(email=data['email']).first()
    if not user or not check_password_hash(user.password, data['password']):
        return jsonify({'msg': 'Incorrect email or password'}), 401
    access_token = create_access_token(identity=user.user_id, expires_delta=timedelta(minutes=30))
    return jsonify({'access_token': access_token, 'token_type': 'bearer'})

@app.route('/add_workout', methods=['POST'])
@jwt_required()
def add_workout():
    user_id = get_jwt_identity()
    data = request.get_json()
    workout = Workout(
        user_id=user_id,
        date=datetime.strptime(data['date'], '%Y-%m-%d').date(),
        exercise_type=data['exercise_type'],
        duration=data['duration'],
        calories=data['calories']
    )
    db.session.add(workout)
    db.session.commit()
    return jsonify({
        'workout_id': workout.workout_id,
        'date': workout.date.isoformat(),
        'exercise_type': workout.exercise_type,
        'duration': workout.duration,
        'calories': workout.calories
    }), 201

@app.route('/get_workouts', methods=['GET'])
@jwt_required()
def get_workouts():
    user_id = get_jwt_identity()
    workouts = Workout.query.filter_by(user_id=user_id).all()
    return jsonify([
        {
            'workout_id': w.workout_id,
            'date': w.date.isoformat(),
            'exercise_type': w.exercise_type,
            'duration': w.duration,
            'calories': w.calories
        } for w in workouts
    ])

@app.route('/update_workout/<int:workout_id>', methods=['PUT'])
@jwt_required()
def update_workout(workout_id):
    user_id = get_jwt_identity()
    workout = Workout.query.filter_by(workout_id=workout_id, user_id=user_id).first()
    if not workout:
        return jsonify({'msg': 'Workout not found'}), 404
    data = request.get_json()
    workout.date = datetime.strptime(data['date'], '%Y-%m-%d').date()
    workout.exercise_type = data['exercise_type']
    workout.duration = data['duration']
    workout.calories = data['calories']
    db.session.commit()
    return jsonify({'msg': 'Workout updated'})

@app.route('/delete_workout/<int:workout_id>', methods=['DELETE'])
@jwt_required()
def delete_workout(workout_id):
    user_id = get_jwt_identity()
    workout = Workout.query.filter_by(workout_id=workout_id, user_id=user_id).first()
    if not workout:
        return jsonify({'msg': 'Workout not found'}), 404
    db.session.delete(workout)
    db.session.commit()
    return jsonify({'msg': 'Workout deleted'})

@app.route('/filter_workouts', methods=['GET'])
@jwt_required()
def filter_workouts():
    user_id = get_jwt_identity()
    type_ = request.args.get('type')
    start = request.args.get('start')
    end = request.args.get('end')
    query = Workout.query.filter_by(user_id=user_id)
    if type_:
        query = query.filter_by(exercise_type=type_)
    if start:
        query = query.filter(Workout.date >= datetime.strptime(start, '%Y-%m-%d').date())
    if end:
        query = query.filter(Workout.date <= datetime.strptime(end, '%Y-%m-%d').date())
    workouts = query.all()
    return jsonify([
        {
            'workout_id': w.workout_id,
            'date': w.date.isoformat(),
            'exercise_type': w.exercise_type,
            'duration': w.duration,
            'calories': w.calories
        } for w in workouts
    ])

@app.route('/weekly_summary', methods=['GET'])
@jwt_required()
def weekly_summary():
    from sqlalchemy import extract, func
    user_id = get_jwt_identity()
    results = db.session.query(
        extract('year', Workout.date).label('year'),
        func.week(Workout.date).label('week'),
        func.sum(Workout.calories).label('calories')
    ).filter_by(user_id=user_id).group_by('year', 'week').all()
    return jsonify([
        {'year': y, 'week': w, 'calories': float(c)} for y, w, c in results
    ])

@app.route('/monthly_summary', methods=['GET'])
@jwt_required()
def monthly_summary():
    from sqlalchemy import extract, func
    user_id = get_jwt_identity()
    results = db.session.query(
        extract('year', Workout.date).label('year'),
        extract('month', Workout.date).label('month'),
        func.sum(Workout.calories).label('calories')
    ).filter_by(user_id=user_id).group_by('year', 'month').all()
    return jsonify([
        {'year': y, 'month': m, 'calories': float(c)} for y, m, c in results
    ])

if __name__ == '__main__':
    # Table creation must be done inside app context
    with app.app_context():
        db.create_all()  # Only needed on first run to create tables
    app.run(debug=True)
