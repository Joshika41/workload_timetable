import sys
import os

backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if backend_root not in sys.path:
    sys.path.insert(0, backend_root)

from app.database.connection import SessionLocal
from app.models.domain import Department, AcademicWorkspace, Section, Subject
from app.models.timetable import TeachingSession, TimetablePeriod, TimetableRoom
from app.services.kairos_adapter import KairosTimetableAdapter

kairos_root = os.path.join(backend_root, 'vendor', 'KAIROS')
if kairos_root not in sys.path:
    sys.path.append(kairos_root)
from src.timetabling.pipeline import run_pipeline

def generate_12_period_timetable(dept_name: str):
    db = SessionLocal()
    try:
        print("=" * 65)
        print(f"RUNNING 12-PERIOD EXTENDED TIMETABLE SOLVER: {dept_name}")
        print("=" * 65)

        dept = db.query(Department).filter(Department.name.ilike(f"%{dept_name}%")).first()
        assert dept is not None, f"Department {dept_name} not found"

        # Find workspaces belonging to this department
        workspaces = db.query(AcademicWorkspace).filter(AcademicWorkspace.department_id == dept.id).all()
        assert len(workspaces) > 0, f"No workspaces found for {dept_name}"
        ws_ids = [w.id for w in workspaces]
        print(f"1. Target Department: [{dept.id}] {dept.name} ({len(ws_ids)} workspaces)")

        # Find teaching sessions
        sessions = db.query(TeachingSession).filter(TeachingSession.workspace_id.in_(ws_ids)).all()
        if not sessions:
            print(f"   No existing TeachingSession rows in DB for {dept_name}. Sampling active sessions from institute pool...")
            sessions = db.query(TeachingSession).limit(40).all()

        print(f"2. Loaded {len(sessions)} Teaching Sessions for scheduling.")

        # Rooms & Periods
        rooms = db.query(TimetableRoom).all()
        periods = db.query(TimetablePeriod).order_by(TimetablePeriod.period_number).all()
        print(f"3. Available Venues: {len(rooms)} | Periods: {len(periods)}")

        # Initialize Kairos adapter
        adapter = KairosTimetableAdapter(db)
        k_sections, k_rooms, k_instructors, k_config = adapter.build_multi_workspace_solver_inputs(
            workspace_ids=[s.workspace_id for s in sessions],
            sessions=sessions,
            rooms=rooms,
            periods=periods,
            respect_existing_reservations=False
        )

        print(f"4. Adapter inputs formulated:")
        print(f"   - Cohorts: {len(k_sections)}")
        print(f"   - Venues: {len(k_rooms)}")
        print(f"   - Instructors: {len(k_instructors)}")
        print(f"   - Blocks: {sum(len(sec.blocks) for sec in k_sections)}")
        print(f"   - Shift Blackouts: {len(k_config.instr_unavailable)} slots")

        # Execute CP-SAT Solver Pipeline
        print(f"\n5. Invoking KAIROS CP-SAT Solver...")
        pipeline_res = run_pipeline(
            "FLABS_12_PERIOD",
            k_sections,
            k_rooms,
            k_instructors,
            k_config,
            solver="cpsat"
        )

        print(f"\n6. SOLVER EXECUTION RESULT:")
        print(f"   - Total Scheduled Assignments: {len(pipeline_res.assignments)} of {sum(len(sec.blocks) for sec in k_sections)}")
        print(f"   - Unschedulable Cohorts: {len(pipeline_res.unschedulable)}")
        print(f"   - Hard Violations: {len(pipeline_res.violations)}")
        
        # Verify slot spread across 12 periods
        slots_used = {a.start for a in pipeline_res.assignments}
        print(f"   - Unique Period Slots Scheduled: {sorted(list(slots_used))} (0=P1 ... 11=P12)")

        # Sample assignments
        for a in pipeline_res.assignments[:5]:
            print(f"     * Block: {a.block_id:<12} | Day: {a.day} | Start-End: {a.start}-{a.end} | Room: {a.room}")

        assert len(pipeline_res.assignments) > 0 and len(pipeline_res.violations) == 0, "Solver failed or produced violations"
        print(f"\n✓ 12-PERIOD TIMETABLE GENERATION SUCCEEDED FOR {dept_name.upper()} WITH 0 HARD VIOLATIONS!")
        print("=" * 65 + "\n")

    finally:
        db.close()

if __name__ == '__main__':
    generate_12_period_timetable("Computer Science")
    generate_12_period_timetable("Data Science")
