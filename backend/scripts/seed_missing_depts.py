import sys, os
sys.path.insert(0, os.path.abspath('backend'))
from app.database.connection import SessionLocal
from sqlalchemy import text

db = SessionLocal()
try:
    needed_depts = [
        ("Department of Mathematics", "MATHEMATICS"),
        ("Department of English", "ENGLISH"),
        ("Department of Languages (Tamil / Hindi / French)", "LANGUAGES"),
        ("Department of Commerce - Shift 1", "COMMERCE_S1"),
        ("Department of Commerce - Shift 2", "COMMERCE_S2"),
        ("Department of Commerce (A & F)", "COMMERCE_AF"),
        ("Department of Commerce (ISM & PA)", "COMMERCE_ISM"),
        ("Department of Biotechnology", "BIOTECHNOLOGY"),
        ("Department of Visual Communication", "VISCOM"),
        ("Department of Fashion Designing", "FASHION_DESIGN"),
        ("Department of Film Technology", "FILM_TECH"),
        ("Department of Journalism & Mass Communication", "JMC"),
        ("Department of Psychology", "PSYCHOLOGY"),
    ]
    
    existing = {r[1].lower(): r[0] for r in db.execute(text("SELECT id, name FROM departments")).fetchall()}
    
    for name, code in needed_depts:
        if name.lower() not in existing:
            # institution_id = 1 (FLABS)
            res = db.execute(text("INSERT INTO departments (institution_id, name, created_at) VALUES (1, :name, NOW()) RETURNING id"), {"name": name}).fetchone()
            print(f"Created department: {name} (ID: {res[0]})")
        else:
            print(f"Department already exists: {name} (ID: {existing[name.lower()]})")
            
    db.commit()
    print("All required departments verified in database.")
finally:
    db.close()
