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

db = SessionLocal()
try:
    # Build maps of existing profiles
    existing_profiles = db.execute(text("SELECT id, user_id, erp_id, name FROM faculty_profiles")).fetchall()
    fac_by_user = {r[1]: r[0] for r in existing_profiles if r[1]}
    fac_by_erp = {r[2].strip().lower(): r[0] for r in existing_profiles if r[2]}
    fac_by_name = {re.sub(r'[^a-zA-Z0-9]', '', r[3]).lower(): r[0] for r in existing_profiles if r[3]}
    
    users = {r[0].lower(): r[1] for r in db.execute(text("SELECT email, id FROM users")).fetchall() if r[0]}
    
    inserted_count = 0
    updated_count = 0
    
    for r in range(5, ws.max_row+1):
        excel_dept = ws.cell(r, 2).value
        raw_name = ws.cell(r, 3).value
        erp_code = ws.cell(r, 4).value
        desig = ws.cell(r, 5).value
        phone = ws.cell(r, 8).value
        official_mail = ws.cell(r, 10).value
        personal_mail = ws.cell(r, 9).value
        
        if not excel_dept or not raw_name:
            continue
            
        dept_key = str(excel_dept).strip()
        target_dept_id = DEPT_MAP.get(dept_key)
        if not target_dept_id:
            continue
            
        name = str(raw_name).strip()
        clean_name_key = re.sub(r'[^a-zA-Z0-9]', '', name).lower()
        erp_id = str(erp_code).strip() if erp_code else None
        designation = str(desig).strip() if desig else 'Assistant Professor'
        phone_str = str(phone).strip() if phone else None
        
        shift = 'SHIFT_2' if (target_dept_id == 13 or 'shift-2' in name.lower() or 'batch ii' in dept_key.lower()) else 'SHIFT_1'
        
        if 'head' in designation.lower() or 'hod' in designation.lower():
            target_workload = 8
        elif 'associate' in designation.lower() or 'professor' in designation.lower():
            target_workload = 12
        else:
            target_workload = 16
            
        # Determine unique email
        if official_mail and '@' in str(official_mail):
            email = str(official_mail).strip().lower()
        elif personal_mail and '@' in str(personal_mail):
            email = str(personal_mail).strip().lower()
        else:
            email = f"{clean_name_key}_{erp_id or r}@srmist.edu.in"
            
        # Match existing faculty
        fac_id = None
        if erp_id and erp_id.lower() in fac_by_erp:
            fac_id = fac_by_erp[erp_id.lower()]
        elif clean_name_key in fac_by_name:
            fac_id = fac_by_name[clean_name_key]
            
        if fac_id:
            db.execute(text("""
                UPDATE faculty_profiles 
                SET home_department_id = :dept_id,
                    designation = :desig,
                    erp_id = COALESCE(erp_id, :erp_id),
                    assigned_shift = COALESCE(assigned_shift, :shift)
                WHERE id = :fid
            """), {
                'dept_id': target_dept_id,
                'desig': designation,
                'erp_id': erp_id,
                'shift': shift,
                'fid': fac_id
            })
            updated_count += 1
        else:
            # Check or create User
            user_id = users.get(email)
            if user_id and user_id in fac_by_user:
                # That user already has a faculty profile, generate a distinctive email
                email = f"{clean_name_key}_row{r}@srmist.edu.in"
                user_id = None
                
            if not user_id:
                dummy_hash = "$2b$12$KIXe8s4r/mIuDkY8B2YF.eQhL8Y3j2uE1Z.pD1b4n7Q"
                user_res = db.execute(text("""
                    INSERT INTO users (email, hashed_password, role, department_id, is_active, created_at)
                    VALUES (:email, :pwd, 'FACULTY', :dept_id, true, NOW())
                    RETURNING id
                """), {
                    'email': email,
                    'pwd': dummy_hash,
                    'dept_id': target_dept_id
                }).fetchone()
                user_id = user_res[0]
                users[email] = user_id
                
            # Create FacultyProfile
            new_fac = db.execute(text("""
                INSERT INTO faculty_profiles (
                    user_id, erp_id, name, designation, phone, 
                    home_department_id, faculty_type, is_placeholder, is_dummy,
                    seniority_index, target_workload, campus_work_hours, assigned_shift
                ) VALUES (
                    :uid, :erp_id, :name, :desig, :phone,
                    :dept_id, 'FULL_TIME', false, false,
                    100, :target_wl, 0, :shift
                ) RETURNING id
            """), {
                'uid': user_id,
                'erp_id': erp_id,
                'name': name,
                'desig': designation,
                'phone': phone_str,
                'dept_id': target_dept_id,
                'target_wl': target_workload,
                'shift': shift
            }).fetchone()
            
            inserted_count += 1
            fac_by_user[user_id] = new_fac[0]
            fac_by_name[clean_name_key] = new_fac[0]
            if erp_id:
                fac_by_erp[erp_id.lower()] = new_fac[0]
                
    db.commit()
    print(f"Master Ingestion Finished: Inserted {inserted_count} new faculty, Updated {updated_count} existing faculty.")
finally:
    db.close()
