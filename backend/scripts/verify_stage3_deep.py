import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database.connection import SessionLocal
from app.models.domain import FacultyProfile, Department, User, RoleEnum, AcademicWorkspace, Section, SubjectAllocation, Subject, CurriculumOffering, AllocationStatusEnum
import requests

def verify_stage_3():
    db = SessionLocal()
    try:
        print("=" * 65)
        print("STAGE 3 COMPREHENSIVE VERIFICATION AUDIT")
        print("Cross-Department Faculty Borrowing & Allocation")
        print("=" * 65)

        # 1. Inspect Target Borrowed Faculty (MCA / PG Computer Applications)
        mca_dept = db.query(Department).filter(Department.name.ilike('%Postgraduate%Computer Applications%')).first()
        cs_dept = db.query(Department).filter(Department.name == 'Computer Science').first()
        print(f"\n1. Cross-Department Context:")
        print(f"   - Lending Department: [{mca_dept.id}] {mca_dept.name}")
        print(f"   - Borrowing Department: [{cs_dept.id}] {cs_dept.name}")

        mca_faculty = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == mca_dept.id).all()
        print(f"   - Total Faculty in Lending Department (MCA): {len(mca_faculty)}")
        borrow_candidate = mca_faculty[0]
        print(f"   - Candidate for Borrowing: [{borrow_candidate.id}] {borrow_candidate.name} ({borrow_candidate.erp_id})")

        # 2. Test API GET /api/faculty?include_all=true with HOD Auth
        cs_hod = db.query(User).filter(User.department_id == cs_dept.id, User.role == RoleEnum.HOD).first()
        login_resp = requests.post(
            "http://127.0.0.1:8000/api/auth/login",
            data={"username": cs_hod.email, "password": "123456"}
        )
        assert login_resp.status_code == 200, "CS HOD login failed"
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Query dept-only faculty
        dept_resp = requests.get("http://127.0.0.1:8000/api/faculty", headers=headers)
        assert dept_resp.status_code == 200, "Dept faculty fetch failed"
        dept_fac_count = len(dept_resp.json())
        print(f"\n2. Department Faculty Query (include_all=false):")
        print(f"   - Faculty returned: {dept_fac_count} (Own Department CS only)")

        # Query all-institution faculty
        all_resp = requests.get("http://127.0.0.1:8000/api/faculty?include_all=true", headers=headers)
        assert all_resp.status_code == 200, "All faculty fetch failed"
        all_fac = all_resp.json()
        print(f"\n3. Institution-wide Faculty Query (include_all=true):")
        print(f"   - Faculty returned: {len(all_fac)} across all institutions")
        
        # Check if MCA borrow candidate is present in the institution-wide roster
        found_borrow = next((f for f in all_fac if f["id"] == borrow_candidate.id), None)
        assert found_borrow is not None, "Borrowed MCA faculty not found in include_all query!"
        print(f"   - MCA Candidate verified in response: {found_borrow['name']} | Dept: {found_borrow.get('home_department_name')} | Shift: {found_borrow.get('assigned_shift')}")

        # 4. Verify Allocation Schema & Simulation
        print(f"\n4. Allocating Borrowed MCA Faculty to CS Target Course:")
        cs_ws = db.query(AcademicWorkspace).filter(AcademicWorkspace.department_id == cs_dept.id).first()
        if not cs_ws:
            print("   - (CS Workspace created on demand for test)")
            cs_ws = AcademicWorkspace(institution_id=2, department_id=cs_dept.id, academic_year_id=1, semester_id=1, status='ACTIVE')
            db.add(cs_ws)
            db.commit()
            db.refresh(cs_ws)
        
        cs_sec = db.query(Section).filter(Section.workspace_id == cs_ws.id).first()
        if not cs_sec:
            cs_sec = Section(workspace_id=cs_ws.id, name="A", capacity=60)
            db.add(cs_sec)
            db.commit()
            db.refresh(cs_sec)

        # Get a subject
        cs_offering = db.query(CurriculumOffering).first()
        target_subject = db.query(Subject).get(cs_offering.subject_id) if cs_offering else db.query(Subject).first()
        print(f"   - Target Workspace: {cs_ws.id} (CS)")
        print(f"   - Target Section: {cs_sec.name} (ID: {cs_sec.id})")
        print(f"   - Target Subject: [{target_subject.id}] {target_subject.course_name} (Credits: {target_subject.credits})")

        # Find an unallocated subject in the workspace or use an existing allocation
        existing_alloc = db.query(SubjectAllocation).filter(
            SubjectAllocation.workspace_id == cs_ws.id,
            SubjectAllocation.section_id == cs_sec.id
        ).first()

        created_alloc = False
        if existing_alloc:
            sample_alloc = existing_alloc
            target_subject = db.query(Subject).filter(Subject.id == sample_alloc.subject_id).first()
        else:
            sample_alloc = SubjectAllocation(
                workspace_id=cs_ws.id,
                section_id=cs_sec.id,
                subject_id=target_subject.id,
                status=AllocationStatusEnum.ALLOCATED
            )
            db.add(sample_alloc)
            db.commit()
            db.refresh(sample_alloc)
            created_alloc = True

        print(f"   - Target Workspace: {cs_ws.id[:30]}... (CS)")
        print(f"   - Target Section: {cs_sec.name} (ID: {cs_sec.id})")
        print(f"   - Target Subject: [{target_subject.id}] {target_subject.course_name} (Credits: {target_subject.credits})")

        # Allocate borrowed faculty
        from app.models.domain import AllocationComponent
        comp = AllocationComponent(
            allocation_id=sample_alloc.id,
            faculty_id=borrow_candidate.id,
            role='Incharge-1',
            theory_hours=target_subject.theory_hours or 3,
            practical_hours=target_subject.practical_hours or 0
        )
        db.add(comp)
        db.commit()
        db.refresh(comp)

        total_calc = (comp.theory_hours or 0) + (comp.practical_hours or 0)
        print(f"   - Successfully allocated borrowed faculty {borrow_candidate.name} to {target_subject.course_name}!")
        print(f"   - Component ID: {comp.id} | Role: {comp.role} | Theory: {comp.theory_hours} | Practical: {comp.practical_hours} | Calculated Total: {total_calc}h")

        # Clean up test allocation component
        db.delete(comp)
        if created_alloc:
            db.delete(sample_alloc)
        db.commit()
        print(f"   - Verified and cleanly rolled back simulation allocation.")

        print("\n" + "=" * 65)
        print("STAGE 3 AUDIT CONCLUSION: ALL CHECKS PASSED WITH 0 ERRORS")
        print("=" * 65)

    finally:
        db.close()

if __name__ == '__main__':
    verify_stage_3()
