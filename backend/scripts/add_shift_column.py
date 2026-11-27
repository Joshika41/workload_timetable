import sys, os
sys.path.insert(0, os.path.abspath('backend'))
from app.database.connection import SessionLocal
from sqlalchemy import text

db = SessionLocal()
try:
    cols = [c[0] for c in db.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'faculty_profiles'")).fetchall()]
    print('Current cols:', cols)
    if 'assigned_shift' not in cols:
        print('Adding assigned_shift column to faculty_profiles...')
        db.execute(text("ALTER TABLE faculty_profiles ADD COLUMN assigned_shift VARCHAR(20) DEFAULT 'SHIFT_1'"))
        db.commit()
        print('assigned_shift column added successfully!')
    else:
        print('assigned_shift already exists.')
finally:
    db.close()
