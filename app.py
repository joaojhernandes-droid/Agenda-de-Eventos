from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, TextAreaField, SelectField, DateTimeLocalField, BooleanField, SubmitField, PasswordField
from wtforms.validators import DataRequired
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from zoneinfo import ZoneInfo
import os

BRASILIA_TZ = ZoneInfo("America/Sao_Paulo")

app = Flask(__name__)
app.config['SECRET_KEY'] = 'agenda_perfeita_2025_final_segura'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///agenda.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Faça login para acessar a agenda.'
login_manager.login_message_category = 'info'

# ==================== MODELOS ====================
class User(UserMixin, db.Model):
    __tablename__ = 'user'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    events = db.relationship('Event', back_populates='owner', lazy='noload')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username}>'

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    color = db.Column(db.String(7), default='#4361ee')
    icon = db.Column(db.String(50), default='fa-calendar-day')

class Attachment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('event.id'), nullable=False)
    filename = db.Column(db.String(200), nullable=False)
    path = db.Column(db.String(300), nullable=False)

class Event(db.Model):
    __tablename__ = 'event'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    location = db.Column(db.String(200))
    start = db.Column(db.DateTime, nullable=False)
    end = db.Column(db.DateTime)
    all_day = db.Column(db.Boolean, default=False)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    event_type = db.Column(db.String(20), default='presencial')
    video_link = db.Column(db.String(300))
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

    category = db.relationship('Category', lazy='noload')
    owner = db.relationship('User', back_populates='events', lazy='noload')
    attachments = db.relationship('Attachment', backref='event', lazy='noload', cascade="all, delete-orphan")

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def to_brasilia(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=BRASILIA_TZ)
    return dt.astimezone(BRASILIA_TZ)

# ==================== FORMULÁRIOS ====================
class LoginForm(FlaskForm):
    username = StringField('Usuário', validators=[DataRequired()], render_kw={"autofocus": True})
    password = PasswordField('Senha', validators=[DataRequired()])
    submit = SubmitField('Entrar')

class EventForm(FlaskForm):
    title = StringField('Título do Evento', validators=[DataRequired()])
    description = TextAreaField('Descrição')
    location = StringField('Local')
    video_link = StringField('Link da Videoconferência')
    start = DateTimeLocalField('Início', format='%Y-%m-%dT%H:%M', validators=[DataRequired()])
    end = DateTimeLocalField('Fim', format='%Y-%m-%dT%H:%M')
    all_day = BooleanField('Dia todo')
    category = SelectField('Categoria', coerce=int, validators=[DataRequired()])
    event_type = SelectField('Tipo', choices=[('presencial','Presencial'),('online','Online'),('hibrido','Híbrido')], default='presencial')
    attachments = FileField('Anexos', validators=[FileAllowed(['pdf','jpg','jpeg','png','doc','docx','txt'])], render_kw={"multiple": True})
    submit = SubmitField('Salvar Evento')

# ==================== ROTAS ====================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data):
            login_user(user)
            return redirect(url_for('index'))
        flash('Usuário ou senha incorretos.', 'danger')
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    return render_template('index.html')

@app.route('/events/json')
@login_required
def events_json():
    events = Event.query.filter(Event.owner_id == current_user.id).all()
    event_list = []

    for e in events:
        start_br = to_brasilia(e.start)
        end_br = to_brasilia(e.end) if e.end else None
        cat = e.category
        color = cat.color if cat else '#4361ee'
        icon = cat.icon if cat else 'fa-calendar-day'

        # EVENTO SÓ NO DIA DO INÍCIO + ÍCONE NO extendedProps
        event_list.append({
            'id': e.id,
            'title': e.title,
            'start': start_br.date().isoformat(),  # SÓ A DATA (sem hora)
            'allDay': True,  # Força como evento de dia inteiro
            'backgroundColor': color + 'dd',
            'borderColor': color,
            'textColor': '#ffffff',
            'extendedProps': {
                'icon': icon
            }
        })

    return jsonify(event_list)

@app.route('/event/create', methods=['GET', 'POST'])
@app.route('/event/edit/<int:event_id>', methods=['GET', 'POST'])
@login_required
def event_form(event_id=None):
    event = Event.query.get_or_404(event_id) if event_id else None
    form = EventForm()
    form.category.choices = [(0, 'Selecione...')] + [(c.id, c.name) for c in Category.query.order_by('name').all()]

    if event:
        form.title.data = event.title
        form.description.data = event.description
        form.location.data = event.location
        form.video_link.data = event.video_link
        form.start.data = to_brasilia(event.start)
        form.end.data = to_brasilia(event.end) if event.end else None
        form.all_day.data = event.all_day
        form.category.data = event.category_id or 0
        form.event_type.data = event.event_type

    if form.validate_on_submit():
        start_tz = form.start.data.replace(tzinfo=BRASILIA_TZ) if form.start.data else None
        end_tz = form.end.data.replace(tzinfo=BRASILIA_TZ) if form.end.data else None

        if not event:
            event = Event(owner_id=current_user.id)
            db.session.add(event)

        event.title = form.title.data.strip()
        event.description = form.description.data
        event.location = form.location.data
        event.video_link = form.video_link.data
        event.start = start_tz
        event.end = end_tz
        event.all_day = form.all_day.data
        event.category_id = form.category.data if form.category.data != 0 else None
        event.event_type = form.event_type.data

        for file in request.files.getlist('attachments'):
            if file and file.filename:
                filename = secure_filename(file.filename)
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                db.session.add(Attachment(filename=filename, path=f'uploads/{filename}', event=event))

        db.session.commit()
        flash('Evento salvo com sucesso!', 'success')
        return redirect(url_for('index'))

    page_title = "Editar Evento" if event else "Novo Evento"
    return render_template('event_form.html', form=form, event=event, title=page_title)

@app.route('/event/delete/<int:event_id>', methods=['POST'])
@login_required
def delete_event(event_id):
    event = Event.query.get_or_404(event_id)
    if event.owner_id != current_user.id:
        return jsonify({'error': 'Não autorizado'}), 403
    db.session.delete(event)
    db.session.commit()
    return jsonify({'success': True})

# ==================== CRIAÇÃO DO BANCO ====================
with app.app_context():
    db.create_all()
    if not User.query.first():
        admin = User(username='admin', email='admin@exemplo.com')
        admin.set_password('admin')
        db.session.add(admin)
        categorias = [
            ('Reunião', '#e63946', 'fa-users'),
            ('Consulta', '#f77f00', 'fa-stethoscope'),
            ('Festa', '#fcbf49', 'fa-birthday-cake'),
            ('Aula', '#2a9d8f', 'fa-chalkboard-teacher'),
            ('Treinamento', '#8ac926', 'fa-dumbbell'),
            ('Outros', '#4361ee', 'fa-calendar-day')
        ]
        for nome, cor, icone in categorias:
            db.session.add(Category(name=nome, color=cor, icon=icone))
        db.session.commit()
        print("Banco criado → Usuário: admin | Senha: admin")

if __name__ == '__main__':
    app.run(debug=True, port=5000)