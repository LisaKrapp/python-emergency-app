# app.py
import os
from datetime import datetime, timezone, timedelta
from typing import Optional

from flask import (Flask, abort, g, render_template,
                   request, redirect, url_for, jsonify)

from pydantic import BaseModel, Field, ValidationError, constr, field_validator
from sqlalchemy import (create_engine, Column, Integer,
                        String, ForeignKey, DateTime, func)
from sqlalchemy.orm import sessionmaker, declarative_base, relationship

from zoneinfo import ZoneInfo
TIMEZONE = ZoneInfo("Europe/Berlin")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_USER = os.getenv("DB_USER", "emergency_app")
DB_HOST = os.getenv("DB_HOST")

# ---------- DB Setup ----------
DATABASE_URL = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:3306/emergency_app"

engine = create_engine(DATABASE_URL, echo=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


# ---------- Tabellenklassen ----------
class BodyPart(Base):
    __tablename__ = "body_part"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    incidents = relationship("Incident", back_populates="body_part")


class InjuryType(Base):
    __tablename__ = "injury_type"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    incidents = relationship("Incident", back_populates="injury_type")


class Severity(Base):
    __tablename__ = "severity"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    incidents = relationship("Incident", back_populates="severity")


class ConstructionSite(Base):
    __tablename__ = "construction_site"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    address = Column(String(255))
    bauleiter = Column(String(255))
    incidents = relationship("Incident", back_populates="construction_site")


class Incident(Base):
    __tablename__ = "incident"

    id = Column(Integer, primary_key=True, index=True)

    construction_site_id = Column(Integer, ForeignKey("construction_site.id"))
    body_part_id = Column(Integer, ForeignKey("body_part.id"))
    injury_type_id = Column(Integer, ForeignKey("injury_type.id"))
    severity_id = Column(Integer, ForeignKey("severity.id"))

    meldender_name = Column(String(255), nullable=False)
    verletzter_name = Column(String(255))
    beschreibung = Column(String(2000))
    datum = Column(DateTime, nullable=False)

    construction_site = relationship("ConstructionSite", 
                                     back_populates="incidents")
    body_part = relationship("BodyPart", back_populates="incidents")
    injury_type = relationship("InjuryType", back_populates="incidents")
    severity = relationship("Severity", back_populates="incidents")


# ---------- Pydantic-Modelle (Validierung) ----------
class IncidentCreate(BaseModel):
    meldender_name: constr(min_length=1)
    datum: datetime = Field(default_factory=datetime.utcnow)
    verletzter_name: Optional[str] = None
    beschreibung: constr(min_length=0, max_length=2000)
    construction_site_id: int
    body_part_id: int
    injury_type_id: int
    severity_id: int

    @field_validator("datum")
    def check_not_future(cls, v: datetime):
        # Naive Eingaben kommen als lokale Berlin-Zeit
        if v.tzinfo is None:
            v = v.replace(tzinfo=TIMEZONE)
        # In UTC normalisieren und als naive UTC für MySQL speichern
        v_utc_naive = v.astimezone(timezone.utc).replace(tzinfo=None)

        # Vergleich gegen jetzt (UTC, naiv)
        now_utc_naive = datetime.utcnow()
        if v_utc_naive > now_utc_naive:
            raise ValueError("Datum darf nicht in der Zukunft liegen.")
        return v_utc_naive


# ----------  App-Instanz ----------
app = Flask(__name__)


# ----------  Helper ----------
def validate_payload(model, data):
    try:
        return model.model_validate(data)
    except ValidationError as e:
        abort(400, description=e.json())


# ----------  DB Session ----------
@app.before_request
def open_session():
    g.db = SessionLocal()


@app.teardown_request
def close_session(exception=None):
    db = getattr(g, "db", None)
    if db is not None:
        if exception is None:
            db.commit()
        else:
            db.rollback()
        db.close()


def _days_since_last(incidents):
    if not incidents:
        return None
    dates = [i.datum for i in incidents if i.datum is not None] 
    if not dates:
        return None
    last = max(dates) 
    return (datetime.utcnow().date() - last.date()).days


@app.post("/incidents")
def create_incident():
    # Accept JSON (API) or form fields (browser)
    raw = request.get_json(silent=True) if request.is_json else request.form.to_dict(flat=True)

    # Validate & coerce types (IDs, datetime, etc.)
    payload = validate_payload(IncidentCreate, raw)

    # Default injured_name to reporter if empty
    injured = payload.verletzter_name or payload.meldender_name

    # Create ORM row
    inc = Incident(
        construction_site_id = payload.construction_site_id,
        body_part_id = payload.body_part_id,
        injury_type_id = payload.injury_type_id,
        severity_id = payload.severity_id,
        meldender_name = payload.meldender_name,
        verletzter_name = injured,
        beschreibung = payload.beschreibung or None,
        datum = payload.datum,
    )
    g.db.add(inc)
    g.db.flush()  # get inc.id assigned before redirect/JSON

    # Response
    if request.is_json:
        return jsonify({"id": inc.id}), 201
    return redirect(url_for("list_incidents"))


@app.get("/incidents")
def list_incidents():
    incidents = (
        g.db.query(Incident)
        .join(Incident.construction_site)
        .join(Incident.body_part)
        .join(Incident.injury_type)
        .join(Incident.severity)
        .order_by(Incident.id.desc())
        .all()
    )
    return render_template("list.html", incidents=incidents, 
                           days_since_last=_days_since_last(incidents))


@app.get("/dashboards")
def dashboards():
    # --- Pie: Verteilung pro Baustelle ---
    site_counts = (
        g.db.query(ConstructionSite.name, func.count(Incident.id))
        .join(Incident, Incident.construction_site_id == ConstructionSite.id)
        .group_by(ConstructionSite.id, ConstructionSite.name)
        .order_by(func.count(Incident.id).desc())
        .all()
    )
    pie_labels = [name for name, _cnt in site_counts]
    pie_values = [int(_cnt) for _name, _cnt in site_counts]


    # --- Pie 2: Verteilung nach Körperteil ---
    bp_counts = (
        g.db.query(BodyPart.name, func.count(Incident.id))
        .join(Incident, Incident.body_part_id == BodyPart.id)   # nur Teile mit Incidents
        .group_by(BodyPart.id, BodyPart.name)
        .order_by(func.count(Incident.id).desc())
        .all()
    )
    bp_labels = [name for name, _cnt in bp_counts]
    bp_values = [int(_cnt) for _name, _cnt in bp_counts]


    # --- Bar: letzte 30 Tage, täglich ---
    start = datetime.utcnow() - timedelta(days=30)
    raw_days = (
        g.db.query(func.date(Incident.datum), func.count(Incident.id))
        .filter(Incident.datum >= start)
        .group_by(func.date(Incident.datum))
        .order_by(func.date(Incident.datum))
        .all()
    )
    # Map vorhandener Tage -> Count
    by_day = {str(d): int(c) for d, c in raw_days}

    # Lücke füllen: jeden Tag seit 'start' bis heute (UTC)
    days = []
    values = []
    today = datetime.utcnow().date()
    start_day = start.date()
    for i in range((today - start_day).days + 1):
        day_str = (start_day + timedelta(days=i)).isoformat()
        days.append(day_str)
        values.append(by_day.get(day_str, 0))

    return render_template(
        "dashboard.html",
        pie_labels=pie_labels,
        pie_values=pie_values,
        bar_labels=days,
        bar_values=values,
        bp_labels=bp_labels,          
        bp_values=bp_values,
    )


@app.route("/favicon.ico")
def favicon():
    return "", 204


@app.get("/")
def index():
    return render_template(
        "form.html",
        dropdowns={
                    "arten": g.db.query(InjuryType).all(),
                    "koerperteile": g.db.query(BodyPart).all(),
                    "grade": g.db.query(Severity).all(),
                    "sites": g.db.query(ConstructionSite).
                    order_by(ConstructionSite.name).all()
        }
    )


if __name__ == "__main__":
    app.run(debug=True)
