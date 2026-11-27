import sys, os
sys.path.insert(0, os.path.abspath('backend'))
import openpyxl
from app.database.connection import SessionLocal
from sqlalchemy import text
import re

wb = openpyxl.load_workbook(r'backend/data/institutions/FLABS/workspaces/FSH Faculty Details- As on June 2026 (1).xlsx', data_only=True)
ws = wb['FSH']

DEPT_MAP = {
    'COMPUTER SCIENCE': 1,
    'AI & ML': 2,
    'DATA SCIENCE': 3,
    'BCA & BCA GEN AI': 4,
    'MCA & MCA GEN AI': 5,
    'CYBER SECURITY': 6,
    'MATHEMATICS': 9,
    'LCS -ENGLISH': 10,
    'LCS -TAMIL': 11,
    'LCS-TAMIL': 11,
    'LCS- HINDI': 11,
    'COMMERCE - BATCH I': 12, # Shift 1
    'COMMERCE - BATCH II': 13, # Shift 2
    'COMMERCE - A & F': 14,
    'COMMERCE - ISM, PA & IAF': 15,
    'BIOTECHNOLOGY': 16,
    'VISUAL COMMUNICATION': 17,
    'FASHION DESIGNING': 18,
    'FILM TECHNOLOGY': 19,
    'JMC': 20,
    'PSYCHOLOGY': 21,
}

# Explicit department leads to designate as HOD
# (either designated HoD in sheet or first senior faculty of the department)
DEPT_LEADS = {
    1: 'Dr. ANGELINE CHRISTOBEL Y',
    2: 'Dr. S. SUBBAIAH',
    3: 'Dr.N.VIJAYALAKSHMI',
    4: 'Dr. S. UMA SHANKARI',
    5: 'Dr. R. AGUSTHIYAR',
    6: 'Dr. J. JEBAMALAR TAMILSELVI',
    9: 'Dr HARIKRISHNAN T',
    10: 'Dr. SRIDEVI. T',
    11: 'Dr. K. CHITRA',
    12: 'Dr.T.V.AMBULI',
    13: 'DR J KUMAR',
    14: 'Dr.V.DEEPA',
    15: 'Dr.D.JANIS BIBIYANA',
    16: 'Dr. M. KAMARAJ',
    17: 'Dr. Prabakaran V',
    18: 'Dr. V. BHANU REKHA',
    19: 'Dr. S. Shanmuga Nathan',
    20: 'Ms. P.S.Padmavathy',
    21: 'Dr.M.Jayalakshmi'
}

db = SessionLocal()
try:
    for dept_id, lead_name in DEPT_LEADS.items():
        clean_lead = re.sub(r'[^a-zA-Z0-9]', '', lead_name).lower()
        profiles = db.execute(text("SELECT id, user_id, name, designation FROM faculty_profiles WHERE home_department_id = :d"), {"d": dept_id}).fetchall()
        
        target = None
        for p in profiles:
            p_clean = re.sub(r'[^a-zA-Z0-9]', '', p[2]).lower()
            if clean_lead in p_clean or p_clean in clean_lead or 'head' in p[3].lower() or 'hod' in p[3].lower():
                target = p
                break
        if not target and profiles:
            target = profiles[0]
            
        if target:
            db.execute(text("UPDATE users SET role = 'HOD', department_id = :dept_id WHERE id = :uid"), {
                "dept_id": dept_id,
                "uid": target[1]
            })
            # Also ensure designation reflects HoD
            desig = target[3]
            if 'head' not in desig.lower() and 'hod' not in desig.lower():
                desig = f"{desig} & HoD"
                db.execute(text("UPDATE faculty_profiles SET designation = :desig WHERE id = :fid"), {
                    "desig": desig,
                    "fid": target[0]
                })
            print(f"Set HOD for Dept {dept_id}: User {target[1]} - {target[2]} ({desig})")
            
    db.commit()
    print("All Department Leads successfully updated to HOD role!")
finally:
    db.close()
