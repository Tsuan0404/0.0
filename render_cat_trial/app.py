import json
import os
from datetime import datetime
from flask import Flask, flash, redirect, render_template, request, send_from_directory, session, url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, 'static', 'uploads')
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'change-this-secret-key')
app.jinja_env.filters['from_json'] = json.loads

# Prefer Render Postgres if configured, otherwise fall back to SQLite.
database_url = os.getenv('DATABASE_URL', f"sqlite:///{os.path.join(BASE_DIR, 'cat_trial.db')}")
if database_url.startswith('postgres://'):
    database_url = database_url.replace('postgres://', 'postgresql://', 1)

app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = UPLOAD_DIR
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'admin1234')

db = SQLAlchemy(app)

SYMPTOMS = [
    '食慾下降', '口腔疼痛', '流口水', '口臭', '體重下降', '精神不振',
    '咀嚼困難', '流血', '舌頭潰瘍', '牙齦紅腫', '怕碰嘴巴', '吞嚥困難'
]


class Group(db.Model):
    __tablename__ = 'groups'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    description = db.Column(db.Text)
    cats = db.relationship('Cat', backref='group', lazy=True)
    group_treatments = db.relationship('GroupTreatment', backref='group', cascade='all, delete-orphan', lazy=True)


class Treatment(db.Model):
    __tablename__ = 'treatments'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), unique=True, nullable=False)
    description = db.Column(db.Text)
    group_treatments = db.relationship('GroupTreatment', backref='treatment', cascade='all, delete-orphan', lazy=True)


class GroupTreatment(db.Model):
    __tablename__ = 'group_treatments'
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('groups.id'), nullable=False)
    treatment_id = db.Column(db.Integer, db.ForeignKey('treatments.id'), nullable=False)


class Cat(db.Model):
    __tablename__ = 'cats'
    id = db.Column(db.Integer, primary_key=True)
    cat_name = db.Column(db.String(128), nullable=False)
    owner_name = db.Column(db.String(128), nullable=False)
    contact = db.Column(db.String(128), nullable=False)
    symptoms = db.Column(db.Text, nullable=False)
    severity = db.Column(db.Text, nullable=False)
    notes = db.Column(db.Text)
    status = db.Column(db.String(64), default='Registered')
    photo_filename = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    group_id = db.Column(db.Integer, db.ForeignKey('groups.id'))
    clinical_records = db.relationship('ClinicalRecord', backref='cat', cascade='all, delete-orphan', lazy=True)
    followup_records = db.relationship('FollowupRecord', backref='cat', cascade='all, delete-orphan', lazy=True)


class ClinicalRecord(db.Model):
    __tablename__ = 'clinical_records'
    id = db.Column(db.Integer, primary_key=True)
    cat_id = db.Column(db.Integer, db.ForeignKey('cats.id'), nullable=False)
    symptoms = db.Column(db.Text, nullable=False)
    severity = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class FollowupRecord(db.Model):
    __tablename__ = 'followup_records'
    id = db.Column(db.Integer, primary_key=True)
    cat_id = db.Column(db.Integer, db.ForeignKey('cats.id'), nullable=False)
    status = db.Column(db.String(64), nullable=False)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


def allowed_file(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def is_admin() -> bool:
    return session.get('admin_logged_in', False)


def seed_defaults() -> None:
    if Group.query.count() == 0:
        for name, desc in [
            ('A組', '抗生素 + 益生菌'),
            ('B組', '益生菌 + 中藥'),
            ('對照組', '基礎照護'),
        ]:
            db.session.add(Group(name=name, description=desc))
    if Treatment.query.count() == 0:
        for name, desc in [
            ('抗生素', '標準抗生素療法'),
            ('益生菌', '口腔與腸道菌相支持'),
            ('中藥', '輔助療法'),
        ]:
            db.session.add(Treatment(name=name, description=desc))
    db.session.commit()


@app.route('/')
def index():
    groups = Group.query.order_by(Group.id.asc()).all()
    return render_template('index.html', symptoms=SYMPTOMS, groups=groups)


@app.route('/', methods=['POST'])
def register_cat():
    cat_name = request.form.get('cat_name', '').strip()
    owner_name = request.form.get('owner_name', '').strip()
    contact = request.form.get('contact', '').strip()
    notes = request.form.get('notes', '').strip()
    group_id_raw = request.form.get('group_id')

    if not cat_name or not owner_name or not contact:
        flash('請完整填寫貓咪名字、飼主姓名與聯絡方式。')
        return redirect(url_for('index'))

    selected_symptoms = []
    severity_map = {}
    for symptom in SYMPTOMS:
        if request.form.get(f'symptom_{symptom}'):
            selected_symptoms.append(symptom)
            severity_map[symptom] = request.form.get(f'severity_{symptom}', '3')

    if not selected_symptoms:
        flash('請至少勾選一項症狀。')
        return redirect(url_for('index'))

    photo = request.files.get('photo')
    photo_filename = None
    if photo and photo.filename:
        if not allowed_file(photo.filename):
            flash('照片格式不支援，請上傳 png、jpg、jpeg、gif 或 webp。')
            return redirect(url_for('index'))
        safe_name = secure_filename(photo.filename)
        photo_filename = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{safe_name}"
        photo.save(os.path.join(app.config['UPLOAD_FOLDER'], photo_filename))

    cat = Cat(
        cat_name=cat_name,
        owner_name=owner_name,
        contact=contact,
        symptoms=json.dumps(selected_symptoms, ensure_ascii=False),
        severity=json.dumps(severity_map, ensure_ascii=False),
        notes=notes,
        photo_filename=photo_filename,
    )
    if group_id_raw and group_id_raw.isdigit():
        cat.group_id = int(group_id_raw)

    db.session.add(cat)
    db.session.flush()
    db.session.add(ClinicalRecord(cat_id=cat.id, symptoms=cat.symptoms, severity=cat.severity))
    db.session.commit()
    return redirect(url_for('submitted', cat_id=cat.id))


@app.route('/submitted/<int:cat_id>')
def submitted(cat_id):
    cat = Cat.query.get_or_404(cat_id)
    return render_template('submitted.html', cat=cat)


@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        if request.form.get('password') == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        flash('密碼錯誤')
    return render_template('admin_login.html')


@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('admin_login'))


@app.route('/admin/dashboard')
def admin_dashboard():
    if not is_admin():
        return redirect(url_for('admin_login'))

    groups = Group.query.order_by(Group.id.asc()).all()
    cats = Cat.query.order_by(Cat.created_at.desc()).all()
    symptom_counts = {s: 0 for s in SYMPTOMS}
    group_stats = []

    for cat in cats:
        for s in json.loads(cat.symptoms):
            if s in symptom_counts:
                symptom_counts[s] += 1

    for group in groups:
        group_cats = Cat.query.filter_by(group_id=group.id).all()
        total = len(group_cats)
        recovered = sum(1 for c in group_cats if c.status == 'Recovered')
        rate = round((recovered / total * 100), 1) if total else 0
        group_stats.append({'group': group, 'total': total, 'recovered': recovered, 'recovery_rate': rate})

    overall_recovered = sum(1 for c in cats if c.status == 'Recovered')
    overall_rate = round((overall_recovered / len(cats) * 100), 1) if cats else 0
    active_followup = sum(1 for c in cats if c.status in {'Ongoing', 'Improving', 'Registered'})

    return render_template(
        'admin_dashboard.html',
        group_stats=group_stats,
        symptoms=sorted(symptom_counts.items(), key=lambda x: x[1], reverse=True),
        cats=cats,
        total_cats=len(cats),
        overall_rate=overall_rate,
        active_followup=active_followup,
    )


@app.route('/admin/groups', methods=['GET', 'POST'])
def admin_groups():
    if not is_admin():
        return redirect(url_for('admin_login'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        treatment_ids = request.form.getlist('treatment_ids')

        if not name:
            flash('組別名稱不能為空。')
            return redirect(url_for('admin_groups'))

        group = Group(name=name, description=description)
        db.session.add(group)
        db.session.flush()
        for tid in treatment_ids:
            if tid.isdigit():
                db.session.add(GroupTreatment(group_id=group.id, treatment_id=int(tid)))
        db.session.commit()
        flash('組別已新增。')
        return redirect(url_for('admin_groups'))

    groups = Group.query.order_by(Group.id.desc()).all()
    treatments = Treatment.query.order_by(Treatment.name.asc()).all()
    return render_template('admin_groups.html', groups=groups, treatments=treatments)


@app.route('/admin/treatments', methods=['GET', 'POST'])
def admin_treatments():
    if not is_admin():
        return redirect(url_for('admin_login'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        if not name:
            flash('療法名稱不能為空。')
            return redirect(url_for('admin_treatments'))
        db.session.add(Treatment(name=name, description=description))
        db.session.commit()
        flash('療法已新增。')
        return redirect(url_for('admin_treatments'))

    treatments = Treatment.query.order_by(Treatment.id.desc()).all()
    return render_template('admin_treatments.html', treatments=treatments)


@app.route('/admin/cat/<int:cat_id>', methods=['GET', 'POST'])
def admin_cat_detail(cat_id):
    if not is_admin():
        return redirect(url_for('admin_login'))

    cat = Cat.query.get_or_404(cat_id)
    if request.method == 'POST':
        group_id_raw = request.form.get('group_id')
        status = request.form.get('status', 'Registered')
        notes = request.form.get('notes', '').strip()

        cat.group_id = int(group_id_raw) if group_id_raw and group_id_raw.isdigit() else None
        cat.status = status
        if notes:
            db.session.add(FollowupRecord(cat_id=cat.id, status=status, notes=notes))
        db.session.commit()
        flash('患貓資料已更新。')
        return redirect(url_for('admin_cat_detail', cat_id=cat.id))

    groups = Group.query.order_by(Group.id.asc()).all()
    followups = FollowupRecord.query.filter_by(cat_id=cat.id).order_by(FollowupRecord.created_at.desc()).all()
    return render_template(
        'admin_cat_detail.html',
        cat=cat,
        groups=groups,
        symptoms=json.loads(cat.symptoms),
        severity=json.loads(cat.severity),
        followup_records=followups,
    )


@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/healthz')
def healthz():
    return {'status': 'ok'}


with app.app_context():
    db.create_all()
    seed_defaults()


if __name__ == '__main__':
    port = int(os.getenv('PORT', '5050'))
    app.run(host='0.0.0.0', port=port, debug=False)
