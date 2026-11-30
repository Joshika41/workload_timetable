import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database.connection import SessionLocal
from app.models.domain import (
    User, FacultyProfile, Department, Programme, CurriculumOffering,
    Subject, Section, SubjectAllocation, AllocationComponent,
    AcademicWorkspace, PreferenceSubmission, PreferenceItem,
    AllocationStatusEnum
)

def simulate_flow():
    db = SessionLocal()
    try:
        print("=" * 65)
        print("END-TO-END WORKLOAD ALLOCATION & PREFERENCE SIMULATION")
        print("=" * 65)

        # 1. Faculty Preference Submission Test (CS Faculty: Dr. A. Mary Dayana)
        cs_dept = db.query(Department).filter(Department.name == 'Computer Science').first()
        cs_fac = db.query(FacultyProfile).filter(FacultyProfile.name.ilike('%Dayana%')).first()
        assert cs_fac is not None, "CS Faculty not found"
        print(f"\n1. Faculty: {cs_fac.name} (ERP: {cs_fac.erp_id}, Dept: {cs_dept.name})")

        # Pick a CS course (UCS24101J or similar)
        offering = db.query(CurriculumOffering).join(Subject).filter(
            CurriculumOffering.programme_id == 1,
            CurriculumOffering.semester == 1
        ).first()
        assert offering is not None, "Offering not found"
        subj = offering.subject
        print(f"   Selected Course for Preference: [{subj.course_code}] {subj.course_name} ({subj.credits} credits)")

        # Create/Get workspace for CS Sem 1
        from app.routers.preferences import _get_or_create_workspace
        ws = _get_or_create_workspace(db, cs_dept.id, 1, 1)
        print(f"   Workspace ID: {ws.id}")

        # Record Faculty Preference Submission
        subm = db.query(PreferenceSubmission).filter(
            PreferenceSubmission.workspace_id == ws.id,
            PreferenceSubmission.faculty_id == cs_fac.id
        ).first()
        if not subm:
            subm = PreferenceSubmission(
                workspace_id=ws.id,
                faculty_id=cs_fac.id,
                status="SUBMITTED"
            )
            db.add(subm)
            db.commit()
            db.refresh(subm)
        else:
            subm.status = "SUBMITTED"
            db.commit()

        # Add item
        item = db.query(PreferenceItem).filter(
            PreferenceItem.submission_id == subm.id,
            PreferenceItem.subject_id == subj.id
        ).first()
        if not item:
            item = PreferenceItem(
                submission_id=subm.id,
                subject_id=subj.id,
                rank=1,
                decision="APPROVED"
            )
            db.add(item)
            db.commit()
        else:
            item.decision = "APPROVED"
            db.commit()
        print(f"   ✓ Preference Submitted & Approved: Rank 1 - {subj.course_name}")

        # 2. HOD Workload Allocation Simulation
        cs_hod = db.query(User).filter(User.department_id == cs_dept.id, User.email.ilike('%angeliny%')).first()
        print(f"\n2. HOD Allocating Workload: {cs_hod.email} for Section A")

        sec = db.query(Section).filter(Section.workspace_id == ws.id, Section.name == 'A').first()
        if not sec:
            sec = Section(workspace_id=ws.id, name='A', capacity=60)
            db.add(sec)
            db.commit()
            db.refresh(sec)

        # Allocate subject to Section A
        alloc = db.query(SubjectAllocation).filter(
            SubjectAllocation.workspace_id == ws.id,
            SubjectAllocation.section_id == sec.id,
            SubjectAllocation.subject_id == subj.id
        ).first()
        if not alloc:
            alloc = SubjectAllocation(
                workspace_id=ws.id,
                section_id=sec.id,
                subject_id=subj.id,
                status=AllocationStatusEnum.ALLOCATED,
                source="PREFERRED"
            )
            db.add(alloc)
            db.commit()
            db.refresh(alloc)

        # Assign Faculty as Incharge-1
        comp = db.query(AllocationComponent).filter(
            AllocationComponent.allocation_id == alloc.id,
            AllocationComponent.faculty_id == cs_fac.id
        ).first()
        if not comp:
            comp = AllocationComponent(
                allocation_id=alloc.id,
                faculty_id=cs_fac.id,
                role="Incharge-1",
                theory_hours=subj.theory_hours or 3,
                practical_hours=subj.practical_hours or 0
            )
            db.add(comp)
            db.commit()
            db.refresh(comp)

        total_hrs = (comp.theory_hours or 0) + (comp.practical_hours or 0)
        print(f"   ✓ Allocation Successfully Saved: Section {sec.name} | Role: {comp.role} | Hours: {total_hrs}h (T:{comp.theory_hours}, P:{comp.practical_hours})")
        print("\nSIMULATION COMPLETE: End-to-end Workload Allocation verified.")
        print("=" * 65)

    finally:
        db.close()

if __name__ == '__main__':
    simulate_flow()
