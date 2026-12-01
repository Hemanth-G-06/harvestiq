import React, { useEffect, useState } from 'react';
import {
  Camera,
  Plus,
  QrCode,
  Search,
  Upload,
  CheckCircle2,
  AlertTriangle,
  Edit3,
  History,
  ArrowLeft
} from 'lucide-react';
import { API_BASE, apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import { BatchQRModal, QRScannerModal } from '../components/BatchQRModal';
import type { BatchRecord, UserProfile } from '../lib/types';

export const HarvestVisionPage: React.FC<{
  user: UserProfile;
  initialBatchId?: string | null;
  onSelectBatchId?: (batchId: string | null) => void;
}> = ({ user, initialBatchId, onSelectBatchId }) => {
  const [batches, setBatches] = useState<BatchRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Search & filters
  const [q, setQ] = useState('');
  const [filterVariety, setFilterVariety] = useState('');
  const [filterGrade, setFilterGrade] = useState('');

  // Registration modal / form
  const [showCreate, setShowCreate] = useState(false);
  const [batchName, setBatchName] = useState('');
  const [variety, setVariety] = useState('arka_rakshak');
  const [harvestDate, setHarvestDate] = useState(new Date().toISOString().slice(0, 10));
  const [qtyCrates, setQtyCrates] = useState('4');
  const [initialWeight, setInitialWeight] = useState('100');
  const [location, setLocation] = useState(`${user.village}, ${user.district}`);
  const [ripeness, setRipeness] = useState('turning');
  const [grade, setGrade] = useState('B');
  const [storageType, setStorageType] = useState('ventilated_shed');
  const [notes, setNotes] = useState('');

  // Detail & modals
  const [detail, setDetail] = useState<any>(null);
  const [qrBatch, setQrBatch] = useState<BatchRecord | null>(null);
  const [showScanner, setShowScanner] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [cvResult, setCvResult] = useState<any>(null);
  const [manualGrade, setManualGrade] = useState('B');
  const [manualRipeness, setManualRipeness] = useState('turning');
  const [manualDefect, setManualDefect] = useState('5');
  const [manualNotes, setManualNotes] = useState('');

  // Edit batch state
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState('');
  const [editLocation, setEditLocation] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [editReason, setEditReason] = useState('');

  const loadBatches = async () => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (q.trim()) params.set('q', q.trim());
      if (filterVariety) params.set('variety', filterVariety);
      if (filterGrade) params.set('grade', filterGrade);
      const res = await apiFetch(`/harvest-vision/batches?${params.toString()}`, {}, 'hv_batches');
      setBatches(res.batches || []);
    } catch (e: any) {
      setError(e.message || 'Could not load your crop batches');
    } finally {
      setLoading(false);
    }
  };

  const openBatchDetail = async (batchId: string) => {
    setError('');
    setCvResult(null);
    try {
      const res = await apiFetch(`/harvest-vision/batches/${batchId}`);
      setDetail(res);
      setEditName(res.batch.batch_name);
      setEditLocation(res.batch.location);
      setEditNotes(res.batch.notes || '');
      setManualGrade(res.batch.grade);
      setManualRipeness(res.batch.ripeness_stage);
      setManualDefect(String(res.batch.defect_pct || 0));
      onSelectBatchId?.(batchId);
    } catch (e: any) {
      setError(e.message || 'Could not open this crop batch');
    }
  };

  useEffect(() => {
    loadBatches();
  }, [q, filterVariety, filterGrade]);

  useEffect(() => {
    if (initialBatchId) {
      openBatchDetail(initialBatchId);
    }
  }, [initialBatchId]);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');
    try {
      const res = await apiFetch('/harvest-vision/batches', {
        method: 'POST',
        body: JSON.stringify({
          batch_name: batchName,
          variety,
          harvest_date: harvestDate,
          quantity_crates: parseInt(qtyCrates, 10) || 1,
          initial_weight_kg: parseFloat(initialWeight) || 25,
          location,
          ripeness_stage: ripeness,
          grade,
          storage_type: storageType,
          notes: notes || null
        })
      });
      setShowCreate(false);
      setBatchName('');
      setNotes('');
      setSuccessMsg(`Crop batch ${res.batch.batch_id} added and QR tag is ready!`);
      await loadBatches();
      await openBatchDetail(res.batch.batch_id);
    } catch (e: any) {
      setError(e.message || 'Could not add crop batch. Please check your details.');
    }
  };

  const handlePhotoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !detail) return;
    setUploading(true);
    setError('');
    setCvResult(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await apiFetch(`/harvest-vision/batches/${detail.batch.batch_id}/images`, {
        method: 'POST',
        body: fd
      });
      setCvResult(res.assessment);
      await openBatchDetail(detail.batch.batch_id);
      await loadBatches();
    } catch (err: any) {
      setError(err.message || 'Could not upload photo. Please try again.');
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleManualGrade = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail) return;
    setError('');
    try {
      await apiFetch(`/harvest-vision/batches/${detail.batch.batch_id}/manual-grade`, {
        method: 'POST',
        body: JSON.stringify({
          grade: manualGrade,
          ripeness_stage: manualRipeness,
          defect_pct: parseFloat(manualDefect) || 0,
          notes: manualNotes || 'Manual quality verification'
        })
      });
      setSuccessMsg('Your quality grade was saved.');
      await openBatchDetail(detail.batch.batch_id);
      await loadBatches();
    } catch (err: any) {
      setError(err.message || 'Could not save your quality grade.');
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail) return;
    setError('');
    try {
      await apiFetch(`/harvest-vision/batches/${detail.batch.batch_id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          batch_name: editName,
          location: editLocation,
          notes: editNotes,
          reason: editReason || 'Updated in HarvestVision'
        })
      });
      setEditing(false);
      setEditReason('');
      setSuccessMsg('Crop batch details updated.');
      await openBatchDetail(detail.batch.batch_id);
      await loadBatches();
    } catch (err: any) {
      setError(err.message || 'Failed to update crop batch.');
    }
  };

  const handleScanDetected = async (code: string) => {
    setShowScanner(false);
    setError('');
    try {
      const res = await apiFetch(`/harvest-vision/scan?code=${encodeURIComponent(code)}`);
      setDetail(res);
      onSelectBatchId?.(res.batch.batch_id);
    } catch (err: any) {
      setError(err.message || `Could not find a crop batch for code "${code}".`);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-[#14291D]">HarvestVision — Add Harvest, Check Quality & QR Tags</h2>
          <p className="text-xs text-[#64748B]">
            Keep track of each crop batch, check ripeness and damage from a photo, and print QR tags.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setShowScanner(true)}
            className="px-4 py-2.5 rounded-xl border border-[#E5E7EB] bg-white hover:bg-[#F4F9F5] text-[#14291D] font-semibold text-xs flex items-center gap-1.5 tap-target"
          >
            <Camera className="w-4 h-4 text-[#1B9A46]" /> Scan QR Tag
          </button>
          {user.role !== 'buyer' && (
            <button
              onClick={() => setShowCreate((v) => !v)}
              className="px-4 py-2.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-xs flex items-center gap-1.5 tap-target"
            >
              <Plus className="w-4 h-4" /> Add Crop Batch
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs font-semibold text-red-700">{error}</div>
      )}
      {successMsg && (
        <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#1B9A46]/40 text-xs font-semibold text-[#14291D] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-[#1B9A46]" /> {successMsg}
        </div>
      )}

      {/* Batch Registration Form */}
      {showCreate && (
        <form onSubmit={handleRegister} className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4">
          <h3 className="font-bold text-[#14291D] text-base">Add Your Crop Details</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-sm">
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Batch Name / Plot Name</label>
              <input
                required
                value={batchName}
                onChange={(e) => setBatchName(e.target.value)}
                placeholder="e.g. Plot 1 Morning Harvest"
                className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Crop / Variety</label>
              <select value={variety} onChange={(e) => setVariety(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]">
                <option value="arka_rakshak">Arka Rakshak</option>
                <option value="naati_local">Naati (Local)</option>
                <option value="hybrid_sahoo">Hybrid Sahoo</option>
                <option value="arka_vikas">Arka Vikas</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Picked Date</label>
              <input type="date" required value={harvestDate} onChange={(e) => setHarvestDate(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Farm / Place</label>
              <input required value={location} onChange={(e) => setLocation(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Number of Crates</label>
              <input type="number" min="1" required value={qtyCrates} onChange={(e) => setQtyCrates(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Total Weight (kg)</label>
              <input type="number" step="0.5" min="1" required value={initialWeight} onChange={(e) => setInitialWeight(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Ripeness / Maturity</label>
              <select value={ripeness} onChange={(e) => setRipeness(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]">
                <option value="mature_green">Mature Green (Firm)</option>
                <option value="breaker">Starting to Ripen</option>
                <option value="turning">Half Ripe</option>
                <option value="pink">Mostly Ripe</option>
                <option value="red">Fully Ripe</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Quality Grade (Your Check)</label>
              <select value={grade} onChange={(e) => setGrade(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]">
                <option value="A">Grade A (Best, firm, very few marks)</option>
                <option value="B">Grade B (Good, normal market quality)</option>
                <option value="C">Grade C (Soft / for sauce or quick sale)</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Where Are They Stored?</label>
              <select value={storageType} onChange={(e) => setStorageType(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]">
                <option value="ventilated_shed">Open-Air Shade Shed</option>
                <option value="evaporative_shade">Wet-Cloth Cool Shade</option>
                <option value="tin_roof_shed">Tin-Roof Shed</option>
                <option value="cool_chamber">Zero-Energy Cool Chamber</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-[#14291D]">Extra Notes (Optional)</label>
              <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Any note about field or picking" className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]" />
            </div>
          </div>
          <div className="flex gap-2">
            <button type="submit" className="px-5 py-2.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm tap-target">
              Save Batch & Make QR Tag
            </button>
            <button type="button" onClick={() => setShowCreate(false)} className="px-4 py-2.5 rounded-xl border border-[#E5E7EB] text-sm font-semibold text-[#64748B]">
              Cancel
            </button>
          </div>
        </form>
      )}

      {/* Batch Detail Panel */}
      {detail && (
        <div className="bg-white rounded-2xl border-2 border-[#1B9A46]/40 p-5 shadow-sm space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <button
                onClick={() => {
                  setDetail(null);
                  onSelectBatchId?.(null);
                }}
                className="text-xs font-semibold text-[#64748B] hover:text-[#14291D] flex items-center gap-1 mb-1"
              >
                <ArrowLeft className="w-3.5 h-3.5" /> Back to All Lots
              </button>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-bold px-2.5 py-1 rounded-lg bg-[#F4F9F5] border border-[#E5E7EB] text-[#14291D]">
                  {detail.batch.batch_id}
                </span>
                <SourceBadge source={detail.batch.is_sample ? 'SAMPLE' : detail.batch.grade_source} />
                <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-stone-100 text-[#14291D]">
                  Status: {detail.batch.status}
                </span>
              </div>
              <h3 className="text-xl font-bold text-[#14291D] mt-1">{detail.batch.batch_name}</h3>
              <p className="text-xs text-[#64748B]">
                {detail.batch.variety} · Picked {detail.batch.harvest_date} · {detail.batch.location} ·{' '}
                {detail.batch.remaining_weight_kg} / {detail.batch.initial_weight_kg} kg left ({detail.batch.quantity_crates} crates)
              </p>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => setQrBatch({ ...detail.batch, qr: detail.qr })}
                className="px-3.5 py-2 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] text-[#14291D] font-semibold text-xs flex items-center gap-1.5 tap-target"
              >
                <QrCode className="w-4 h-4 text-[#1B9A46]" /> Print QR Tag
              </button>
              {user.role !== 'buyer' && (
                <button
                  onClick={() => setEditing((v) => !v)}
                  className="px-3.5 py-2 rounded-xl border border-[#E5E7EB] text-[#14291D] font-semibold text-xs flex items-center gap-1.5 tap-target"
                >
                  <Edit3 className="w-4 h-4" /> Edit Lot Details
                </button>
              )}
            </div>
          </div>

          {editing && (
            <form onSubmit={handleSaveEdit} className="p-4 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
              <input value={editName} onChange={(e) => setEditName(e.target.value)} placeholder="Lot name" className="p-2.5 rounded-xl border border-[#E5E7EB] bg-white" />
              <input value={editLocation} onChange={(e) => setEditLocation(e.target.value)} placeholder="Farm / place" className="p-2.5 rounded-xl border border-[#E5E7EB] bg-white" />
              <input value={editReason} onChange={(e) => setEditReason(e.target.value)} placeholder="Why are you changing this?" className="p-2.5 rounded-xl border border-[#E5E7EB] bg-white" />
              <button type="submit" className="px-4 py-2.5 rounded-xl bg-[#1B9A46] text-white font-semibold">
                Save Changes
              </button>
            </form>
          )}

          {/* Photo Upload + Real OpenCV/Pillow HSV Quality Assessment */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="p-4 rounded-2xl border border-[#E5E7EB] bg-[#F4F9F5]/60 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="font-bold text-sm text-[#14291D]">Photo Quality & Ripeness Check</h4>
                <SourceBadge source="ESTIMATE" />
              </div>
              <p className="text-xs text-[#64748B]">
                Upload a clear photo of your produce (max 5 MB). We check color, ripeness stage, and dark spots automatically.
              </p>

              {user.role !== 'buyer' && (
                <label className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-xs cursor-pointer tap-target">
                  <Upload className="w-4 h-4" /> {uploading ? 'Checking photo...' : 'Upload Crop Photo'}
                  <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={handlePhotoUpload} disabled={uploading} />
                </label>
              )}

              {(cvResult || detail.images?.[0]) && (() => {
                const img = cvResult || detail.images[0];
                const dist = img.color_distribution || {};
                return (
                  <div className="p-3.5 rounded-xl bg-white border border-[#E5E7EB] space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[#14291D]">
                        Grade {img.final_grade} · Ripeness: {img.ripeness_stage}
                      </span>
                      <SourceBadge source={img.grade_source} />
                    </div>
                    {img.manual_verification_required && (
                      <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-300 text-amber-900 font-semibold flex items-center gap-1.5">
                        <AlertTriangle className="w-4 h-4 shrink-0" />
                        Photo was not clear enough — please confirm the quality grade on the right.
                      </div>
                    )}
                    <div className="text-[#14291D]">{img.reasoning}</div>
                    <div className="grid grid-cols-3 gap-2 pt-1 text-[11px] text-[#64748B]">
                      <div>Red: <b className="text-[#14291D]">{dist.red ?? 0}%</b></div>
                      <div>Pink: <b className="text-[#14291D]">{dist.pink ?? 0}%</b></div>
                      <div>Turning: <b className="text-[#14291D]">{dist.turning ?? 0}%</b></div>
                      <div>Green: <b className="text-[#14291D]">{dist.mature_green ?? 0}%</b></div>
                      <div>Damaged: <b className="text-red-700">{img.defect_pct}%</b></div>
                      <div>Photo Clarity: <b className="text-[#14291D]">{Math.round((img.confidence || 0) * 100)}%</b></div>
                    </div>
                  </div>
                );
              })()}

              {(detail.images || []).length > 0 && (
                <div className="flex gap-2 overflow-x-auto pt-1">
                  {detail.images.map((im: any) => (
                    <img
                      key={im.image_id}
                      src={`${API_BASE}${im.image_url}`}
                      alt={im.original_filename}
                      className="w-20 h-20 object-cover rounded-xl border border-[#E5E7EB]"
                    />
                  ))}
                </div>
              )}
            </div>

            {/* Manual Grade Override / Verification */}
            <form onSubmit={handleManualGrade} className="p-4 rounded-2xl border border-[#E5E7EB] bg-white space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="font-bold text-sm text-[#14291D]">Set Quality Grade Yourself</h4>
                <SourceBadge source="MANUAL" />
              </div>
              <p className="text-xs text-[#64748B]">
                Current Lot Grade: <b>Grade {detail.batch.grade}</b> ({detail.batch.grade_source}) · Damaged %: <b>{detail.batch.defect_pct}%</b>
              </p>
              <div className="grid grid-cols-3 gap-2 text-xs">
                <div>
                  <label className="font-semibold text-[#14291D]">Quality Grade</label>
                  <select value={manualGrade} onChange={(e) => setManualGrade(e.target.value)} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]">
                    <option value="A">Grade A</option>
                    <option value="B">Grade B</option>
                    <option value="C">Grade C</option>
                  </select>
                </div>
                <div>
                  <label className="font-semibold text-[#14291D]">Ripeness / Maturity</label>
                  <select value={manualRipeness} onChange={(e) => setManualRipeness(e.target.value)} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]">
                    <option value="mature_green">Mature Green (Firm)</option>
                    <option value="breaker">Starting to Ripen</option>
                    <option value="turning">Half Ripe</option>
                    <option value="pink">Mostly Ripe</option>
                    <option value="red">Fully Ripe</option>
                  </select>
                </div>
                <div>
                  <label className="font-semibold text-[#14291D]">Damaged %</label>
                  <input type="number" step="0.5" min="0" max="100" value={manualDefect} onChange={(e) => setManualDefect(e.target.value)} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
                </div>
              </div>
              <input
                value={manualNotes}
                onChange={(e) => setManualNotes(e.target.value)}
                placeholder="Note about quality (optional)"
                className="w-full p-2.5 rounded-xl border border-[#E5E7EB] text-xs"
              />
              {user.role !== 'buyer' && (
                <button type="submit" className="w-full py-2.5 rounded-xl bg-[#14291D] hover:bg-black text-white font-semibold text-xs tap-target">
                  Save Quality Grade
                </button>
              )}
            </form>
          </div>

          {/* Edit History & Inventory History */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div className="p-4 rounded-xl border border-[#E5E7EB] space-y-2">
              <div className="font-bold text-[#14291D] flex items-center gap-1.5">
                <History className="w-4 h-4 text-[#1B9A46]" /> Past Changes ({(detail.edit_history || []).length})
              </div>
              {(detail.edit_history || []).length === 0 ? (
                <div className="text-[#64748B]">No changes made yet.</div>
              ) : (
                detail.edit_history.map((h: any) => (
                  <div key={h.id} className="p-2 rounded-lg bg-[#F4F9F5] border border-[#E5E7EB]">
                    <div className="font-semibold text-[#14291D]">{h.reason}</div>
                    <div className="text-[#64748B]">{new Date(h.edited_at).toLocaleString()}</div>
                  </div>
                ))
              )}
            </div>
            <div className="p-4 rounded-xl border border-[#E5E7EB] space-y-2">
              <div className="font-bold text-[#14291D]">Weight & Sales Log ({(detail.inventory_history || []).length})</div>
              {(detail.inventory_history || []).map((ih: any) => (
                <div key={ih.history_id} className="p-2 rounded-lg bg-stone-50 border border-[#E5E7EB] flex justify-between gap-2">
                  <div>
                    <div className="font-semibold text-[#14291D]">{ih.event_type.toUpperCase()}</div>
                    <div className="text-[#64748B]">{ih.notes}</div>
                  </div>
                  <div className="text-right font-mono font-bold text-[#14291D]">
                    {ih.delta_kg >= 0 ? `+${ih.delta_kg}` : ih.delta_kg} kg
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Search & Filters */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-4 shadow-sm flex flex-wrap gap-3 items-center">
        <div className="flex-1 min-w-[200px] flex items-center gap-2 border border-[#E5E7EB] rounded-xl px-3 py-2">
          <Search className="w-4 h-4 text-[#64748B]" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by batch ID, name, variety, or place..."
            className="flex-1 text-sm focus:outline-none"
          />
        </div>
        <select value={filterVariety} onChange={(e) => setFilterVariety(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB] text-xs font-semibold">
          <option value="">All Varieties</option>
          <option value="arka_rakshak">Arka Rakshak</option>
          <option value="naati_local">Naati Local</option>
          <option value="hybrid_sahoo">Hybrid Sahoo</option>
          <option value="arka_vikas">Arka Vikas</option>
        </select>
        <select value={filterGrade} onChange={(e) => setFilterGrade(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB] text-xs font-semibold">
          <option value="">All Quality Grades</option>
          <option value="A">Grade A</option>
          <option value="B">Grade B</option>
          <option value="C">Grade C</option>
        </select>
      </div>

      {/* Batch List */}
      {loading && batches.length === 0 ? (
        <div className="p-8 text-center text-sm text-[#64748B]">Loading your crop batches...</div>
      ) : batches.length === 0 ? (
        <div className="bg-white rounded-2xl border border-dashed border-[#E5E7EB] p-10 text-center space-y-2">
          <p className="font-semibold text-[#14291D]">No crop batches found yet.</p>
          <p className="text-xs text-[#64748B]">Tap "Add Crop Batch" above to add your first harvest.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {batches.map((b) => (
            <div key={b.batch_id} className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm flex flex-col justify-between gap-3">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-[#1B9A46]">{b.batch_id}</span>
                  <div className="flex gap-1.5">
                    {b.is_sample && <SourceBadge source="SAMPLE" />}
                    <SourceBadge source={b.grade_source} />
                  </div>
                </div>
                <h3 className="font-bold text-base text-[#14291D]">{b.batch_name}</h3>
                <div className="text-xs text-[#64748B]">
                  {b.variety} · {b.ripeness_stage} · Grade <b>{b.grade}</b> · {b.location}
                </div>
                <div className="grid grid-cols-3 gap-2 pt-2 text-xs">
                  <div className="p-2 rounded-xl bg-[#F4F9F5]">
                    <div className="text-[#64748B]">Left to Sell</div>
                    <div className="font-bold text-[#14291D]">{b.remaining_weight_kg} kg</div>
                  </div>
                  <div className="p-2 rounded-xl bg-[#F4F9F5]">
                    <div className="text-[#64748B]">Sold</div>
                    <div className="font-bold text-[#1B9A46]">{b.sold_weight_kg} kg</div>
                  </div>
                  <div className="p-2 rounded-xl bg-[#F4F9F5]">
                    <div className="text-[#64748B]">Picked On</div>
                    <div className="font-bold text-[#14291D]">{b.harvest_date}</div>
                  </div>
                </div>
              </div>

              <div className="flex gap-2 pt-2 border-t border-[#E5E7EB]">
                <button
                  onClick={() => openBatchDetail(b.batch_id)}
                  className="flex-1 py-2.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-xs tap-target"
                >
                  View Quality & Details
                </button>
                <button
                  onClick={() => setQrBatch(b)}
                  className="px-3.5 py-2.5 rounded-xl border border-[#E5E7EB] hover:bg-[#F4F9F5] text-[#14291D] font-semibold text-xs flex items-center gap-1 tap-target"
                >
                  <QrCode className="w-4 h-4 text-[#1B9A46]" /> QR
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {qrBatch && <BatchQRModal batch={qrBatch} onClose={() => setQrBatch(null)} />}
      {showScanner && <QRScannerModal onDetected={handleScanDetected} onClose={() => setShowScanner(false)} />}
    </div>
  );
};
