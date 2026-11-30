"""
Complete End-to-End Orchestrator:
1. Simulates all faculty members submitting subject preferences in Computer Science and Data Science.
2. Simulates HODs of both departments creating allocations for all subjects/sections.
3. Finalizes department workloads to create authoritative WorkloadVersion snapshots.
4. Generates and publishes canonical 12-period timetables for Computer Science and Data Science.
"""

import sys
import os
import json

backend_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_root not in sys.path:
    sys.path.insert(0, backend_root)

from app.database.connection import SessionLocal
from app.models.domain import (
    Department, Programme, AcademicWorkspace, Section, Subject,
    CurriculumOffering, FacultyProfile, User, RoleEnum,
    PreferenceSubmission, PreferenceItem,
    SubjectAllocation, AllocationComponent, AllocationStatusEnum,
    WorkspaceWorkflowStateEnum, WorkloadVersion
)
from app.models.timetable import (
    TimetableConfiguration, TimetablePeriod, TimetableRoom,
    TeachingSession, TimetableRun, TimetableVersion,
    TimetableEntry, TimetableStatusEnum, TimetableVersionStatusEnum
)
from app.services.teaching_session_builder import TeachingSessionBuilder
from app.services.timetable_service import generate_timetable_canonical, publish_timetable_version

def orchestrate_department_flow(dept_id: int):
    db = SessionLocal()
    try:
        dept = db.query(Department).filter(Department.id == dept_id).first()
        print(f"\n{'='*70}\nORCHESTRATING FULL END-TO-END FLOW: {dept.name.upper()} (ID: {dept_id})\n{'='*70}")

        # 1. Faculty Profiles
        faculty_members = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == dept_id).all()
        print(f"1. Total Faculty Members in {dept.name}: {len(faculty_members)}")

        # 2. Target Workspaces: Odd semesters for provided UG programmes only (Prog 1 for CS, Prog 4 for DS)
        target_prog_id = 1 if dept_id == 1 else 4
        workspaces = db.query(AcademicWorkspace).filter(
            AcademicWorkspace.department_id == dept_id,
            AcademicWorkspace.programme_id == target_prog_id,
            AcademicWorkspace.semester_id.in_([1, 3, 5])
        ).all()
        print(f"2. Active Target Workspaces: {len(workspaces)} (Programme ID: {target_prog_id})")

        # Ensure Sections A, B, C exist for each workspace
        for ws in workspaces:
            existing_secs = {s.name: s for s in db.query(Section).filter(Section.workspace_id == ws.id).all()}
            for sec_name in ['A', 'B', 'C']:
                if sec_name not in existing_secs:
                    new_sec = Section(workspace_id=ws.id, name=sec_name, student_strength=50)
                    db.add(new_sec)
                    db.flush()
                    print(f"   Created Section {sec_name} for Workspace {ws.id} (Prog {ws.programme_id}, Sem {ws.semester_id})")
                elif existing_secs[sec_name].student_strength <= 0:
                    existing_secs[sec_name].student_strength = 50

        db.commit()

        # 3. Simulate Faculty Subject Preferences
        print("\n3. Simulating Faculty Subject Preference Submissions...")
        for i, fac in enumerate(faculty_members):
            # Find eligible offerings in this department
            offerings = (
                db.query(CurriculumOffering)
                .join(Subject)
                .filter(
                    CurriculumOffering.programme_id.in_([w.programme_id for w in workspaces]),
                    CurriculumOffering.semester.in_([1, 3, 5])
                )
                .all()
            )
            if not offerings:
                continue

            sub = db.query(PreferenceSubmission).filter(
                PreferenceSubmission.faculty_id == fac.id,
                PreferenceSubmission.workspace_id == (workspaces[0].id if workspaces else None)
            ).first()

            if not sub and workspaces:
                sub = PreferenceSubmission(
                    faculty_id=fac.id,
                    workspace_id=workspaces[0].id,
                    status="SUBMITTED",
                    review_status="APPROVED"
                )
                db.add(sub)
                db.flush()

            # Assign 2 preferred subjects
            preferred_offerings = offerings[(i * 2) % len(offerings) : (i * 2) % len(offerings) + 2]
            if not preferred_offerings:
                preferred_offerings = offerings[:2]

            for rank, off in enumerate(preferred_offerings, 1):
                existing_item = db.query(PreferenceItem).filter(
                    PreferenceItem.submission_id == sub.id,
                    PreferenceItem.subject_id == off.subject_id
                ).first()
                if not existing_item:
                    item = PreferenceItem(
                        submission_id=sub.id,
                        subject_id=off.subject_id,
                        rank=rank,
                        decision="APPROVED"
                    )
                    db.add(item)
            db.commit()

        print(f"   ✓ Preference submissions recorded and approved for {len(faculty_members)} faculty.")

        # 4. Simulate HOD Workload Allocation
        print("\n4. Simulating HOD Workload Allocations for All Subjects & Sections...")
        fac_idx = 0
        for ws in workspaces:
            secs = db.query(Section).filter(Section.workspace_id == ws.id).all()
            offerings = (
                db.query(CurriculumOffering)
                .join(Subject)
                .filter(
                    CurriculumOffering.programme_id == ws.programme_id,
                    CurriculumOffering.semester == ws.semester_id
                )
                .all()
            )

            for sec in secs:
                for off in offerings:
                    alloc = db.query(SubjectAllocation).filter(
                        SubjectAllocation.workspace_id == ws.id,
                        SubjectAllocation.section_id == sec.id,
                        SubjectAllocation.subject_id == off.subject_id
                    ).first()

                    if not alloc:
                        alloc = SubjectAllocation(
                            workspace_id=ws.id,
                            section_id=sec.id,
                            subject_id=off.subject_id,
                            status=AllocationStatusEnum.FINALIZED,
                            source="HOD_ALLOCATION"
                        )
                        db.add(alloc)
                        db.flush()
                    else:
                        alloc.status = AllocationStatusEnum.FINALIZED

                    # Assign faculty component if not exists
                    comp = db.query(AllocationComponent).filter(
                        AllocationComponent.allocation_id == alloc.id
                    ).first()

                    # Check if subject is from a service department (e.g. Tamil, English, French, Hindi, Math)
                    subj = off.subject
                    service_fac = None
                    if subj.course_code.startswith("ULT"): # Tamil (Dept 6)
                        t_facs = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == 6).all()
                        service_fac = t_facs[sec.id % len(t_facs)] if t_facs else None
                    elif subj.course_code.startswith("ULE"): # English (Dept 7)
                        e_facs = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == 7).all()
                        service_fac = e_facs[sec.id % len(e_facs)] if e_facs else None
                    elif subj.course_code.startswith("ULF"): # French (Dept 8)
                        f_facs = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == 8).all()
                        service_fac = f_facs[sec.id % len(f_facs)] if f_facs else None
                    elif subj.course_code.startswith("ULH"): # Hindi (Dept 9)
                        h_facs = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == 9).all()
                        service_fac = h_facs[sec.id % len(h_facs)] if h_facs else None
                    elif subj.course_code.startswith("UMS") or "Mathematics" in (subj.course_name or ""): # Math (Dept 5)
                        math_facs = db.query(FacultyProfile).filter(FacultyProfile.home_department_id == 5).all()
                        service_fac = math_facs[sec.id % len(math_facs)] if math_facs else None

                    if service_fac:
                        assigned_fac = service_fac
                    else:
                        assigned_fac = faculty_members[fac_idx % len(faculty_members)]
                        fac_idx += 1

                    t_hrs = subj.theory_hours or (subj.credits if not subj.practical_hours else 2)
                    p_hrs = subj.practical_hours or 0

                    if not comp:
                        comp = AllocationComponent(
                            allocation_id=alloc.id,
                            faculty_id=assigned_fac.id,
                            role="Incharge-1",
                            theory_hours=t_hrs,
                            practical_hours=p_hrs
                        )
                        db.add(comp)
                    else:
                        comp.faculty_id = assigned_fac.id
                        comp.theory_hours = t_hrs
                        comp.practical_hours = p_hrs
            db.commit()

        print(f"   ✓ Workload allocations completed across all sections and subjects.")

        # 5. Build Teaching Sessions & Finalize Workload
        print("\n5. Building Canonical Teaching Sessions & Finalizing Workload...")
        ts_builder = TeachingSessionBuilder(db)
        for ws in workspaces:
            # Finalize workspace state first
            ws.workflow_state = WorkspaceWorkflowStateEnum.FINALIZED
            db.commit()

            # WorkloadVersion snapshot
            wv = db.query(WorkloadVersion).filter(WorkloadVersion.workspace_id == ws.id).first()
            if not wv:
                wv = WorkloadVersion(
                    workspace_id=ws.id,
                    version_no=1,
                    snapshot_json=json.dumps({"notes": "Automated HOD Finalization Snapshot"}),
                    reason="Automated HOD Finalization"
                )
                db.add(wv)
                db.commit()

            # Build teaching sessions
            ts_builder.build_sessions_for_workspace(ws.id)

            # Ensure TimetableConfiguration exists & is active
            cfg = db.query(TimetableConfiguration).filter(
                TimetableConfiguration.workspace_id == ws.id
            ).first()
            if not cfg:
                cfg = TimetableConfiguration(
                    workspace_id=ws.id,
                    institution_id=2,
                    shift_id=1,
                    academic_year="2026-27",
                    active=True,
                    configuration_version=1
                )
                db.add(cfg)
                db.flush()

            # Ensure 12 periods exist for 12-period extended grid
            periods = db.query(TimetablePeriod).filter(TimetablePeriod.configuration_id == cfg.id).all()
            if not periods or len(periods) < 12:
                # Remove old partial periods
                db.query(TimetablePeriod).filter(TimetablePeriod.configuration_id == cfg.id).delete()
                
                period_definitions = [
                    (1, "08:00:00", "08:45:00", 1),
                    (2, "08:45:00", "09:30:00", 1),
                    (3, "09:30:00", "10:15:00", 1),
                    (4, "10:30:00", "11:15:00", 1),
                    (5, "11:15:00", "12:00:00", 1),
                    (6, "12:00:00", "12:45:00", 1),
                    (7, "12:45:00", "13:30:00", 1),
                    (8, "13:30:00", "14:15:00", 1),
                    (9, "14:30:00", "15:15:00", 1),
                    (10, "15:15:00", "16:00:00", 1),
                    (11, "16:00:00", "16:45:00", 1),
                    (12, "16:45:00", "17:30:00", 1),
                ]
                for p_num, s_time, e_time, sh_id in period_definitions:
                    p_obj = TimetablePeriod(
                        configuration_id=cfg.id,
                        period_number=p_num,
                        shift_id=sh_id,
                        start_time=s_time,
                        end_time=e_time,
                        duration_minutes=45,
                        active=True
                    )
                    db.add(p_obj)
            db.commit()

        print(f"   ✓ Teaching sessions constructed and Workload finalized for {len(workspaces)} workspaces.")

        # 6. Execute Canonical Timetable Generator & Publish
        print("\n6. Executing Canonical KAIROS Timetable Generation & Publishing...")
        for ws in workspaces:
            try:
                res = generate_timetable_canonical(ws.id, db)
                print(f"   ✓ Workspace {ws.id[:18]}... (Prog {ws.programme_id}, Sem {ws.semester_id}): Version #{res['version_id']} generated with {res['scheduled_sessions']} sessions.")
                
                # Publish the version
                publish_timetable_version(res['version_id'], db)
                print(f"     ✓ Timetable Version #{res['version_id']} PUBLISHED successfully!")
            except Exception as e:
                db.rollback()
                print(f"   ⚠️ Generation note for workspace: {e}")

        print(f"\n{'='*70}\n✓ COMPLETED END-TO-END FLOW FOR {dept.name.upper()}!\n{'='*70}\n")

    finally:
        db.close()

if __name__ == '__main__':
    # Run full flow for Data Science (ID 3) first to solve all sections (A, B, C)
    orchestrate_department_flow(3)
    # Then Computer Science (ID 1)
    orchestrate_department_flow(1)
