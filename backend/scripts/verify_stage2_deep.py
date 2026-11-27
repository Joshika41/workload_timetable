import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database.connection import SessionLocal
from app.models.domain import FacultyProfile, Department, User, RoleEnum
import requests

def verify_stage_2():
    db = SessionLocal()
    try:
        print("=" * 65)
        print("STAGE 2 COMPREHENSIVE VERIFICATION AUDIT")
        print("HOD Shift Assignment & Management Capabilities")
        print("=" * 65)

        # 1. Check all 21 HOD accounts & department ownership
        print("\n1. Department HOD Designation & Write Rights:")
        hod_users = db.query(User).filter(User.role == RoleEnum.HOD).all()
        flabs_depts = db.query(Department).filter(Department.institution_id == 2).all()
        flabs_dept_ids = {d.id for d in flabs_depts}
        
        flabs_hods = [u for u in hod_users if u.department_id in flabs_dept_ids]
        print(f"   - Total FLABS HODs verified: {len(flabs_hods)}")
        
        dept_covered = set()
        for u in flabs_hods:
            dept = db.query(Department).filter(Department.id == u.department_id).first()
            fac = db.query(FacultyProfile).filter(FacultyProfile.user_id == u.id).first()
            fac_name = fac.name if fac else u.email
            dept_name = dept.name if dept else "UNKNOWN"
            dept_covered.add(u.department_id)
            print(f"   - Dept [{u.department_id:2d}] {dept_name:<42} : {fac_name} ({u.email})")

        missing_depts = flabs_dept_ids - dept_covered
        print(f"\n   - Departments without HOD: {len(missing_depts)} ({missing_depts})")
        assert len(missing_depts) == 0, f"Error: Departments {missing_depts} have no HOD!"

        # 2. Test Shift Update Mutation (API level & DB level)
        print("\n2. Shift Update Functionality Test:")
        # Pick a faculty from Computer Science
        cs_fac = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == 1).first()
        assert cs_fac is not None, "No Computer Science faculty found!"
        
        original_shift = cs_fac.assigned_shift
        print(f"   - Target Faculty: [{cs_fac.id}] {cs_fac.name} (Current: {original_shift})")

        # Cycle through SHIFT_2, FLEXIBLE, and back to SHIFT_1
        test_cycles = ['SHIFT_2', 'FLEXIBLE', 'SHIFT_1']
        for target_shift in test_cycles:
            cs_fac.assigned_shift = target_shift
            db.commit()
            db.refresh(cs_fac)
            assert cs_fac.assigned_shift == target_shift, f"Failed setting shift to {target_shift}"
            print(f"     -> Successfully updated to: {cs_fac.assigned_shift}")

        # Restore original
        cs_fac.assigned_shift = original_shift
        db.commit()
        db.refresh(cs_fac)
        print(f"   - Restored original shift: {cs_fac.assigned_shift}")

        # 3. Direct API verification against the running backend server
        print("\n3. Backend API Verification (PATCH /api/faculty/{id}/shift):")
        # Login as HOD to get JWT
        cs_hod = db.query(User).filter(User.department_id == 1, User.role == RoleEnum.HOD).first()
        print(f"   - Testing with HOD login: {cs_hod.email}")
        
        login_resp = requests.post(
            "http://127.0.0.1:8000/api/auth/login",
            data={"username": cs_hod.email, "password": "123456"}
        )
        
        print(f"   - HOD Login HTTP Status: {login_resp.status_code}")
        assert login_resp.status_code == 200, f"HOD Login failed: {login_resp.text}"
        
        token = login_resp.json().get("access_token")
        headers = {"Authorization": f"Bearer {token}"}
        
        # Test PATCH shift endpoint passing shift as query parameter
        patch_resp = requests.patch(
            f"http://127.0.0.1:8000/api/faculty/{cs_fac.id}/shift?shift=FLEXIBLE",
            headers=headers
        )
        print(f"   - PATCH /api/faculty/{cs_fac.id}/shift?shift=FLEXIBLE HTTP Status: {patch_resp.status_code}")
        print(f"   - API Response: {patch_resp.json()}")
        assert patch_resp.status_code == 200, f"Shift PATCH failed: {patch_resp.text}"
        assert patch_resp.json().get("assigned_shift") == "FLEXIBLE"
        
        # Restore via API
        restore_resp = requests.patch(
            f"http://127.0.0.1:8000/api/faculty/{cs_fac.id}/shift?shift={original_shift}",
            headers=headers
        )
        print(f"   - Restored via API HTTP Status: {restore_resp.status_code}")
        assert restore_resp.json().get("assigned_shift") == original_shift

        print("\n" + "=" * 65)
        print("STAGE 2 AUDIT CONCLUSION: ALL CHECKS PASSED WITH 0 ERRORS")
        print("=" * 65)

    finally:
        db.close()

if __name__ == '__main__':
    verify_stage_2()
