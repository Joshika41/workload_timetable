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

        # 2. Workspaces for this department (ODD semester focus: 1, 3, 5)
        workspaces = db.query(AcademicWorkspace).filter(
            AcademicWorkspace.department_id == dept_id,
            AcademicWorkspace.semester_id.in_([1, 3, 5])
        ).all()
        print(f"2. Active Odd Workspaces: {len(workspaces)}")

        # Ensure Sections exist for each workspace
        for ws in workspaces:
            secs = db.query(Section).filter(Section.workspace_id == ws.id).all()
            if not secs:
                new_sec = Section(workspace_id=ws.id, name="A", student_strength=50)
                db.add(new_sec)
                db.flush()
                print(f"   Created Section A for Workspace {ws.id} (Prog {ws.programme_id}, Sem {ws.semester_id})")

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

                    assigned_fac = faculty_members[fac_idx % len(faculty_members)]
                    fac_idx += 1

                    subj = off.subject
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

            # Ensure 6 or 12 periods exist for this configuration
            periods = db.query(TimetablePeriod).filter(TimetablePeriod.configuration_id == cfg.id).all()
            if not periods or len(periods) < 6:
                for p_num in range(1, 13):
                    p_obj = TimetablePeriod(
                        configuration_id=cfg.id,
                        period_number=p_num,
                        day_index=0,
                        start_time="08:00:00",
                        end_time="17:00:00",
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
                print(f"   ⚠️ Generation note for workspace {ws.id[:18]}...: {e}")

        print(f"\n{'='*70}\n✓ COMPLETED END-TO-END FLOW FOR {dept.name.upper()}!\n{'='*70}\n")

    finally:
        db.close()

if __name__ == '__main__':
    # 1. Computer Science (ID 1)
    orchestrate_department_flow(1)
    # 2. Data Science (ID 3)
    orchestrate_department_flow(3)
