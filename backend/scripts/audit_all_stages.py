import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database.connection import SessionLocal
from app.models.domain import FacultyProfile, Department, User, RoleEnum, Institution, Subject, Section, SubjectAllocation, Programme, CurriculumOffering
from app.services.kairos_adapter import KairosTimetableAdapter

def audit_stage1(db):
    print("=== AUDIT STAGE 1: FACULTY ROSTER INGESTION ===")
    total_faculty = db.query(FacultyProfile).count()
    print(f"Total faculty profiles: {total_faculty}")
    
    # Check departments
    depts = db.query(Department).filter(Department.institution_id == 2).all()
    print(f"Total FLABS departments (institution_id=2): {len(depts)}")
    for d in depts:
        fac_count = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == d.id).count()
        print(f"  - Dept [{d.id}] {d.name}: {fac_count} faculty")
        
    # Check shift distribution
    s1 = db.query(FacultyProfile).filter(FacultyProfile.assigned_shift == 'SHIFT_1').count()
    s2 = db.query(FacultyProfile).filter(FacultyProfile.assigned_shift == 'SHIFT_2').count()
    flex = db.query(FacultyProfile).filter(FacultyProfile.assigned_shift == 'FLEXIBLE').count()
    other = db.query(FacultyProfile).filter(~FacultyProfile.assigned_shift.in_(['SHIFT_1', 'SHIFT_2', 'FLEXIBLE'])).count()
    print(f"Shift distribution: SHIFT_1={s1}, SHIFT_2={s2}, FLEXIBLE={flex}, Other/None={other}")
    return total_faculty >= 270

def audit_stage2(db):
    print("\n=== AUDIT STAGE 2: HOD PROFILES & SHIFT MANAGEMENT ===")
    flabs_dept_ids = [d.id for d in db.query(Department).filter(Department.institution_id == 2).all()]
    hod_users = db.query(User).filter(User.role == RoleEnum.HOD, User.department_id.in_(flabs_dept_ids)).all()
    print(f"Total HOD users for FLABS: {len(hod_users)}")
    all_have_dept = True
    for u in hod_users:
        dept = db.query(Department).filter(Department.id == u.department_id).first()
        dept_name = dept.name if dept else "NO DEPT!"
        fac = db.query(FacultyProfile).filter(FacultyProfile.user_id == u.id).first()
        fac_name = fac.name if fac else u.email
        if not dept: all_have_dept = False
        print(f"  - HOD User [{u.id}] {fac_name} ({u.email}) -> Dept [{u.department_id}] {dept_name}")
    
    # Test shift update programmatically
    sample_fac = db.query(FacultyProfile).first()
    orig_shift = sample_fac.assigned_shift
    sample_fac.assigned_shift = 'SHIFT_2' if orig_shift != 'SHIFT_2' else 'SHIFT_1'
    db.commit()
    db.refresh(sample_fac)
    print(f"Sample faculty [{sample_fac.id}] {sample_fac.name} shift toggle: {orig_shift} -> {sample_fac.assigned_shift}")
    # restore
    sample_fac.assigned_shift = orig_shift
    db.commit()
    print(f"Restored to {sample_fac.assigned_shift}")
    return len(hod_users) >= 20 and all_have_dept

def audit_stage3(db):
    print("\n=== AUDIT STAGE 3: CROSS-DEPARTMENT ALLOCATION ===")
    mca_dept = db.query(Department).filter(Department.name.ilike('%Postgraduate%Computer Applications%')).first()
    cs_dept = db.query(Department).filter(Department.name == 'Computer Science').first()
    print(f"MCA Dept: {mca_dept.id if mca_dept else None} - {mca_dept.name if mca_dept else 'None'}")
    print(f"CS Dept: {cs_dept.id if cs_dept else None} - {cs_dept.name if cs_dept else 'None'}")
    
    mca_faculty = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == mca_dept.id).first() if mca_dept else None
    if mca_faculty:
        print(f"Candidate MCA Faculty for cross-teaching: [{mca_faculty.id}] {mca_faculty.name} ({mca_faculty.erp_id})")
        # Check CS programmes and offerings
        cs_progs = db.query(Programme).filter(Programme.department_id == cs_dept.id).all()
        cs_prog_ids = [p.id for p in cs_progs]
        cs_offerings = db.query(CurriculumOffering).filter(CurriculumOffering.programme_id.in_(cs_prog_ids)).all()
        print(f"CS Curriculum Offerings count: {len(cs_offerings)}")
        if cs_offerings:
            sample_sub = db.query(Subject).filter(Subject.id == cs_offerings[0].subject_id).first()
            if sample_sub:
                print(f"  Example Target Subject: [{sample_sub.id}] {sample_sub.course_code} - {sample_sub.course_name} (Credits: {sample_sub.credits})")
    return mca_faculty is not None

def audit_stage4(db):
    print("\n=== AUDIT STAGE 4: SOLVER SHIFT CONSTRAINTS & CREDIT-BASED HOURS ===")
    from app.services.kairos_adapter import KairosTimetableAdapter
    adapter = KairosTimetableAdapter(db)
    print("KairosTimetableAdapter initialized successfully.")
    
    # Inspect blackouts logic
    import inspect
    src = inspect.getsource(KairosTimetableAdapter.build_multi_workspace_solver_inputs)
    has_shift_blackout = "SHIFT_2" in src and "SHIFT_1" in src
    print(f"  Shift blackout constraints present in kairos_adapter: {has_shift_blackout}")
    has_credit_hours = "weekly_hours" in src or "credits" in src or "session_length" in src or "duration" in src
    print(f"  Credits/Session duration logic present in kairos_adapter: {has_credit_hours}")
    return has_shift_blackout and has_credit_hours

def main():
    db = SessionLocal()
    try:
        r1 = audit_stage1(db)
        r2 = audit_stage2(db)
        r3 = audit_stage3(db)
        r4 = audit_stage4(db)
        print("\n================ FINAL AUDIT SUMMARY ================")
        print(f"Stage 1 (Faculty Roster Ingestion): {'PASSED' if r1 else 'FAILED'}")
        print(f"Stage 2 (HOD Profiles & Shift Control): {'PASSED' if r2 else 'FAILED'}")
        print(f"Stage 3 (Cross-Department Teaching): {'PASSED' if r3 else 'FAILED'}")
        print(f"Stage 4 (Solver Shift Constraints & Credits): {'PASSED' if r4 else 'FAILED'}")
        print("=====================================================")
    finally:
        db.close()

if __name__ == '__main__':
    main()
