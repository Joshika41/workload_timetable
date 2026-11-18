import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useAuth } from '@/lib/auth';
import { preferencesApi, allocationApi, academicApi } from '@/api/index';
import { apiClient } from '@/api/client';
import { toast } from 'sonner';

interface PreferenceItem {
  id: number;
  subject_id: number;
  subject_name: string;
  subject_code: string;
  class_type: string;
  course_type: string;
  semester: number;
  theory_hours: number;
  practical_hours: number;
  decision: string;
  sections: string[];
}

interface FacultyInfo {
  id: number;
  name: string;
  erp_id: string;
  designation: string;
}

interface AllocationRow {
  preference_item_id: number;
  subject_id: number;
  subject_name: string;
  subject_code: string;
  course_type: string;
  class_type: string;
  semester: number;
  preference_status: string;
  is_allocated: boolean;
  section: string;
  valid_sections: string[];
  role: string;
  theory_hours: number;
  lab_hours: number;
  total_hours: number;
  max_theory_hours: number;
  max_lab_hours: number;
}

export default function FacultyDetailModal({ 
  facultyId, 
  onClose,
  onAllocationSaved
}: { 
  facultyId: number; 
  onClose: () => void;
  onAllocationSaved?: () => void;
}) {
  const { session } = useAuth();
  const [faculty, setFaculty] = useState<FacultyInfo | null>(null);
  const [preferences, setPreferences] = useState<PreferenceItem[]>([]);
  const [allocations, setAllocations] = useState<AllocationRow[]>([]);
  const [sections, setSections] = useState<{ id: number; name: string }[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [hourCap, setHourCap] = useState(16);
  const [totalAllocated, setTotalAllocated] = useState(0);

  useEffect(() => {
    if (!facultyId) return;
    loadData();
  }, [facultyId]);

  const loadData = async () => {
    setIsLoading(true);
    try {
      // Load faculty info
      const facResp = await apiClient.get(`/faculty/detail/${facultyId}`, {
        params: { semester_type: session?.context?.semesterType }
      });
      setFaculty(facResp.data.faculty);
      setPreferences(facResp.data.preferences);
      setHourCap(facResp.data.hour_cap || 16);
      
      // Initialize allocations from preferences
      const initAlloc: AllocationRow[] = (facResp.data.preferences as PreferenceItem[]).map((p: PreferenceItem) => ({
        preference_item_id: p.id,
        subject_id: p.subject_id,
        subject_name: p.subject_name,
        subject_code: p.subject_code,
        course_type: p.course_type || 'CORE',
        class_type: p.class_type,
        semester: p.semester,
        preference_status: p.decision === 'APPROVED' ? 'APPROVED' : p.decision === 'DENIED' ? 'REJECTED' : 'PENDING',
        is_allocated: false,
        section: '',
        valid_sections: p.sections || [],
        role: 'Incharge-1',
        theory_hours: 0,
        lab_hours: 0,
        total_hours: 0,
        max_theory_hours: p.theory_hours || 0,
        max_lab_hours: p.practical_hours || 0,
      }));
      
      // Merge with existing allocations if available
      if (facResp.data.allocations) {
        for (const existingAlloc of facResp.data.allocations) {
          const idx = initAlloc.findIndex(
            a => a.subject_id === existingAlloc.subject_id && (!a.is_allocated || a.section === existingAlloc.section)
          );
          if (idx >= 0 && !initAlloc[idx].is_allocated) {
            initAlloc[idx] = { 
              ...initAlloc[idx], 
              ...existingAlloc, 
              is_allocated: existingAlloc.approval === 'APPROVED'
            };
          } else {
            // Include allocated subjects or parallel sections even if not in initial unallocated list
            initAlloc.push({
              preference_item_id: 0,
              subject_id: existingAlloc.subject_id,
              subject_name: existingAlloc.subject_name || `Subject #${existingAlloc.subject_id}`,
              subject_code: existingAlloc.subject_code || '',
              course_type: existingAlloc.course_type || 'CORE',
              class_type: existingAlloc.class_type || '',
              semester: existingAlloc.semester || 1,
              preference_status: 'APPROVED',
              is_allocated: true,
              section: existingAlloc.section || 'A',
              valid_sections: [existingAlloc.section || 'A', 'B'],
              role: existingAlloc.role || 'Incharge-1',
              theory_hours: existingAlloc.theory_hours || 0,
              lab_hours: existingAlloc.lab_hours || 0,
              total_hours: existingAlloc.total_hours || (existingAlloc.theory_hours + existingAlloc.lab_hours),
              max_theory_hours: existingAlloc.max_theory_hours || existingAlloc.theory_hours || 0,
              max_lab_hours: existingAlloc.max_lab_hours || existingAlloc.lab_hours || 0,
            });
          }
        }
      }
      
      setAllocations(initAlloc);
      calcTotal(initAlloc);
      
    } catch {
      toast.error('Failed to load faculty details.');
    } finally {
      setIsLoading(false);
    }
  };

  const [capExceededModal, setCapExceededModal] = useState<{
    isOpen: boolean;
    allocated: number;
    cap: number;
    excess: number;
  }>({ isOpen: false, allocated: 0, cap: 0, excess: 0 });

  const calcTotal = (allocs: AllocationRow[]) => {
    const total = allocs.filter(a => a.is_allocated).reduce((sum, a) => sum + a.total_hours, 0);
    setTotalAllocated(total);
  };

  const updateAllocation = (idx: number, field: keyof AllocationRow, value: string | number | boolean) => {
    setAllocations(prev => {
      const updated = [...prev];
      const row = { ...updated[idx] } as AllocationRow;
      if (field === 'is_allocated' && value === true && !row.section && row.valid_sections.length > 0) {
        row.section = row.valid_sections[0];
      }
      
      if (field === 'theory_hours' || field === 'lab_hours') {
        (row as any)[field] = Number(value);
        row.total_hours = (field === 'theory_hours' ? Number(value) : row.theory_hours) + 
                          (field === 'lab_hours' ? Number(value) : row.lab_hours);
      } else {
        (row as any)[field] = value;
      }
      updated[idx] = row;
      calcTotal(updated);

      // Check if newly chosen hours immediately exceed cap
      const projectedTotal = updated.filter(a => a.is_allocated).reduce((sum, a) => sum + a.total_hours, 0);
      if (projectedTotal > hourCap) {
        setCapExceededModal({
          isOpen: true,
          allocated: projectedTotal,
          cap: hourCap,
          excess: projectedTotal - hourCap,
        });
      }

      return updated;
    });
  };

  const saveAllocations = async () => {
    const approved = allocations.filter(a => a.is_allocated);
    const newTotal = approved.reduce((s, a) => s + a.total_hours, 0);
    if (newTotal > hourCap) {
      setCapExceededModal({
        isOpen: true,
        allocated: newTotal,
        cap: hourCap,
        excess: newTotal - hourCap,
      });
      toast.error(`Hour cap exceeded! Cannot allocate ${newTotal} hrs (Cap: ${hourCap} hrs).`);
      return;
    }
    try {
      await apiClient.post(`/faculty/${facultyId}/allocations`, {
        allocations: allocations.map(a => ({
          subject_id: a.subject_id,
          approval: a.is_allocated ? "APPROVED" : "PENDING",
          section: a.section,
          role: a.role,
          theory_hours: a.theory_hours,
          lab_hours: a.lab_hours,
        })),
      });
      toast.success('Allocations saved successfully.');
      await loadData();
      onAllocationSaved?.();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to save allocations.');
    }
  };

  if (isLoading) {
    return (
      <div className="animate-fade-in" style={{ padding: '24px' }}>
        <div className="skeleton" style={{ height: 48, marginBottom: 16 }} />
        <div className="skeleton" style={{ height: 300 }} />
      </div>
    );
  }

  if (!faculty) {
    return (
      <div className="empty-state card card-body">
        <div className="empty-state-icon">⚠️</div>
        <h3 className="empty-state-title">Faculty Not Found</h3>
      </div>
    );
  }

  const remaining = hourCap - totalAllocated;

  return (
    <div style={{
      position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
      background: 'rgba(0,0,0,0.5)', backdropFilter: 'blur(4px)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      zIndex: 1000, padding: '24px'
    }}>
      <div className="animate-slide-up" style={{
        background: '#F8FAFC', borderRadius: '16px', width: '100%', maxWidth: '1100px',
        maxHeight: '90vh', overflowY: 'auto', padding: '24px', position: 'relative',
        boxShadow: '0 25px 50px -12px rgba(0,0,0,0.25)'
      }}>
        {/* Close Button */}
        <button onClick={onClose} style={{
          position: 'absolute', top: '24px', right: '24px',
          background: 'white', border: '1px solid #E2E8F0', borderRadius: '50%',
          width: '36px', height: '36px', display: 'flex', alignItems: 'center', justifyContent: 'center',
          cursor: 'pointer', fontSize: '16px', color: '#64748B', zIndex: 10
        }}>
          ✕
        </button>

      {/* Faculty Info Header */}
      <div className="card" style={{ padding: '24px', marginBottom: '24px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '16px' }}>
          <div>
            <h2 style={{ fontSize: '22px', fontWeight: 800, color: '#0F172A', marginBottom: '4px' }}>{faculty.name}</h2>
            <p style={{ fontSize: '13px', color: '#64748B' }}>{faculty.designation} · Employee ID: {faculty.erp_id}</p>
          </div>
          <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
            <div style={{ textAlign: 'center', padding: '12px 20px', borderRadius: '12px', background: remaining >= 0 ? '#F0FDF4' : '#FEF2F2', border: `1px solid ${remaining >= 0 ? '#BBF7D0' : '#FECACA'}` }}>
              <div style={{ fontSize: '24px', fontWeight: 800, color: remaining >= 0 ? '#16A34A' : '#DC2626' }}>
                {totalAllocated} / {hourCap}
              </div>
              <div style={{ fontSize: '10px', fontWeight: 700, color: '#64748B', textTransform: 'uppercase' }}>
                {remaining >= 0 ? `${remaining} hours remaining` : `Exceeds by ${-remaining} hours`}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Allocation Table */}
      <div className="card" style={{ overflow: 'auto' }}>
        <div style={{ padding: '20px 20px 12px' }}>
          <h3 style={{ fontSize: '16px', fontWeight: 700, color: '#0F172A', marginBottom: '4px' }}>Subject Allocations</h3>
          <p style={{ fontSize: '12px', color: '#64748B' }}>Allocate section, role, and hours to the faculty.</p>
        </div>
        
        {allocations.length === 0 ? (
          <div className="empty-state" style={{ padding: '40px' }}>
            <div className="empty-state-icon">📋</div>
            <h3 className="empty-state-title">No Subjects Available</h3>
            <p className="empty-state-desc">This faculty has no subjects available for allocation.</p>
          </div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
            <thead>
              <tr style={{ background: '#F8FAFC', borderBottom: '2px solid #E2E8F0' }}>
                <th style={thStyle}>Subject</th>
                <th style={thStyle}>Semester</th>
                <th style={thStyle}>Course Type</th>
                <th style={thStyle}>Class Type</th>
                <th style={thStyle}>Pref Status</th>
                <th style={thStyle}>Allocate</th>
                <th style={thStyle}>Section</th>
                <th style={thStyle}>Role</th>
                <th style={thStyle}>Theory Hrs</th>
                <th style={thStyle}>Lab Hrs</th>
                <th style={thStyle}>Total</th>
              </tr>
            </thead>
            <tbody>
              {allocations.map((a, idx) => (
                <tr key={a.subject_id} style={{ borderBottom: '1px solid #F1F5F9', background: a.is_allocated ? '#F0FDF4' : 'white' }}>
                  <td style={{ ...tdStyle, fontWeight: 700, color: '#0F172A', maxWidth: '200px' }}>
                    {a.subject_name}
                    <div style={{ fontSize: '11px', fontFamily: 'monospace', color: '#64748B', marginTop: '2px', fontWeight: 400 }}>{a.subject_code} · Reqd: {a.max_theory_hours}T + {a.max_lab_hours}L</div>
                  </td>
                  <td style={tdStyle}>{a.semester}</td>
                  <td style={tdStyle}>
                    <span style={{ 
                      padding: '3px 8px', borderRadius: '4px', fontSize: '11px', fontWeight: 700,
                      background: a.course_type.toUpperCase().includes('CORE') ? '#FEF3C7' : a.course_type.toUpperCase().includes('ELECTIVE') ? '#DBEAFE' : '#F0FDF4',
                      color: a.course_type.toUpperCase().includes('CORE') ? '#92400E' : a.course_type.toUpperCase().includes('ELECTIVE') ? '#1E40AF' : '#166534'
                    }}>
                      {a.course_type}
                    </span>
                  </td>
                  <td style={tdStyle}>
                    <span style={{ padding: '3px 8px', borderRadius: '4px', background: '#EFF6FF', color: '#1D4ED8', fontSize: '11px', fontWeight: 700 }}>
                      {a.class_type}
                    </span>
                  </td>
                  <td style={tdStyle}>
                    <span style={{ 
                      padding: '3px 8px', borderRadius: '4px', fontSize: '11px', fontWeight: 700,
                      background: a.preference_status === 'APPROVED' ? '#DCFCE7' : a.preference_status === 'REJECTED' ? '#FEE2E2' : '#F1F5F9',
                      color: a.preference_status === 'APPROVED' ? '#166534' : a.preference_status === 'REJECTED' ? '#991B1B' : '#475569'
                    }}>
                      {a.preference_status}
                    </span>
                  </td>
                  <td style={tdStyle}>
                    <input type="checkbox" checked={a.is_allocated} onChange={e => updateAllocation(idx, 'is_allocated', e.target.checked)} style={{ cursor: 'pointer', width: '16px', height: '16px' }} />
                  </td>
                  <td style={tdStyle}>
                    <select value={a.section} onChange={e => updateAllocation(idx, 'section', e.target.value)} style={selectStyle} disabled={!a.is_allocated}>
                      {a.valid_sections.length === 0 ? (
                        <option value="">No section data</option>
                      ) : (
                        <>
                          <option value="">—</option>
                          {a.valid_sections.map(sec => (
                            <option key={sec} value={sec}>{sec}</option>
                          ))}
                        </>
                      )}
                    </select>
                  </td>
                  <td style={tdStyle}>
                    <select value={a.role} onChange={e => updateAllocation(idx, 'role', e.target.value)} style={selectStyle} disabled={!a.is_allocated}>
                      <option value="Incharge-1">Incharge-1</option>
                      <option value="Incharge-2">Incharge-2</option>
                    </select>
                  </td>
                  <td style={tdStyle}>
                    <select value={a.theory_hours} onChange={e => updateAllocation(idx, 'theory_hours', e.target.value)} style={selectStyle} disabled={!a.is_allocated}>
                      {[0,1,2,3,4,5,6,7,8,9,10].map(n => <option key={n} value={n}>{n}</option>)}
                    </select>
                  </td>
                  <td style={tdStyle}>
                    <select value={a.lab_hours} onChange={e => updateAllocation(idx, 'lab_hours', e.target.value)} style={{...selectStyle, opacity: a.max_lab_hours === 0 ? 0.5 : 1}} disabled={!a.is_allocated || a.max_lab_hours === 0}>
                      {a.max_lab_hours === 0 ? <option value={0}>0</option> : [0,1,2,3,4,5,6,7,8,9,10].map(n => <option key={n} value={n}>{n}</option>)}
                    </select>
                  </td>
                  <td style={{ ...tdStyle, fontWeight: 800, color: '#0F172A' }}>
                    {a.total_hours}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Actions */}
      <div style={{ display: 'flex', gap: '12px', marginTop: '24px', justifyContent: 'flex-end', alignItems: 'center' }}>
        {totalAllocated > hourCap && (
          <span style={{ fontSize: '13px', fontWeight: 700, color: '#DC2626' }}>
            ⚠️ Total hours exceed cap by {totalAllocated - hourCap}h. Saving is blocked.
          </span>
        )}
        <button 
          onClick={saveAllocations}
          disabled={totalAllocated > hourCap}
          style={{
            padding: '12px 32px', borderRadius: '10px', border: 'none',
            background: totalAllocated > hourCap ? '#94A3B8' : '#002147',
            color: 'white', fontWeight: 700, fontSize: '14px',
            cursor: totalAllocated > hourCap ? 'not-allowed' : 'pointer',
            transition: 'all 0.15s'
          }}>
          💾 Save Allocations
        </button>
      </div>
      </div>

      {/* HOUR CAP EXCEEDED ALERT MODAL POPUP */}
      {capExceededModal.isOpen && (
        <div style={{
          position: 'fixed', inset: 0, background: 'rgba(0,15,35,0.7)', backdropFilter: 'blur(5px)',
          display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 2000, padding: '20px'
        }}>
          <div className="card animate-scale-up" style={{
            width: '100%', maxWidth: '440px', background: 'white', borderRadius: '16px',
            boxShadow: '0 25px 50px -12px rgba(220,38,38,0.3)', border: '2px solid #FCA5A5', padding: '24px', textAlign: 'center'
          }}>
            <div style={{ fontSize: '48px', marginBottom: '12px' }}>🚨</div>
            <h3 style={{ fontSize: '18px', fontWeight: 800, color: '#991B1B', margin: '0 0 8px 0' }}>
              Hour Cap Exceeded!
            </h3>
            <p style={{ fontSize: '13.5px', color: '#475569', lineHeight: 1.5, margin: '0 0 16px 0' }}>
              Cannot allocate successfully. The assigned teaching hours for <strong>{faculty.name}</strong> total 
              <strong style={{ color: '#DC2626' }}> {capExceededModal.allocated} hours</strong>, which exceeds the mandatory designation cap of <strong>{capExceededModal.cap} hours</strong> by <strong>{capExceededModal.excess} hours</strong>.
            </p>
            <div style={{
              background: '#FEF2F2', border: '1px solid #FECACA', borderRadius: '10px',
              padding: '12px 16px', marginBottom: '20px', fontSize: '12px', color: '#B91C1C', textAlign: 'left'
            }}>
              💡 <strong>System Rule:</strong> Only full utilization up to the cap (or lesser hours) is supported. Please reduce theory or practical hours for one of the subjects to proceed.
            </div>
            <button
              onClick={() => setCapExceededModal({ isOpen: false, allocated: 0, cap: 0, excess: 0 })}
              style={{
                width: '100%', padding: '12px', background: '#DC2626', color: 'white',
                border: 'none', borderRadius: '10px', fontWeight: 800, fontSize: '14px', cursor: 'pointer'
              }}
            >
              Acknowledge & Adjust Hours
            </button>
          </div>
        </div>
      )}

    </div>
  );
}

const thStyle: React.CSSProperties = {
  padding: '10px 12px', textAlign: 'left', fontSize: '10px', fontWeight: 700,
  color: '#94A3B8', textTransform: 'uppercase', letterSpacing: '0.06em', whiteSpace: 'nowrap',
};

const tdStyle: React.CSSProperties = {
  padding: '12px', color: '#475569', fontSize: '13px',
};

const selectStyle: React.CSSProperties = {
  padding: '6px 8px', borderRadius: '6px', border: '1px solid #E2E8F0',
  fontSize: '12px', fontWeight: 600, background: 'white', cursor: 'pointer', minWidth: '70px',
};
