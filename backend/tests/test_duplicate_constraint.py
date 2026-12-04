from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError
from app.database import Base
from app.models import Classroom, Student, User, AttendanceSession, AttendanceRecord
def test_database_rejects_duplicate_session_student():
    engine=create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    S=sessionmaker(bind=engine); db=S()
    c=Classroom(name="Class 10",section="A"); db.add(c); db.flush()
    u=User(email="t@x.com",full_name="Teacher",password_hash="x",role="teacher"); db.add(u); db.flush()
    st=Student(roll_number="10A01",full_name="Student",class_id=c.id,section="A"); db.add(st); db.flush()
    se=AttendanceSession(class_id=c.id,subject="Maths",teacher_id=u.id); db.add(se); db.flush()
    db.add(AttendanceRecord(session_id=se.id,student_id=st.id)); db.commit()
    db.add(AttendanceRecord(session_id=se.id,student_id=st.id))
    try:
        db.commit()
        assert False, "duplicate should fail"
    except IntegrityError:
        db.rollback()
