import sys, os
sys.path.insert(0, os.path.abspath('backend'))
from app.database.connection import SessionLocal
from sqlalchemy import text

db = SessionLocal()
try:
    hods = db.execute(text("""
        SELECT u.id, u.email, u.role, fp.name, fp.designation, d.name, d.id
        FROM users u
        JOIN faculty_profiles fp ON fp.user_id = u.id
        JOIN departments d ON u.department_id = d.id
        WHERE u.role = 'HOD' 
           OR fp.designation ILIKE '%head%' 
           OR fp.designation ILIKE '%hod%'
        ORDER BY d.id
    """)).fetchall()
    print(f"Total HOD matching users in DB: {len(hods)}")
    for h in hods:
        print(f"  Dept {h[6]} ({h[5]}): User {h[0]} - {h[3]} ({h[4]}) [Role: {h[2]}]")
        
    print("\nDepartments with NO HOD user:")
    depts = db.execute(text("SELECT id, name FROM departments WHERE institution_id = 1 ORDER BY id")).fetchall()
    hod_dept_ids = set(h[6] for h in hods)
    for d in depts:
        if d[0] not in hod_dept_ids:
            print(f"  Missing HOD: Dept {d[0]} - {d[1]}")
finally:
    db.close()
