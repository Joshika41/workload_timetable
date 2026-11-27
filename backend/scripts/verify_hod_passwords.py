import sys, os
sys.path.insert(0, os.path.abspath('backend'))
from app.database.connection import SessionLocal
from sqlalchemy import text
from app.auth.jwt import verify_password, get_password_hash

db = SessionLocal()
try:
    users = db.execute(text("SELECT id, email, hashed_password, role, department_id FROM users WHERE role = 'HOD' LIMIT 5")).fetchall()
    for u in users:
        print(f"User {u[0]}: {u[1]}, Role: {u[3]}, Dept: {u[4]}")
        matched = False
        for pw in ['123456', 'password', 'srm@123', 'admin']:
            if verify_password(pw, u[2]):
                print(f"   -> Password matches: '{pw}'")
                matched = True
                break
        if not matched:
            print("   -> No match among defaults. Resetting to 123456...")
            h = get_password_hash("123456")
            db.execute(text("UPDATE users SET hashed_password = :h WHERE id = :id"), {"h": h, "id": u[0]})
            db.commit()
            print("   -> Successfully set password to '123456'")
finally:
    db.close()
