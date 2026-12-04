from datetime import datetime, timezone, date, time as dt_time
from zoneinfo import ZoneInfo
import io, csv, math, struct
from pydantic import BaseModel, Field
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .config import settings
from .database import Base, engine, get_db, SessionLocal
from . import models, schemas
from .security import hash_password, verify_password, create_token, current_user, require_roles


app = FastAPI(title="SmartAttend API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in settings.cors_origins.split(",")], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if not db.query(models.User).filter_by(email=settings.bootstrap_admin_email).first():
            db.add(models.User(email=settings.bootstrap_admin_email, full_name="System Administrator", password_hash=hash_password(settings.bootstrap_admin_password), role="admin"))
            db.commit()
    finally: db.close()

@app.get("/")
def root(): return {"name":"SmartAttend API","docs":"/docs"}

@app.post("/api/auth/login")
def login(data: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.query(models.User).filter_by(email=data.email).first()
    if not user or not verify_password(data.password, user.password_hash): raise HTTPException(401, "Incorrect email or password")
    return {"access_token": create_token(user), "token_type":"bearer", "user": schemas.UserOut.model_validate(user).model_dump()}

@app.get("/api/auth/me", response_model=schemas.UserOut)
def me(user=Depends(current_user)): return user

@app.post("/api/users", response_model=schemas.UserOut)
def create_user(data: schemas.UserCreate, db: Session=Depends(get_db), admin=Depends(require_roles("admin"))):
    if data.role not in ("admin","teacher","student"): raise HTTPException(400,"Invalid role")
    if db.query(models.User).filter_by(email=data.email).first(): raise HTTPException(409,"Email already exists")
    u=models.User(email=data.email,full_name=data.full_name,password_hash=hash_password(data.password),role=data.role)
    db.add(u); db.commit(); db.refresh(u); return u

@app.post("/api/classes", response_model=schemas.ClassOut)
def create_class(data: schemas.ClassIn, db: Session=Depends(get_db), user=Depends(require_roles("admin"))):
    c=models.Classroom(**data.model_dump()); db.add(c); db.commit(); db.refresh(c); return c

@app.get("/api/classes", response_model=list[schemas.ClassOut])
def classes(db: Session=Depends(get_db), user=Depends(current_user)):
    return db.query(models.Classroom).order_by(models.Classroom.name).all()

@app.get("/api/classes/{class_id}/students", response_model=list[schemas.StudentOut])
def class_students(class_id:int, db:Session=Depends(get_db), user=Depends(current_user)):
    return db.query(models.Student).filter_by(class_id=class_id,is_active=True).all()

@app.post("/api/students", response_model=schemas.StudentOut)
def create_student(data:schemas.StudentIn, db:Session=Depends(get_db), user=Depends(require_roles("admin"))):
    if not db.get(models.Classroom,data.class_id): raise HTTPException(404,"Class not found")
    if db.query(models.Student).filter_by(roll_number=data.roll_number).first(): raise HTTPException(409,"Roll number already exists")
    s=models.Student(**data.model_dump()); db.add(s); db.commit(); db.refresh(s); return s

@app.get("/api/students", response_model=list[schemas.StudentOut])
def students(db:Session=Depends(get_db), user=Depends(current_user)):
    return db.query(models.Student).filter_by(is_active=True).all()

class FaceDescriptorIn(BaseModel):
    descriptor: list[float] = Field(..., min_length=128, max_length=128)


FACE_MODEL_ID = "face-api-ssd-mobilenetv1-128"


def validate_descriptor(values: list[float]) -> bytes:
    if len(values) != 128:
        raise HTTPException(422, "Invalid face descriptor. Expected 128 values.")
    if not all(math.isfinite(float(value)) for value in values):
        raise HTTPException(422, "Face descriptor contains invalid numbers.")
    return struct.pack("<128f", *[float(value) for value in values])


def descriptor_distance(left: bytes, right: bytes) -> float:
    if len(left) != 512 or len(right) != 512:
        return 999.0
    a = struct.unpack("<128f", left)
    b = struct.unpack("<128f", right)
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


@app.post("/api/faces/{student_id}/enroll")
def enroll_face(student_id: int, data: FaceDescriptorIn,
                db: Session = Depends(get_db), user=Depends(require_roles("admin"))):
    student = db.get(models.Student, student_id)
    if not student:
        raise HTTPException(404, "Student not found")
    vector = validate_descriptor(data.descriptor)
    face = db.query(models.FaceEmbedding).filter_by(student_id=student_id).first()
    if face:
        face.vector = vector
        face.model_name = FACE_MODEL_ID
    else:
        db.add(models.FaceEmbedding(
            student_id=student_id, vector=vector, model_name=FACE_MODEL_ID
        ))
    db.commit()
    return {"message": "Face enrollment saved", "student_id": student_id}

@app.delete("/api/faces/{student_id}")
def delete_face(student_id:int, db:Session=Depends(get_db), user=Depends(require_roles("admin"))):
    face=db.query(models.FaceEmbedding).filter_by(student_id=student_id).first()
    if face: db.delete(face); db.commit()
    return {"message":"Face data deleted"}

@app.post("/api/sessions/start")
def start_session(data:schemas.SessionIn, db:Session=Depends(get_db), user=Depends(require_roles("admin","teacher"))):
    if not db.get(models.Classroom,data.class_id): raise HTTPException(404,"Class not found")
    s=models.AttendanceSession(class_id=data.class_id,subject=data.subject,teacher_id=user.id,status="active")
    db.add(s); db.commit(); db.refresh(s); return {"id":s.id,"status":s.status,"class_id":s.class_id,"subject":s.subject}

def get_session_or_404(sid,db):
    s=db.get(models.AttendanceSession,sid)
    if not s: raise HTTPException(404,"Session not found")
    return s
@app.post("/api/sessions/{sid}/pause")
def pause(sid:int,db:Session=Depends(get_db),user=Depends(require_roles("admin","teacher"))):
    s=get_session_or_404(sid,db)
    if s.status!="active": raise HTTPException(409,"Session is not active")
    s.status="paused"; db.commit(); return {"status":s.status}
@app.post("/api/sessions/{sid}/resume")
def resume(sid:int,db:Session=Depends(get_db),user=Depends(require_roles("admin","teacher"))):
    s=get_session_or_404(sid,db)
    if s.status!="paused": raise HTTPException(409,"Session is not paused")
    s.status="active"; db.commit(); return {"status":s.status}
@app.post("/api/sessions/{sid}/end")
def end_session(sid:int,db:Session=Depends(get_db),user=Depends(require_roles("admin","teacher"))):
    s=get_session_or_404(sid,db)
    if s.status=="ended": return {"status":"ended","message":"Session already ended"}
    enrolled=db.query(models.Student).filter_by(class_id=s.class_id,is_active=True).all()
    present={r.student_id for r in db.query(models.AttendanceRecord).filter_by(session_id=sid).all()}
    for st in enrolled:
        if st.id not in present: db.add(models.AttendanceRecord(session_id=sid,student_id=st.id,status="ABSENT",source="AUTO"))
    s.status="ended"; s.ended_at=datetime.now(timezone.utc); db.commit()
    return {"status":"ended","present":len(present),"absent":len(enrolled)-len(present)}

@app.get("/api/sessions")
def list_sessions(db:Session=Depends(get_db),user=Depends(current_user)):
    return [{"id":s.id,"class_id":s.class_id,"subject":s.subject,"status":s.status,"started_at":s.started_at} for s in db.query(models.AttendanceSession).order_by(models.AttendanceSession.id.desc()).limit(100).all()]

@app.post("/api/recognition/{session_id}")
def recognize(session_id: int, data: FaceDescriptorIn,
              db: Session = Depends(get_db), user=Depends(require_roles("admin", "teacher"))):
    session = get_session_or_404(session_id, db)
    if session.status != "active":
        raise HTTPException(409, "Attendance session is not active")

    probe = validate_descriptor(data.descriptor)
    candidates = (
        db.query(models.Student, models.FaceEmbedding)
        .join(models.FaceEmbedding)
        .filter(
            models.Student.class_id == session.class_id,
            models.Student.is_active == True,
            models.FaceEmbedding.model_name == FACE_MODEL_ID,
        )
        .all()
    )

    best_student = None
    best_distance = float("inf")
    for student, face in candidates:
        distance = descriptor_distance(probe, face.vector)
        if distance < best_distance:
            best_student, best_distance = student, distance

    # face-api.js commonly uses 0.6 as a starting Euclidean-distance threshold.
    # Validate/tune this threshold with real classroom lighting and camera tests.
    if best_student is None or best_distance > 0.60:
        return {
            "result": "UNKNOWN",
            "message": "No matching enrolled student found",
            "distance": round(best_distance, 3) if best_student else None,
        }

    existing = db.query(models.AttendanceRecord).filter_by(
        session_id=session_id, student_id=best_student.id
    ).first()
    if existing:
        return {
            "result": "ALREADY_MARKED",
            "student": best_student.full_name,
            "roll_number": best_student.roll_number,
            "status": existing.status,
            "marked_at": existing.marked_at,
            "distance": round(best_distance, 3),
        }

    record = models.AttendanceRecord(
        session_id=session_id, student_id=best_student.id,
        status="PRESENT", source="FACE"
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(models.AttendanceRecord).filter_by(
            session_id=session_id, student_id=best_student.id
        ).first()
        return {
            "result": "ALREADY_MARKED",
            "student": best_student.full_name,
            "roll_number": best_student.roll_number,
            "status": existing.status,
            "marked_at": existing.marked_at,
        }
    db.refresh(record)
    return {
        "result": "MARKED",
        "student": best_student.full_name,
        "roll_number": best_student.roll_number,
        "status": "PRESENT",
        "marked_at": record.marked_at,
        "distance": round(best_distance, 3),
    }

@app.get("/api/attendance/session/{sid}")
def session_attendance(sid:int,db:Session=Depends(get_db),user=Depends(current_user)):
    rows=db.query(models.AttendanceRecord,models.Student).join(models.Student).filter(models.AttendanceRecord.session_id==sid).all()
    return [{"id":r.id,"roll_number":st.roll_number,"student":st.full_name,"status":r.status,"marked_at":r.marked_at,"source":r.source} for r,st in rows]

@app.put("/api/attendance/{record_id}/correct")
def correct_attendance(record_id:int,data:schemas.CorrectIn,db:Session=Depends(get_db),user=Depends(require_roles("admin","teacher"))):
    if data.status not in ("PRESENT","ABSENT","LATE"): raise HTTPException(400,"Invalid status")
    r=db.get(models.AttendanceRecord,record_id)
    if not r: raise HTTPException(404,"Attendance record not found")
    db.add(models.AuditLog(attendance_id=r.id,changed_by=user.id,old_status=r.status,new_status=data.status,reason=data.reason))
    r.status=data.status; r.source="MANUAL"; db.commit()
    return {"message":"Attendance corrected","status":r.status}


@app.get("/api/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db), user=Depends(current_user)):
    local_tz = ZoneInfo("Asia/Kolkata")
    today_start = datetime.combine(datetime.now(local_tz).date(), dt_time.min, tzinfo=local_tz).astimezone(timezone.utc)
    total_students = db.query(models.Student).filter_by(is_active=True).count()
    total_classes = db.query(models.Classroom).count()
    sessions_today = db.query(models.AttendanceSession).filter(models.AttendanceSession.started_at >= today_start).count()
    records = db.query(models.AttendanceRecord).filter(models.AttendanceRecord.marked_at >= today_start).all()
    return {"total_students": total_students, "total_classes": total_classes,
            "today_present_records": sum(r.status in ("PRESENT", "LATE") for r in records),
            "today_absent_records": sum(r.status == "ABSENT" for r in records),
            "today_sessions": sessions_today}

@app.get("/api/attendance/today")
def attendance_today(class_id: int | None = None, db: Session = Depends(get_db), user=Depends(current_user)):
    local_tz = ZoneInfo("Asia/Kolkata")
    start = datetime.combine(datetime.now(local_tz).date(), dt_time.min, tzinfo=local_tz).astimezone(timezone.utc)
    q = db.query(models.AttendanceRecord, models.Student, models.AttendanceSession).join(
        models.Student, models.AttendanceRecord.student_id == models.Student.id
    ).join(models.AttendanceSession, models.AttendanceRecord.session_id == models.AttendanceSession.id).filter(
        models.AttendanceRecord.marked_at >= start)
    if class_id:
        q = q.filter(models.AttendanceSession.class_id == class_id)
    return [{"id": r.id, "roll_number": st.roll_number, "student": st.full_name,
             "class_id": se.class_id, "subject": se.subject, "status": r.status,
             "marked_at": r.marked_at, "source": r.source}
            for r, st, se in q.order_by(models.AttendanceRecord.marked_at.desc()).all()]

@app.get("/api/reports/monthly.xlsx")
def monthly_excel(year: int, month: int, class_id: int | None = None,
                  db: Session = Depends(get_db), user=Depends(current_user)):
    if month < 1 or month > 12: raise HTTPException(400, "Month must be between 1 and 12")
    from calendar import monthrange
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    local_tz = ZoneInfo("Asia/Kolkata")
    start = datetime(year, month, 1, 0, 0, 0, tzinfo=local_tz).astimezone(timezone.utc)
    end = datetime(year, month, monthrange(year, month)[1], 23, 59, 59, tzinfo=local_tz).astimezone(timezone.utc)
    q = db.query(models.AttendanceRecord, models.Student, models.AttendanceSession, models.Classroom).join(
        models.Student, models.AttendanceRecord.student_id == models.Student.id
    ).join(models.AttendanceSession, models.AttendanceRecord.session_id == models.AttendanceSession.id).join(
        models.Classroom, models.AttendanceSession.class_id == models.Classroom.id
    ).filter(models.AttendanceRecord.marked_at >= start, models.AttendanceRecord.marked_at <= end)
    if class_id: q = q.filter(models.AttendanceSession.class_id == class_id)
    rows = q.order_by(models.Classroom.name, models.Student.roll_number, models.AttendanceRecord.marked_at).all()
    wb = Workbook(); ws = wb.active; ws.title = "Monthly Attendance"
    ws.append(["Date", "Roll Number", "Student", "Class", "Section", "Subject", "Status", "Time", "Source"])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="243B64")
        cell.alignment = Alignment(horizontal="center")
    for rec, st, sess, classroom in rows:
        marked = rec.marked_at
        ws.append([marked.date().isoformat() if marked else "", st.roll_number, st.full_name,
                   classroom.name, st.section, sess.subject, rec.status,
                   marked.strftime("%H:%M:%S") if marked else "", rec.source])
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    for col in ws.columns:
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(max(len(str(c.value or "")) for c in col)+2, 12), 32)
    output = io.BytesIO(); wb.save(output); output.seek(0)
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="smartattend-{year}-{month:02d}.xlsx"'})

@app.get("/api/reports/session/{sid}.csv")
def export_csv(sid:int,db:Session=Depends(get_db),user=Depends(current_user)):
    rows=db.query(models.AttendanceRecord,models.Student).join(models.Student).filter(models.AttendanceRecord.session_id==sid).all()
    buf=io.StringIO(); w=csv.writer(buf); w.writerow(["Roll Number","Student","Status","Marked At","Source"])
    for r,st in rows: w.writerow([st.roll_number,st.full_name,r.status,r.marked_at,r.source])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]),media_type="text/csv",headers={"Content-Disposition":f"attachment; filename=session-{sid}-attendance.csv"})
