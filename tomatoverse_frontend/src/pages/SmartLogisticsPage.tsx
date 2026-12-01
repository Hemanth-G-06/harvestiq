import React, { useEffect, useRef, useState } from 'react';
import {
  Truck,
  Users,
  Download,
  Search,
  CheckCircle2,
  ArrowRight,
  IndianRupee,
  Info,
  MapPin,
  Clock,
  Phone,
  ChevronDown,
  ChevronUp,
  AlertCircle,
  Package
} from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import type { BatchRecord, UserProfile } from '../lib/types';

const STATUS_STEPS = ['Requested', 'Confirmed', 'In Transit', 'Delivered'] as const;

const NEXT_STATUS: Record<string, string | null> = {
  Requested: 'Confirmed',
  Confirmed: 'In Transit',
  'In Transit': 'Delivered',
  Delivered: null
};

const STATUS_HELP: Record<string, { label: string; hint: string; badgeClass: string }> = {
  Requested: {
    label: 'Requested',
    hint: 'Booking request saved. Waiting for transporter confirmation (still open for shared-trip matching).',
    badgeClass: 'bg-amber-50 text-amber-900 border-amber-300'
  },
  Confirmed: {
    label: 'Confirmed',
    hint: 'Trip confirmed. Keep your crop batch packed and ready at the pick-up place.',
    badgeClass: 'bg-sky-50 text-sky-900 border-sky-300'
  },
  'In Transit': {
    label: 'In Transit',
    hint: 'Your harvest is on the way to the market or buyer.',
    badgeClass: 'bg-indigo-50 text-indigo-900 border-indigo-300'
  },
  Delivered: {
    label: 'Delivered',
    hint: 'Reached destination. Record the completed sale below to update your remaining stock.',
    badgeClass: 'bg-emerald-50 text-emerald-900 border-emerald-300'
  }
};

function defaultLocalDateTimePlusHours(hours: number): string {
  const d = new Date(Date.now() + hours * 3600000);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function defaultPickupLocation(user: UserProfile): string {
  return [user.village, user.district].filter((v) => Boolean(v && v.trim())).join(', ');
}

export const SmartLogisticsPage: React.FC<{ user: UserProfile }> = ({ user }) => {
  const [batches, setBatches] = useState<BatchRecord[]>([]);
  const [options, setOptions] = useState<any[]>([]);
  const [requests, setRequests] = useState<any[]>([]);
  const [matches, setMatches] = useState<any[]>([]);
  const [assumptions, setAssumptions] = useState<any>(null);
  const [sales, setSales] = useState<any[]>([]);
  const [salesQuery, setSalesQuery] = useState('');
  const [loading, setLoading] = useState(true);

  const bookFormRef = useRef<HTMLFormElement | null>(null);

  // Add Vehicle form
  const [showAddVehicle, setShowAddVehicle] = useState(false);
  const [vType, setVType] = useState('');
  const [vCap, setVCap] = useState('');
  const [vRate, setVRate] = useState('');
  const [vLoad, setVLoad] = useState('100');
  const [vFlat, setVFlat] = useState('0');
  const [vBase, setVBase] = useState(user.district || '');
  const [vContact, setVContact] = useState('');
  const [vBusy, setVBusy] = useState(false);

  // Book Transport form
  const [rBatchId, setRBatchId] = useState('');
  const [rPickup, setRPickup] = useState(() => defaultPickupLocation(user));
  const [rDest, setRDest] = useState('');
  const [rDist, setRDist] = useState(user.district || '');
  const [rQty, setRQty] = useState('');
  const [rDistKm, setRDistKm] = useState('');
  const [rVehicleId, setRVehicleId] = useState('');
  const [rDate, setRDate] = useState(() => defaultLocalDateTimePlusHours(3));
  const [rNotes, setRNotes] = useState('');
  const [rCostPreview, setRCostPreview] = useState<any>(null);
  const [rBusy, setRBusy] = useState(false);

  // Completed Sale form
  const [sBatchId, setSBatchId] = useState('');
  const [sTarget, setSTarget] = useState('');
  const [sQty, setSQty] = useState('');
  const [sPrice, setSPrice] = useState('');
  const [sTrans, setSTrans] = useState('0');
  const [sComm, setSComm] = useState('0');
  const [sQualCut, setSQualCut] = useState('0');
  const [sBusy, setSBusy] = useState(false);

  // Expandable booking details
  const [expandedReq, setExpandedReq] = useState<Record<string, boolean>>({});
  const [updatingReqId, setUpdatingReqId] = useState<string | null>(null);
  const [downloadingCsv, setDownloadingCsv] = useState(false);

  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const loadAll = async () => {
    setLoading(true);
    try {
      const [batRes, optRes, reqRes, matchRes, salRes] = await Promise.all([
        apiFetch('/harvest-vision/batches'),
        apiFetch('/smart-logistics/options'),
        apiFetch('/smart-logistics/requests'),
        apiFetch('/smart-logistics/shared-matches'),
        apiFetch(`/smart-logistics/sales${salesQuery ? `?q=${encodeURIComponent(salesQuery)}` : ''}`)
      ]);
      const activeBats: BatchRecord[] = (batRes.batches || []).filter((b: BatchRecord) => b.remaining_weight_kg > 0);
      setBatches(activeBats);
      setOptions(optRes.options || []);
      setRequests(reqRes.requests || []);
      setMatches(matchRes.matches || []);
      setAssumptions(matchRes.assumptions || null);
      setSales(salRes.sales || []);

      if (!rBatchId && activeBats[0]) {
        setRBatchId(activeBats[0].batch_id);
        setRQty(String(activeBats[0].remaining_weight_kg));
      }
      if (!sBatchId && activeBats[0]) {
        setSBatchId(activeBats[0].batch_id);
      }
    } catch (e: any) {
      setErr(e.message || 'Could not load transport and sales details.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, [salesQuery]);

  useEffect(() => {
    const km = parseFloat(rDistKm);
    if (!Number.isFinite(km) || km <= 0 || km > 1000) {
      setRCostPreview(null);
      return;
    }
    let cancelled = false;
    apiFetch(`/smart-logistics/cost-estimate?distance_km=${km}${rVehicleId ? `&vehicle_id=${encodeURIComponent(rVehicleId)}` : ''}`)
      .then((res) => {
        if (!cancelled) setRCostPreview(res.estimate || null);
      })
      .catch(() => {
        if (!cancelled) setRCostPreview(null);
      });
    return () => {
      cancelled = true;
    };
  }, [rDistKm, rVehicleId]);

  const selectedBookBatch = batches.find((b) => b.batch_id === rBatchId) || null;
  const selectedBookVehicle = options.find((o) => o.vehicle_id === rVehicleId) || null;
  const selectedSaleBatch = batches.find((b) => b.batch_id === sBatchId) || null;

  const handleBookBatchChange = (nextBatchId: string) => {
    setRBatchId(nextBatchId);
    const found = batches.find((b) => b.batch_id === nextBatchId);
    if (found) {
      setRQty(String(found.remaining_weight_kg));
    } else {
      setRQty('');
    }
  };

  const handleUseVehicle = (vehicleId: string) => {
    setRVehicleId(vehicleId);
    setMsg('Vehicle selected in the Book Transport form below.');
    bookFormRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const submitVehicle = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    setMsg('');

    const cap = parseFloat(vCap);
    const rate = parseFloat(vRate);
    const loadFee = parseFloat(vLoad || '0');
    const flatFee = parseFloat(vFlat || '0');

    if (vType.trim().length < 2) {
      setErr('Please enter the vehicle type (for example: Tata Ace or Tractor Trolley).');
      return;
    }
    if (!Number.isFinite(cap) || cap <= 0) {
      setErr('Please enter a valid maximum load capacity in kg (greater than 0).');
      return;
    }
    if (!Number.isFinite(rate) || rate < 0) {
      setErr('Please enter a valid cost per km (0 or more).');
      return;
    }
    if (!Number.isFinite(loadFee) || loadFee < 0 || !Number.isFinite(flatFee) || flatFee < 0) {
      setErr('Loading fee and flat fee cannot be negative.');
      return;
    }
    if (vBase.trim().length < 2) {
      setErr('Please enter the village or town where this vehicle is based.');
      return;
    }

    setVBusy(true);
    try {
      await apiFetch('/smart-logistics/options', {
        method: 'POST',
        body: JSON.stringify({
          vehicle_type: vType.trim(),
          capacity_kg: cap,
          rate_per_km_inr: rate,
          flat_fee_inr: flatFee,
          loading_charge_inr: loadFee,
          base_location: vBase.trim(),
          contact: vContact.trim() || null
        })
      });
      setVType('');
      setVCap('');
      setVRate('');
      setVFlat('0');
      setVLoad('100');
      setVContact('');
      setShowAddVehicle(false);
      setMsg('Vehicle saved. You can now pick it when booking transport.');
      await loadAll();
    } catch (e: any) {
      setErr(e.message || 'Could not save vehicle details.');
    } finally {
      setVBusy(false);
    }
  };

  const submitRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    setMsg('');

    if (!rBatchId) {
      setErr('Please choose a crop batch to transport.');
      return;
    }
    const qty = parseFloat(rQty);
    const km = parseFloat(rDistKm);

    if (rPickup.trim().length < 2) {
      setErr('Please enter the pick-up place where the harvest will be collected.');
      return;
    }
    if (rDest.trim().length < 2) {
      setErr('Please enter the drop-off market or buyer place.');
      return;
    }
    if (rDist.trim().length < 2) {
      setErr('Please enter the destination district (used for shared trip matching).');
      return;
    }
    if (!Number.isFinite(qty) || qty <= 0) {
      setErr('Please enter the weight to send in kg (greater than 0).');
      return;
    }
    if (selectedBookBatch && qty > selectedBookBatch.remaining_weight_kg) {
      setErr(`You only have ${selectedBookBatch.remaining_weight_kg} kg remaining in "${selectedBookBatch.batch_name}". Please enter ${selectedBookBatch.remaining_weight_kg} kg or less.`);
      return;
    }
    if (selectedBookVehicle && qty > selectedBookVehicle.capacity_kg) {
      setErr(`${selectedBookVehicle.vehicle_type} can carry up to ${selectedBookVehicle.capacity_kg} kg. Choose a larger vehicle or reduce the weight.`);
      return;
    }
    if (!Number.isFinite(km) || km <= 0 || km > 1000) {
      setErr('Please enter the road distance in km (between 1 and 1000 km).');
      return;
    }
    if (!rDate) {
      setErr('Please select the date and time you need pick-up.');
      return;
    }

    setRBusy(true);
    try {
      const res = await apiFetch<{ request: any }>('/smart-logistics/requests', {
        method: 'POST',
        body: JSON.stringify({
          batch_id: rBatchId,
          pickup_location: rPickup.trim(),
          destination: rDest.trim(),
          destination_district: rDist.trim(),
          quantity_kg: qty,
          required_datetime: rDate,
          estimated_distance_km: km,
          vehicle_id: rVehicleId || null,
          requirements: rNotes.trim() || null
        })
      });
      const created = res.request;
      setMsg(
        `Transport request ${created?.request_id || ''} created for ${qty} kg (${rPickup.trim()} → ${rDest.trim()}). Estimated cost: ₹${created?.estimated_cost_inr ?? rCostPreview?.total_estimated_cost_inr ?? '--'}. Status: Requested.`
      );
      setRNotes('');
      await loadAll();
    } catch (e: any) {
      setErr(e.message || 'Could not create transport request.');
    } finally {
      setRBusy(false);
    }
  };

  const advanceStatus = async (reqId: string, nextStatus: string) => {
    setErr('');
    setMsg('');
    setUpdatingReqId(reqId);
    try {
      await apiFetch(`/smart-logistics/requests/${reqId}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status: nextStatus })
      });
      setMsg(`Booking ${reqId} updated to "${nextStatus}".`);
      await loadAll();
    } catch (e: any) {
      setErr(e.message || 'Could not update delivery status.');
    } finally {
      setUpdatingReqId(null);
    }
  };

  const submitSale = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    setMsg('');

    if (!sBatchId) {
      setErr('Please choose which crop batch you sold.');
      return;
    }
    const qty = parseFloat(sQty);
    const price = parseFloat(sPrice);
    const trans = parseFloat(sTrans || '0');
    const comm = parseFloat(sComm || '0');
    const qualCut = parseFloat(sQualCut || '0');

    if (sTarget.trim().length < 2) {
      setErr('Please enter the buyer or mandi name.');
      return;
    }
    if (!Number.isFinite(qty) || qty <= 0) {
      setErr('Please enter the weight sold in kg (greater than 0).');
      return;
    }
    if (selectedSaleBatch && qty > selectedSaleBatch.remaining_weight_kg) {
      setErr(`Only ${selectedSaleBatch.remaining_weight_kg} kg is left in "${selectedSaleBatch.batch_name}". You cannot sell more than what remains.`);
      return;
    }
    if (!Number.isFinite(price) || price < 0) {
      setErr('Please enter a valid selling price per kg.');
      return;
    }
    if (trans < 0 || comm < 0 || qualCut < 0) {
      setErr('Transport cost, mandi fee, and quality cut cannot be negative.');
      return;
    }

    setSBusy(true);
    try {
      const res = await apiFetch('/smart-logistics/sales', {
        method: 'POST',
        body: JSON.stringify({
          batch_id: sBatchId,
          buyer_or_market: sTarget.trim(),
          quantity_kg: qty,
          price_per_kg_inr: price,
          transport_cost_inr: trans,
          commission_inr: comm,
          quality_discount_inr: qualCut
        })
      });
      setMsg(
        `Sale saved! Net money received: ₹${res.sale.net_received_inr}. Remaining stock in ${res.batch.batch_name || res.batch.batch_id}: ${res.batch.remaining_weight_kg} kg.`
      );
      setSQty('');
      setSPrice('');
      setSTrans('0');
      setSComm('0');
      setSQualCut('0');
      await loadAll();
    } catch (e: any) {
      setErr(e.message || 'Could not record sale.');
    } finally {
      setSBusy(false);
    }
  };

  const downloadCsv = async () => {
    setErr('');
    setDownloadingCsv(true);
    try {
      const csvText = await apiFetch<string>('/smart-logistics/export/csv');
      const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'harvestiq_logistics_sales.csv';
      a.click();
      URL.revokeObjectURL(url);
      setMsg('Sales and transport report downloaded (harvestiq_logistics_sales.csv).');
    } catch (e: any) {
      setErr(e.message || 'Could not download CSV report.');
    } finally {
      setDownloadingCsv(false);
    }
  };

  const saleQtyNum = parseFloat(sQty);
  const salePriceNum = parseFloat(sPrice);
  const salePreviewValid = Number.isFinite(saleQtyNum) && saleQtyNum > 0 && Number.isFinite(salePriceNum) && salePriceNum >= 0;
  const saleGross = salePreviewValid ? saleQtyNum * salePriceNum : 0;
  const saleDeductions = (parseFloat(sTrans || '0') || 0) + (parseFloat(sComm || '0') || 0) + (parseFloat(sQualCut || '0') || 0);
  const saleNetPreview = Math.round((saleGross - saleDeductions) * 100) / 100;

  const defaultRatePerKm = assumptions?.default_rate_per_km_inr ?? 18;
  const defaultLoadingCharge = assumptions?.default_loading_charge_inr ?? 100;
  const defaultOtherCharge = assumptions?.default_other_charge_inr ?? 50;

  return (
    <div className="space-y-6">
      {/* Header + Primary Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-[#14291D]">SmartLogistics — Book Transport, Share Trips & Record Sales</h2>
          <p className="text-xs text-[#64748B]">
            Check available vehicles, request transport with an estimated cost, see shared-trip savings, track delivery stages, and record completed sales.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowAddVehicle((v) => !v)}
            className="px-3.5 py-2.5 rounded-xl border border-[#E5E7EB] bg-white hover:bg-[#F4F9F5] text-[#14291D] font-semibold text-xs flex items-center gap-1.5 tap-target"
          >
            <Truck className="w-4 h-4 text-[#1B9A46]" /> {showAddVehicle ? 'Hide Vehicle Form' : 'Add a Vehicle'}
          </button>
          <button
            type="button"
            onClick={() => void downloadCsv()}
            disabled={downloadingCsv}
            className="px-3.5 py-2.5 rounded-xl bg-[#14291D] hover:bg-black text-white font-semibold text-xs flex items-center gap-1.5 tap-target disabled:opacity-50"
          >
            <Download className="w-4 h-4" /> {downloadingCsv ? 'Downloading...' : 'Download Report (CSV)'}
          </button>
        </div>
      </div>

      {/* Simple 3-Step Guide for Farmers */}
      <div className="rounded-2xl bg-[#F4F9F5] border border-[#E5E7EB] p-4 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
        <div className="bg-white rounded-xl p-3 border border-[#E5E7EB]">
          <div className="font-bold text-[#14291D]">1. Pick or Estimate Transport</div>
          <p className="text-[#64748B] mt-0.5">
            Choose an available vehicle below or use the standard rate estimate. Enter your pick-up place, destination, weight (kg), and distance (km).
          </p>
        </div>
        <div className="bg-white rounded-xl p-3 border border-[#E5E7EB]">
          <div className="font-bold text-[#14291D]">2. Share Trips & Track Delivery</div>
          <p className="text-[#64748B] mt-0.5">
            See if nearby farmers on a similar route can share a vehicle to lower costs, then update your trip status as it moves to Delivered.
          </p>
        </div>
        <div className="bg-white rounded-xl p-3 border border-[#E5E7EB]">
          <div className="font-bold text-[#14291D]">3. Record Your Sale</div>
          <p className="text-[#64748B] mt-0.5">
            After selling, enter the final kg sold, price, and actual expenses so your remaining harvest stock updates automatically.
          </p>
        </div>
      </div>

      {err && (
        <div className="p-3.5 rounded-xl bg-red-50 border border-red-200 text-xs font-semibold text-red-700 flex items-start gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{err}</span>
        </div>
      )}
      {msg && (
        <div className="p-3.5 rounded-xl bg-[#F4F9F5] border border-[#1B9A46]/40 text-xs font-semibold text-[#14291D] flex items-start gap-2">
          <CheckCircle2 className="w-4 h-4 text-[#1B9A46] shrink-0 mt-0.5" />
          <span>{msg}</span>
        </div>
      )}

      {/* Add Vehicle Option Form */}
      {showAddVehicle && (
        <form onSubmit={submitVehicle} className="bg-white rounded-2xl border-2 border-[#1B9A46]/30 p-5 shadow-sm space-y-4 text-xs">
          <div>
            <h3 className="font-bold text-sm text-[#14291D]">Add a Transport Vehicle</h3>
            <p className="text-[#64748B] mt-0.5">
              Add a local tempo, tractor, pickup van, or truck so you and other farmers can pick it when booking transport.
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label className="font-semibold text-[#14291D] block mb-1">Vehicle Type *</label>
              <input
                required
                value={vType}
                onChange={(e) => setVType(e.target.value)}
                placeholder="e.g. Tata Ace / Bolero Pickup"
                className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
              />
            </div>
            <div>
              <label className="font-semibold text-[#14291D] block mb-1">Max Load Capacity (kg) *</label>
              <input
                type="number"
                step="10"
                min="1"
                required
                value={vCap}
                onChange={(e) => setVCap(e.target.value)}
                placeholder="e.g. 800 kg"
                className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
              />
              <span className="text-[11px] text-[#64748B]">Max weight the vehicle can carry in one trip</span>
            </div>
            <div>
              <label className="font-semibold text-[#14291D] block mb-1">Travel Rate (₹ per km) *</label>
              <input
                type="number"
                step="0.5"
                min="0"
                required
                value={vRate}
                onChange={(e) => setVRate(e.target.value)}
                placeholder="e.g. 17"
                className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
              />
              <span className="text-[11px] text-[#64748B]">Charge for each km of distance</span>
            </div>
            <div>
              <label className="font-semibold text-[#14291D] block mb-1">Loading / Unloading Fee (₹) *</label>
              <input
                type="number"
                step="10"
                min="0"
                required
                value={vLoad}
                onChange={(e) => setVLoad(e.target.value)}
                placeholder="e.g. 100"
                className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
              />
              <span className="text-[11px] text-[#64748B]">One-time loading charge per trip</span>
            </div>
            <div>
              <label className="font-semibold text-[#14291D] block mb-1">Fixed Trip Fee (₹, optional)</label>
              <input
                type="number"
                step="10"
                min="0"
                value={vFlat}
                onChange={(e) => setVFlat(e.target.value)}
                placeholder="0"
                className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
              />
            </div>
            <div>
              <label className="font-semibold text-[#14291D] block mb-1">Vehicle Home Place *</label>
              <input
                required
                value={vBase}
                onChange={(e) => setVBase(e.target.value)}
                placeholder="e.g. Mysuru"
                className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
              />
            </div>
            <div>
              <label className="font-semibold text-[#14291D] block mb-1">Driver / Owner Phone (optional)</label>
              <input
                type="tel"
                value={vContact}
                onChange={(e) => setVContact(e.target.value)}
                placeholder="e.g. 9876543210"
                className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
              />
            </div>
          </div>
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={vBusy}
              className="px-5 py-2.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold disabled:opacity-50 tap-target"
            >
              {vBusy ? 'Saving...' : 'Save Vehicle'}
            </button>
            <button
              type="button"
              onClick={() => setShowAddVehicle(false)}
              className="px-4 py-2.5 rounded-xl border border-[#E5E7EB] text-[#64748B] font-semibold"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {/* Available Transport Vehicles */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-bold text-base text-[#14291D] flex items-center gap-2">
              <Truck className="w-5 h-5 text-[#1B9A46]" /> Available Transport Vehicles
            </h3>
            <p className="text-xs text-[#64748B]">
              Vehicles listed here can carry your harvest to market. Check the max weight (kg) and travel rate (₹/km), or leave no vehicle selected to use the standard estimate (₹{defaultRatePerKm}/km).
            </p>
          </div>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-[#F4F9F5] border border-[#E5E7EB] text-[#14291D]">
            {options.length} vehicle{options.length === 1 ? '' : 's'} listed
          </span>
        </div>

        {loading && options.length === 0 ? (
          <div className="text-xs text-[#64748B] py-4">Loading vehicles...</div>
        ) : options.length === 0 ? (
          <div className="p-4 rounded-xl border border-dashed border-[#E5E7EB] bg-[#F4F9F5]/40 text-xs text-[#64748B] flex flex-wrap items-center justify-between gap-3">
            <span>
              No custom vehicles added yet. You can still book transport using the standard cost estimate (₹{defaultRatePerKm}/km + ₹{defaultLoadingCharge} loading + ₹{defaultOtherCharge} other charges), or add a local vehicle.
            </span>
            <button
              type="button"
              onClick={() => setShowAddVehicle(true)}
              className="px-3.5 py-2 rounded-xl bg-[#14291D] text-white font-semibold"
            >
              Add a Vehicle
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            {options.map((o) => {
              const isSelected = rVehicleId === o.vehicle_id;
              return (
                <div
                  key={o.vehicle_id}
                  className={`p-4 rounded-xl border transition flex flex-col justify-between gap-3 ${
                    isSelected ? 'border-[#1B9A46] bg-[#F4F9F5]' : 'border-[#E5E7EB] bg-[#F4F9F5]/40'
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="font-bold text-sm text-[#14291D]">{o.vehicle_type}</div>
                      <div className="flex items-center gap-1">
                        <SourceBadge source={o.source || 'MANUAL'} />
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                            o.available
                              ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                              : 'bg-stone-100 text-stone-600 border-stone-200'
                          }`}
                        >
                          {o.available ? 'Available' : 'Unavailable'}
                        </span>
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-2 pt-1">
                      <div className="p-2 rounded-lg bg-white border border-[#E5E7EB]">
                        <div className="text-[10px] text-[#64748B]">Max Load</div>
                        <div className="font-bold text-[#14291D]">{o.capacity_kg} kg</div>
                      </div>
                      <div className="p-2 rounded-lg bg-white border border-[#E5E7EB]">
                        <div className="text-[10px] text-[#64748B]">Travel Rate</div>
                        <div className="font-bold text-[#1B9A46]">₹{o.rate_per_km_inr}/km</div>
                      </div>
                    </div>
                    <div className="text-[#64748B] space-y-0.5 pt-1">
                      <div>
                        Loading fee: <b className="text-[#14291D]">₹{o.loading_charge_inr}</b>
                        {Number(o.flat_fee_inr) > 0 && (
                          <> · Flat trip fee: <b className="text-[#14291D]">₹{o.flat_fee_inr}</b></>
                        )}
                      </div>
                      <div className="flex items-center gap-1">
                        <MapPin className="w-3.5 h-3.5 text-[#1B9A46]" /> Based in: <b className="text-[#14291D]">{o.base_location}</b>
                      </div>
                      {o.contact && (
                        <div className="flex items-center gap-1">
                          <Phone className="w-3.5 h-3.5 text-[#1B9A46]" /> Contact: <b className="text-[#14291D]">{o.contact}</b>
                        </div>
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={!o.available}
                    onClick={() => handleUseVehicle(o.vehicle_id)}
                    className={`w-full py-2 rounded-lg font-semibold transition ${
                      isSelected
                        ? 'bg-[#14291D] text-white'
                        : 'bg-white border border-[#1B9A46] text-[#1B9A46] hover:bg-[#1B9A46] hover:text-white disabled:opacity-40'
                    }`}
                  >
                    {isSelected ? 'Selected for Booking' : 'Use This Vehicle'}
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Forms Grid: Book Transport & Record Completed Sale */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Book Transport Form */}
        <form
          ref={bookFormRef}
          onSubmit={submitRequest}
          className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4 text-xs"
        >
          <div>
            <h3 className="font-bold text-base text-[#14291D] flex items-center gap-2">
              <Truck className="w-5 h-5 text-[#1B9A46]" /> Book Transport
            </h3>
            <p className="text-[#64748B] mt-0.5">
              Request a vehicle to move your crop batch from your farm or storage shed to a mandi or buyer.
            </p>
          </div>

          {batches.length === 0 ? (
            <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
              You do not have any crop batches with remaining weight yet. Add a crop batch in <b>HarvestVision</b> first before booking transport.
            </div>
          ) : (
            <>
              <div className="space-y-3">
                <div>
                  <label className="font-semibold text-[#14291D] block mb-1">1. Crop Batch to Transport *</label>
                  <select
                    value={rBatchId}
                    onChange={(e) => handleBookBatchChange(e.target.value)}
                    className="w-full p-2.5 rounded-xl border border-[#E5E7EB] bg-white"
                  >
                    <option value="">Choose Crop Batch</option>
                    {batches.map((b) => (
                      <option key={b.batch_id} value={b.batch_id}>
                        {b.batch_name} — {b.remaining_weight_kg} kg left ({b.batch_id})
                      </option>
                    ))}
                  </select>
                  {selectedBookBatch && (
                    <span className="text-[11px] text-[#64748B] mt-0.5 block">
                      Available in this batch: <b>{selectedBookBatch.remaining_weight_kg} kg</b> ({selectedBookBatch.location})
                    </span>
                  )}
                </div>

                <div>
                  <label className="font-semibold text-[#14291D] block mb-1">2. Vehicle Choice (Optional)</label>
                  <select
                    value={rVehicleId}
                    onChange={(e) => setRVehicleId(e.target.value)}
                    className="w-full p-2.5 rounded-xl border border-[#E5E7EB] bg-white"
                  >
                    <option value="">
                      No specific vehicle (Use Standard Estimate: ₹{defaultRatePerKm}/km)
                    </option>
                    {options.map((o) => (
                      <option key={o.vehicle_id} value={o.vehicle_id} disabled={!o.available}>
                        {o.vehicle_type} — max {o.capacity_kg} kg · ₹{o.rate_per_km_inr}/km · ₹{o.loading_charge_inr} loading
                      </option>
                    ))}
                  </select>
                  <span className="text-[11px] text-[#64748B] mt-0.5 block">
                    If you leave this on Standard Estimate, cost is estimated at ₹{defaultRatePerKm}/km + ₹{defaultLoadingCharge} loading + ₹{defaultOtherCharge} other charges.
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">3. Pick-up Place (Collection) *</label>
                    <input
                      required
                      value={rPickup}
                      onChange={(e) => setRPickup(e.target.value)}
                      placeholder="e.g. Farm / Village / Shed"
                      className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
                    />
                    <span className="text-[11px] text-[#64748B]">Where the vehicle collects your batch</span>
                  </div>
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">4. Drop-off Place (Destination) *</label>
                    <input
                      required
                      value={rDest}
                      onChange={(e) => setRDest(e.target.value)}
                      placeholder="e.g. Mysuru APMC / Buyer Shop"
                      className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
                    />
                    <span className="text-[11px] text-[#64748B]">Mandi or buyer location to deliver to</span>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Destination District *</label>
                    <input
                      required
                      value={rDist}
                      onChange={(e) => setRDist(e.target.value)}
                      placeholder="e.g. Mysuru"
                      className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
                    />
                    <span className="text-[11px] text-[#64748B]">Used to match shared trips</span>
                  </div>
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Weight to Send (kg) *</label>
                    <div className="flex items-center border border-[#E5E7EB] rounded-xl overflow-hidden bg-white">
                      <input
                        type="number"
                        step="0.5"
                        min="0.5"
                        required
                        value={rQty}
                        onChange={(e) => setRQty(e.target.value)}
                        placeholder="e.g. 50"
                        className="w-full p-2.5 focus:outline-none"
                      />
                      <span className="px-2.5 py-2.5 bg-[#F4F9F5] border-l border-[#E5E7EB] font-bold text-[#64748B]">kg</span>
                    </div>
                    <span className="text-[11px] text-[#64748B]">
                      {selectedBookBatch ? `Max ${selectedBookBatch.remaining_weight_kg} kg in batch` : 'Enter weight in kg'}
                    </span>
                  </div>
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Road Distance (km) *</label>
                    <div className="flex items-center border border-[#E5E7EB] rounded-xl overflow-hidden bg-white">
                      <input
                        type="number"
                        step="0.5"
                        min="1"
                        max="1000"
                        required
                        value={rDistKm}
                        onChange={(e) => setRDistKm(e.target.value)}
                        placeholder="e.g. 14"
                        className="w-full p-2.5 focus:outline-none"
                      />
                      <span className="px-2.5 py-2.5 bg-[#F4F9F5] border-l border-[#E5E7EB] font-bold text-[#64748B]">km</span>
                    </div>
                    <span className="text-[11px] text-[#64748B]">One-way distance to drop-off</span>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Pick-up Date & Time *</label>
                    <input
                      type="datetime-local"
                      required
                      value={rDate}
                      onChange={(e) => setRDate(e.target.value)}
                      className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
                    />
                    <span className="text-[11px] text-[#64748B]">When the vehicle should arrive</span>
                  </div>
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Notes for Driver (Optional)</label>
                    <input
                      value={rNotes}
                      onChange={(e) => setRNotes(e.target.value)}
                      placeholder="e.g. Morning pick-up, bring crates"
                      className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
                    />
                  </div>
                </div>
              </div>

              {/* Estimated Transport Cost Box */}
              {rCostPreview ? (
                <div className="p-3.5 rounded-xl bg-[#F4F9F5] border border-[#1B9A46]/30 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-[#14291D] flex items-center gap-1.5">
                      Estimated Transport Cost <SourceBadge source="ESTIMATE" />
                    </span>
                    <span className="text-base font-extrabold text-[#1B9A46]">
                      ₹{rCostPreview.total_estimated_cost_inr}
                    </span>
                  </div>
                  <div className="text-[11px] text-[#14291D] space-y-0.5">
                    <div>
                      • Travel charge: {rCostPreview.distance_km} km × ₹{rCostPreview.rate_per_km_inr}/km
                      {Number(rCostPreview.round_trip_multiplier) !== 1 ? ` × ${rCostPreview.round_trip_multiplier}` : ''} ={' '}
                      <b>₹{rCostPreview.distance_cost_inr}</b>
                    </div>
                    <div>
                      • Loading / unloading charge: <b>₹{rCostPreview.loading_charge_inr}</b>
                      {Number(rCostPreview.flat_fee_inr) > 0 && (
                        <> · Fixed vehicle fee: <b>₹{rCostPreview.flat_fee_inr}</b></>
                      )}
                    </div>
                    <div>
                      • Other charges (toll / misc estimate): <b>₹{rCostPreview.other_charge_inr}</b>
                    </div>
                  </div>
                  <div className="text-[11px] text-[#64748B] flex items-start gap-1 pt-1 border-t border-[#E5E7EB]">
                    <Info className="w-3.5 h-3.5 shrink-0 mt-0.5 text-[#1B9A46]" />
                    <span>This is an estimate only (not a confirmed driver quote). Agree on the final price with your transporter before loading.</span>
                  </div>
                </div>
              ) : (
                <div className="p-3 rounded-xl bg-stone-50 border border-dashed border-[#E5E7EB] text-[#64748B]">
                  Enter your <b>Road Distance (km)</b> above to see the estimated transport cost breakdown.
                </div>
              )}

              <button
                type="submit"
                disabled={rBusy || !rBatchId}
                className="w-full py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm tap-target disabled:opacity-50"
              >
                {rBusy ? 'Sending Request...' : 'Send Transport Request'}
              </button>
            </>
          )}
        </form>

        {/* Record Completed Sale (Atomic Inventory Update) */}
        <form onSubmit={submitSale} className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4 text-xs">
          <div>
            <h3 className="font-bold text-base text-[#14291D] flex items-center gap-2">
              <IndianRupee className="w-5 h-5 text-[#1B9A46]" /> Record a Completed Sale
            </h3>
            <p className="text-[#64748B] mt-0.5">
              Enter what you actually sold so HARVESTIQ deducts the sold kg from your batch and tracks your real money received.
            </p>
          </div>

          {batches.length === 0 ? (
            <div className="p-4 rounded-xl bg-stone-50 border border-dashed border-[#E5E7EB] text-[#64748B]">
              No crop batches with remaining stock right now. Add a crop batch in <b>HarvestVision</b> to record sales.
            </div>
          ) : (
            <>
              <div className="space-y-3">
                <div>
                  <label className="font-semibold text-[#14291D] block mb-1">1. Crop Batch Sold *</label>
                  <select
                    value={sBatchId}
                    onChange={(e) => setSBatchId(e.target.value)}
                    className="w-full p-2.5 rounded-xl border border-[#E5E7EB] bg-white"
                  >
                    <option value="">Choose Crop Batch</option>
                    {batches.map((b) => (
                      <option key={b.batch_id} value={b.batch_id}>
                        {b.batch_name} — {b.remaining_weight_kg} kg left ({b.batch_id})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="font-semibold text-[#14291D] block mb-1">2. Who Bought It (Buyer or Mandi Name) *</label>
                  <input
                    required
                    value={sTarget}
                    onChange={(e) => setSTarget(e.target.value)}
                    placeholder="e.g. Mysuru APMC or Fresh Mart"
                    className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Weight Sold (kg) *</label>
                    <div className="flex items-center border border-[#E5E7EB] rounded-xl overflow-hidden bg-white">
                      <input
                        type="number"
                        step="0.5"
                        min="0.5"
                        required
                        value={sQty}
                        onChange={(e) => setSQty(e.target.value)}
                        placeholder="e.g. 50"
                        className="w-full p-2.5 focus:outline-none"
                      />
                      <span className="px-2.5 py-2.5 bg-[#F4F9F5] border-l border-[#E5E7EB] font-bold text-[#64748B]">kg</span>
                    </div>
                    {selectedSaleBatch && (
                      <span className="text-[11px] text-[#64748B]">Max {selectedSaleBatch.remaining_weight_kg} kg available</span>
                    )}
                  </div>
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Final Selling Price (₹/kg) *</label>
                    <div className="flex items-center border border-[#E5E7EB] rounded-xl overflow-hidden bg-white">
                      <input
                        type="number"
                        step="0.5"
                        min="0"
                        required
                        value={sPrice}
                        onChange={(e) => setSPrice(e.target.value)}
                        placeholder="e.g. 25"
                        className="w-full p-2.5 focus:outline-none"
                      />
                      <span className="px-2.5 py-2.5 bg-[#F4F9F5] border-l border-[#E5E7EB] font-bold text-[#64748B]">₹/kg</span>
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Final Transport Paid (₹)</label>
                    <input
                      type="number"
                      step="1"
                      min="0"
                      value={sTrans}
                      onChange={(e) => setSTrans(e.target.value)}
                      placeholder="0"
                      className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
                    />
                  </div>
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Mandi Fee / Commission (₹)</label>
                    <input
                      type="number"
                      step="1"
                      min="0"
                      value={sComm}
                      onChange={(e) => setSComm(e.target.value)}
                      placeholder="0"
                      className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
                    />
                  </div>
                  <div>
                    <label className="font-semibold text-[#14291D] block mb-1">Quality Cut (₹, optional)</label>
                    <input
                      type="number"
                      step="1"
                      min="0"
                      value={sQualCut}
                      onChange={(e) => setSQualCut(e.target.value)}
                      placeholder="0"
                      className="w-full p-2.5 rounded-xl border border-[#E5E7EB]"
                    />
                  </div>
                </div>
              </div>

              {salePreviewValid && (
                <div className="p-3.5 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] flex items-center justify-between gap-2">
                  <div className="text-[11px] text-[#64748B]">
                    Gross: <b className="text-[#14291D]">₹{saleGross.toFixed(0)}</b> − Expenses:{' '}
                    <b className="text-[#14291D]">₹{saleDeductions.toFixed(0)}</b>
                  </div>
                  <div className="text-right">
                    <div className="text-[10px] font-semibold text-[#64748B]">Money You Take Home</div>
                    <div className="text-base font-extrabold text-[#1B9A46]">₹{saleNetPreview.toFixed(2)}</div>
                  </div>
                </div>
              )}

              <button
                type="submit"
                disabled={sBusy || !sBatchId}
                className="w-full py-3 rounded-xl bg-[#14291D] hover:bg-black text-white font-semibold text-sm tap-target disabled:opacity-50"
              >
                {sBusy ? 'Saving Sale...' : 'Save Sale & Update Stock'}
              </button>
            </>
          )}
        </form>
      </div>

      {/* Shared-Delivery Matches */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-bold text-base text-[#14291D] flex items-center gap-2">
              <Users className="w-5 h-5 text-[#1B9A46]" /> Share Transport & Save Money
            </h3>
            <p className="text-xs text-[#64748B]">
              When 2 or more open bookings (Requested status) head to the same market or district around the same time and fit in one vehicle, estimated cost is split by weight (kg).
            </p>
          </div>
          <SourceBadge source="ESTIMATE" />
        </div>

        {matches.length === 0 ? (
          <div className="text-xs text-[#64748B] p-4 rounded-xl border border-dashed border-[#E5E7EB] text-center">
            No matching trips to share right now. Shared options appear automatically when 2 or more open bookings (`Requested`) share a route, time window, and vehicle space.
          </div>
        ) : (
          <div className="space-y-3">
            {matches.map((m) => (
              <div key={m.match_key} className="p-4 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] text-xs space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-bold text-sm text-[#14291D]">Route: {m.route_corridor}</div>
                    <div className="text-[11px] text-[#64748B]">
                      {m.vehicle ? `Vehicle: ${m.vehicle.vehicle_type}` : 'Combined capacity limit'} · Total estimated shared trip cost: <b>₹{m.total_trip_cost_inr}</b> · {m.cost_split_method}
                    </div>
                  </div>
                  <div className="text-right text-[#64748B]">
                    <div>
                      Combined Load: <b className="text-[#14291D]">{m.combined_quantity_kg} / {m.total_capacity_kg} kg</b>
                    </div>
                    <div className="text-[11px]">{m.remaining_capacity_kg} kg space left</div>
                  </div>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                  {m.members.map((mem: any) => (
                    <div key={mem.request_id} className="p-3 rounded-lg bg-white border border-[#E5E7EB] flex justify-between gap-2">
                      <div>
                        <div className="font-bold text-[#14291D]">
                          {mem.batch_id} · {mem.quantity_kg} kg
                        </div>
                        <div className="text-[#64748B]">
                          {mem.pickup_location} → {mem.destination}
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="text-[#64748B] line-through">Alone est: ₹{mem.solo_cost_inr}</div>
                        <div className="font-bold text-[#1B9A46]">
                          Shared est: ₹{mem.shared_cost_inr}
                          {Number(mem.savings_inr) > 0 && ` (Save ₹${mem.savings_inr})`}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Active Transport Requests + Status Flow */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4">
        <div>
          <h3 className="font-bold text-base text-[#14291D]">Your Transport Bookings & Delivery Status</h3>
          <p className="text-xs text-[#64748B]">
            Track every booking from request to delivery and update the status as your trip progresses.
          </p>
        </div>

        {/* Status Meaning Guide */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2 text-[11px]">
          {STATUS_STEPS.map((step, idx) => (
            <div key={step} className="p-2.5 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB]">
              <div className="font-bold text-[#14291D]">
                {idx + 1}. {STATUS_HELP[step].label}
              </div>
              <div className="text-[#64748B] mt-0.5">{STATUS_HELP[step].hint}</div>
            </div>
          ))}
        </div>

        {requests.length === 0 ? (
          <div className="text-xs text-[#64748B] p-4 rounded-xl border border-dashed border-[#E5E7EB] text-center">
            No transport bookings yet. Use the <b>Book Transport</b> form above to create your first booking.
          </div>
        ) : (
          <div className="space-y-3 text-xs">
            {requests.map((r) => {
              const nxt = NEXT_STATUS[r.status];
              const meta = STATUS_HELP[r.status] || STATUS_HELP.Requested;
              const isOpen = Boolean(expandedReq[r.request_id]);
              const stepIdx = STATUS_STEPS.indexOf(r.status);
              const cb = r.cost_breakdown || {};

              return (
                <div key={r.request_id} className="p-4 rounded-xl border border-[#E5E7EB] space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-sm text-[#14291D] flex items-center gap-1.5">
                          <Package className="w-4 h-4 text-[#1B9A46]" />
                          {r.batch_name ? `${r.batch_name} (${r.batch_id})` : r.batch_id}
                        </span>
                        <span className={`px-2.5 py-0.5 rounded-full border font-bold text-[11px] ${meta.badgeClass}`}>
                          {meta.label}
                        </span>
                        {r.is_sample && <SourceBadge source="SAMPLE" />}
                      </div>
                      <div className="text-[#14291D] font-medium">
                        From: <b>{r.pickup_location}</b> → To: <b>{r.destination}</b> ({r.destination_district})
                      </div>
                      <div className="text-[#64748B] flex flex-wrap gap-x-3 gap-y-1">
                        <span>Weight: <b className="text-[#14291D]">{r.quantity_kg} kg</b></span>
                        <span>Distance: <b className="text-[#14291D]">{r.estimated_distance_km} km</b></span>
                        <span>
                          Vehicle: <b className="text-[#14291D]">{r.vehicle_type || 'Standard Estimate'}</b>
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <Clock className="w-3.5 h-3.5 text-[#1B9A46]" />
                          Pick-up: <b className="text-[#14291D]">{new Date(r.required_datetime).toLocaleString()}</b>
                        </span>
                      </div>
                      {r.requirements && (
                        <div className="text-[#64748B]">Note: {r.requirements}</div>
                      )}
                    </div>

                    <div className="flex flex-col sm:items-end gap-2">
                      <div className="text-left sm:text-right bg-[#F4F9F5] px-3 py-2 rounded-xl border border-[#E5E7EB]">
                        <div className="text-[10px] font-semibold text-[#64748B]">Estimated Cost (not final quote)</div>
                        <div className="font-extrabold text-sm text-[#1B9A46]">₹{r.estimated_cost_inr}</div>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {nxt && (
                          <button
                            type="button"
                            disabled={updatingReqId === r.request_id}
                            onClick={() => void advanceStatus(r.request_id, nxt)}
                            className="px-3.5 py-2 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold flex items-center gap-1 tap-target disabled:opacity-50"
                          >
                            {updatingReqId === r.request_id ? 'Updating...' : `Mark as "${nxt}"`} <ArrowRight className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setExpandedReq((p) => ({ ...p, [r.request_id]: !p[r.request_id] }))}
                          className="px-3 py-2 rounded-xl border border-[#E5E7EB] text-[#14291D] font-semibold flex items-center gap-1 hover:bg-[#F4F9F5]"
                        >
                          {isOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                          {isOpen ? 'Hide Details' : 'Cost & History'}
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Step progress indicator */}
                  <div className="grid grid-cols-4 gap-1.5 pt-1">
                    {STATUS_STEPS.map((st, idx) => {
                      const reached = stepIdx >= idx;
                      return (
                        <div
                          key={st}
                          className={`text-center py-1 px-2 rounded-lg text-[10px] font-bold border ${
                            reached
                              ? 'bg-[#1B9A46] text-white border-[#1B9A46]'
                              : 'bg-stone-50 text-[#64748B] border-[#E5E7EB]'
                          }`}
                        >
                          {st}
                        </div>
                      );
                    })}
                  </div>

                  <div className="text-[11px] text-[#64748B]">
                    <b>What happens now:</b> {meta.hint}
                  </div>

                  {isOpen && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 border-t border-[#E5E7EB] text-[11px]">
                      <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] space-y-1">
                        <div className="font-bold text-[#14291D]">Estimated Cost Breakdown</div>
                        <div>Booking ID: <span className="font-mono">{r.request_id}</span></div>
                        <div>Distance: {cb.distance_km ?? r.estimated_distance_km} km × ₹{cb.rate_per_km_inr ?? defaultRatePerKm}/km = ₹{cb.distance_cost_inr ?? '--'}</div>
                        <div>Loading charge: ₹{cb.loading_charge_inr ?? defaultLoadingCharge}</div>
                        {Number(cb.flat_fee_inr) > 0 && <div>Flat vehicle fee: ₹{cb.flat_fee_inr}</div>}
                        <div>Other charges estimate: ₹{cb.other_charge_inr ?? defaultOtherCharge}</div>
                      </div>
                      <div className="p-3 rounded-xl bg-stone-50 border border-[#E5E7EB] space-y-1">
                        <div className="font-bold text-[#14291D]">Status Update History ({(r.history || []).length})</div>
                        {(r.history || []).length === 0 ? (
                          <div className="text-[#64748B]">No updates logged yet.</div>
                        ) : (
                          r.history.map((h: any) => (
                            <div key={h.delivery_id} className="flex justify-between gap-2">
                              <span>
                                <b>{h.status_to}</b> {h.notes ? `— ${h.notes}` : ''}
                              </span>
                              <span className="text-[#64748B] shrink-0">{new Date(h.updated_at).toLocaleString()}</span>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Searchable Sales History */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-bold text-base text-[#14291D]">Past Sales</h3>
            <p className="text-xs text-[#64748B]">All completed sales recorded for your crop batches.</p>
          </div>
          <div className="flex items-center gap-2 border border-[#E5E7EB] rounded-xl px-3 py-1.5 text-xs">
            <Search className="w-3.5 h-3.5 text-[#64748B]" />
            <input
              value={salesQuery}
              onChange={(e) => setSalesQuery(e.target.value)}
              placeholder="Search by batch or buyer..."
              className="focus:outline-none"
            />
          </div>
        </div>
        {sales.length === 0 ? (
          <div className="text-xs text-[#64748B] p-4 rounded-xl border border-dashed border-[#E5E7EB] text-center">
            No sales recorded yet. Use <b>Record a Completed Sale</b> above after selling a batch.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-[#E5E7EB] text-[#64748B]">
                  <th className="py-2 px-3">Sale ID</th>
                  <th className="py-2 px-3">Crop Batch</th>
                  <th className="py-2 px-3">Market / Buyer</th>
                  <th className="py-2 px-3">Weight Sold</th>
                  <th className="py-2 px-3">Price</th>
                  <th className="py-2 px-3">Costs Deducted</th>
                  <th className="py-2 px-3">Money Received</th>
                  <th className="py-2 px-3">Date</th>
                </tr>
              </thead>
              <tbody>
                {sales.map((s) => {
                  const costs = (Number(s.transport_cost_inr) || 0) + (Number(s.commission_inr) || 0) + (Number(s.quality_discount_inr) || 0);
                  return (
                    <tr key={s.sale_id} className="border-b border-[#E5E7EB]/60">
                      <td className="py-2.5 px-3 font-mono">{s.sale_id}</td>
                      <td className="py-2.5 px-3 font-semibold">
                        {s.batch_name ? `${s.batch_name} (${s.batch_id})` : s.batch_id}
                      </td>
                      <td className="py-2.5 px-3">{s.buyer_or_market}</td>
                      <td className="py-2.5 px-3">{s.quantity_kg} kg</td>
                      <td className="py-2.5 px-3">₹{s.price_per_kg_inr}/kg</td>
                      <td className="py-2.5 px-3 text-[#64748B]">₹{costs.toFixed(0)}</td>
                      <td className="py-2.5 px-3 font-bold text-[#1B9A46]">₹{s.net_received_inr}</td>
                      <td className="py-2.5 px-3 text-[#64748B]">{new Date(s.sold_at).toLocaleString()}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
