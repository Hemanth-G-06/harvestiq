import React, { useEffect, useState } from 'react';
import { Truck, Users, Download, Search, CheckCircle2, ArrowRight, IndianRupee } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import type { BatchRecord, UserProfile } from '../lib/types';

const NEXT_STATUS: Record<string, string | null> = {
  Requested: 'Confirmed',
  Confirmed: 'In Transit',
  'In Transit': 'Delivered',
  Delivered: null
};

export const SmartLogisticsPage: React.FC<{ user: UserProfile }> = ({ user }) => {
  const [batches, setBatches] = useState<BatchRecord[]>([]);
  const [options, setOptions] = useState<any[]>([]);
  const [requests, setRequests] = useState<any[]>([]);
  const [matches, setMatches] = useState<any[]>([]);
  const [assumptions, setAssumptions] = useState<any>(null);
  const [sales, setSales] = useState<any[]>([]);
  const [salesQuery, setSalesQuery] = useState('');

  // Transport Option form
  const [showAddVehicle, setShowAddVehicle] = useState(false);
  const [vType, setVType] = useState('');
  const [vCap, setVCap] = useState('800');
  const [vRate, setVRate] = useState('17');
  const [vLoad, setVLoad] = useState('100');
  const [vBase, setVBase] = useState('Mysuru');

  // Transport Request form
  const [rBatchId, setRBatchId] = useState('');
  const [rPickup, setRPickup] = useState(`${user.village}, ${user.district}`);
  const [rDest, setRDest] = useState('Mysuru APMC (Bandipalya)');
  const [rDist, setRDist] = useState('Mysuru');
  const [rQty, setRQty] = useState('50');
  const [rDistKm, setRDistKm] = useState('14');
  const [rVehicleId, setRVehicleId] = useState('');
  const [rDate, setRDate] = useState(new Date(Date.now() + 3600000 * 3).toISOString().slice(0, 16));
  const [rCostPreview, setRCostPreview] = useState<any>(null);

  // Completed Sale form
  const [sBatchId, setSBatchId] = useState('');
  const [sTarget, setSTarget] = useState('Mysuru APMC (Bandipalya)');
  const [sQty, setSQty] = useState('50');
  const [sPrice, setSPrice] = useState('25');
  const [sTrans, setSTrans] = useState('200');
  const [sComm, setSComm] = useState('50');

  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const loadAll = async () => {
    try {
      const [batRes, optRes, reqRes, matchRes, salRes] = await Promise.all([
        apiFetch('/harvest-vision/batches'),
        apiFetch('/smart-logistics/options'),
        apiFetch('/smart-logistics/requests'),
        apiFetch('/smart-logistics/shared-matches'),
        apiFetch(`/smart-logistics/sales${salesQuery ? `?q=${encodeURIComponent(salesQuery)}` : ''}`)
      ]);
      const activeBats = (batRes.batches || []).filter((b: BatchRecord) => b.remaining_weight_kg > 0);
      setBatches(activeBats);
      setOptions(optRes.options || []);
      setRequests(reqRes.requests || []);
      setMatches(matchRes.matches || []);
      setAssumptions(matchRes.assumptions || null);
      setSales(salRes.sales || []);
      if (!rBatchId && activeBats[0]) setRBatchId(activeBats[0].batch_id);
      if (!sBatchId && activeBats[0]) setSBatchId(activeBats[0].batch_id);
    } catch (e: any) {
      setErr(e.message || 'Failed to load SmartLogistics');
    }
  };

  useEffect(() => {
    loadAll();
  }, [salesQuery]);

  useEffect(() => {
    const km = parseFloat(rDistKm);
    if (!km || km <= 0) return;
    apiFetch(`/smart-logistics/cost-estimate?distance_km=${km}${rVehicleId ? `&vehicle_id=${rVehicleId}` : ''}`)
      .then((res) => setRCostPreview(res.estimate))
      .catch(() => {});
  }, [rDistKm, rVehicleId]);

  const submitVehicle = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    try {
      await apiFetch('/smart-logistics/options', {
        method: 'POST',
        body: JSON.stringify({
          vehicle_type: vType,
          capacity_kg: parseFloat(vCap) || 500,
          rate_per_km_inr: parseFloat(vRate) || 18,
          loading_charge_inr: parseFloat(vLoad) || 100,
          base_location: vBase
        })
      });
      setVType('');
      setShowAddVehicle(false);
      setMsg('Transport vehicle added (MANUAL).');
      await loadAll();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const submitRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    setMsg('');
    try {
      await apiFetch('/smart-logistics/requests', {
        method: 'POST',
        body: JSON.stringify({
          batch_id: rBatchId,
          pickup_location: rPickup,
          destination: rDest,
          destination_district: rDist,
          quantity_kg: parseFloat(rQty) || 25,
          required_datetime: rDate,
          estimated_distance_km: parseFloat(rDistKm) || 15,
          vehicle_id: rVehicleId || null
        })
      });
      setMsg('Transport request created (Status: Requested).');
      await loadAll();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const advanceStatus = async (reqId: string, nextStatus: string) => {
    setErr('');
    try {
      await apiFetch(`/smart-logistics/requests/${reqId}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status: nextStatus })
      });
      setMsg(`Delivery ${reqId} updated to "${nextStatus}".`);
      await loadAll();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const submitSale = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    setMsg('');
    try {
      const res = await apiFetch('/smart-logistics/sales', {
        method: 'POST',
        body: JSON.stringify({
          batch_id: sBatchId,
          buyer_or_market: sTarget,
          quantity_kg: parseFloat(sQty) || 1,
          price_per_kg_inr: parseFloat(sPrice) || 20,
          transport_cost_inr: parseFloat(sTrans) || 0,
          commission_inr: parseFloat(sComm) || 0
        })
      });
      setMsg(
        `Sale ${res.sale.sale_id} recorded! Batch ${res.batch.batch_id} remaining inventory updated to ${res.batch.remaining_weight_kg} kg.`
      );
      await loadAll();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const downloadCsv = async () => {
    const csvText = await apiFetch<string>('/smart-logistics/export/csv');
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'tomatoverse_logistics_sales.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-[#14291D]">SmartLogistics — Transport, Shared Deliveries & Completed Sales</h2>
          <p className="text-xs text-[#64748B]">
            User/admin transport options, shared route matching, Requested → Confirmed → In Transit → Delivered, and atomic batch inventory updates.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setShowAddVehicle((v) => !v)}
            className="px-3.5 py-2.5 rounded-xl border border-[#E5E7EB] bg-white text-[#14291D] font-semibold text-xs flex items-center gap-1.5 tap-target"
          >
            <Truck className="w-4 h-4 text-[#1B9A46]" /> Add Vehicle Option
          </button>
          <button
            onClick={downloadCsv}
            className="px-3.5 py-2.5 rounded-xl bg-[#14291D] text-white font-semibold text-xs flex items-center gap-1.5 tap-target"
          >
            <Download className="w-4 h-4" /> Export CSV
          </button>
        </div>
      </div>

      {err && <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs font-semibold text-red-700">{err}</div>}
      {msg && (
        <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#1B9A46]/40 text-xs font-semibold text-[#14291D] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-[#1B9A46]" /> {msg}
        </div>
      )}

      {/* Add Vehicle Option */}
      {showAddVehicle && (
        <form onSubmit={submitVehicle} className="bg-white rounded-2xl border border-[#E5E7EB] p-4 shadow-sm space-y-3 text-xs">
          <h3 className="font-bold text-sm text-[#14291D]">Add Transport Option (No Invented Vehicles)</h3>
          <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
            <input required value={vType} onChange={(e) => setVType(e.target.value)} placeholder="Vehicle type (e.g. Tata Ace)" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input type="number" required value={vCap} onChange={(e) => setVCap(e.target.value)} placeholder="Capacity (kg)" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input type="number" required value={vRate} onChange={(e) => setVRate(e.target.value)} placeholder="Rate ₹/km" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input type="number" required value={vLoad} onChange={(e) => setVLoad(e.target.value)} placeholder="Loading ₹" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input required value={vBase} onChange={(e) => setVBase(e.target.value)} placeholder="Base location" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
          </div>
          <button type="submit" className="px-4 py-2.5 rounded-xl bg-[#1B9A46] text-white font-semibold">Save Vehicle Option</button>
        </form>
      )}

      {/* Forms Grid: Transport Request & Completed Sale */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <form onSubmit={submitRequest} className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3 text-xs">
          <h3 className="font-bold text-base text-[#14291D] flex items-center gap-2">
            <Truck className="w-5 h-5 text-[#1B9A46]" /> New Transport Request
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <select value={rBatchId} onChange={(e) => setRBatchId(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB]">
              <option value="">Select Batch</option>
              {batches.map((b) => (
                <option key={b.batch_id} value={b.batch_id}>{b.batch_name} ({b.remaining_weight_kg} kg left)</option>
              ))}
            </select>
            <select value={rVehicleId} onChange={(e) => setRVehicleId(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB]">
              <option value="">Auto / Default Rate (₹{assumptions?.default_rate_per_km_inr || 18}/km)</option>
              {options.map((o) => (
                <option key={o.vehicle_id} value={o.vehicle_id}>{o.vehicle_type} ({o.capacity_kg}kg, ₹{o.rate_per_km_inr}/km)</option>
              ))}
            </select>
            <input required value={rPickup} onChange={(e) => setRPickup(e.target.value)} placeholder="Pickup location" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input required value={rDest} onChange={(e) => setRDest(e.target.value)} placeholder="Destination" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input type="number" step="0.5" required value={rQty} onChange={(e) => setRQty(e.target.value)} placeholder="Quantity (kg)" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input type="number" step="0.5" required value={rDistKm} onChange={(e) => setRDistKm(e.target.value)} placeholder="Distance (km)" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
          </div>
          <input type="datetime-local" value={rDate} onChange={(e) => setRDate(e.target.value)} className="w-full p-2.5 rounded-xl border border-[#E5E7EB]" />

          {rCostPreview && (
            <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] flex items-center justify-between">
              <span className="text-[#64748B]">
                Est: {rCostPreview.distance_km}km × ₹{rCostPreview.rate_per_km_inr} + Load ₹{rCostPreview.loading_charge_inr} + Other ₹{rCostPreview.other_charge_inr}
              </span>
              <b className="text-[#14291D] text-sm">₹{rCostPreview.total_estimated_cost_inr}</b>
            </div>
          )}

          <button type="submit" disabled={!rBatchId} className="w-full py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm tap-target">
            Create Transport Request
          </button>
        </form>

        {/* Record Completed Sale (Atomic Inventory Update) */}
        <form onSubmit={submitSale} className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3 text-xs">
          <h3 className="font-bold text-base text-[#14291D] flex items-center gap-2">
            <IndianRupee className="w-5 h-5 text-[#1B9A46]" /> Record Completed Sale (Updates Batch Inventory)
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <select value={sBatchId} onChange={(e) => setSBatchId(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB]">
              <option value="">Select Batch</option>
              {batches.map((b) => (
                <option key={b.batch_id} value={b.batch_id}>{b.batch_name} ({b.remaining_weight_kg} kg left)</option>
              ))}
            </select>
            <input required value={sTarget} onChange={(e) => setSTarget(e.target.value)} placeholder="Buyer or Mandi" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <div>
              <label className="font-semibold text-[#64748B]">Quantity Sold (kg)</label>
              <input type="number" step="0.5" required value={sQty} onChange={(e) => setSQty(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="font-semibold text-[#64748B]">Price (₹/kg)</label>
              <input type="number" step="0.5" required value={sPrice} onChange={(e) => setSPrice(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="font-semibold text-[#64748B]">Transport Cost (₹)</label>
              <input type="number" step="1" value={sTrans} onChange={(e) => setSTrans(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="font-semibold text-[#64748B]">Commission (₹)</label>
              <input type="number" step="1" value={sComm} onChange={(e) => setSComm(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]" />
            </div>
          </div>
          <button type="submit" disabled={!sBatchId} className="w-full py-3 rounded-xl bg-[#14291D] hover:bg-black text-white font-semibold text-sm tap-target">
            Complete Sale & Deduct Inventory
          </button>
        </form>
      </div>

      {/* Shared-Delivery Matches */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-base text-[#14291D] flex items-center gap-2">
            <Users className="w-5 h-5 text-[#1B9A46]" /> Shared-Delivery Route & Capacity Matches
          </h3>
          <SourceBadge source="ESTIMATE" />
        </div>
        {matches.length === 0 ? (
          <div className="text-xs text-[#64748B] p-4 rounded-xl border border-dashed border-[#E5E7EB] text-center">
            No compatible open requests to pool right now (requires ≥2 Requested trips on compatible route & overlapping time window).
          </div>
        ) : (
          <div className="space-y-3">
            {matches.map((m) => (
              <div key={m.match_key} className="p-4 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] text-xs space-y-2">
                <div className="flex flex-wrap justify-between gap-2">
                  <div className="font-bold text-sm text-[#14291D]">{m.route_corridor}</div>
                  <div className="text-[#64748B]">
                    Load: <b>{m.combined_quantity_kg} / {m.total_capacity_kg} kg</b> · Split: {m.cost_split_method}
                  </div>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                  {m.members.map((mem: any) => (
                    <div key={mem.request_id} className="p-3 rounded-lg bg-white border border-[#E5E7EB] flex justify-between">
                      <div>
                        <div className="font-bold text-[#14291D]">{mem.batch_id} ({mem.quantity_kg} kg)</div>
                        <div className="text-[#64748B]">{mem.pickup_location} → {mem.destination}</div>
                      </div>
                      <div className="text-right">
                        <div className="text-[#64748B] line-through">Solo ₹{mem.solo_cost_inr}</div>
                        <div className="font-bold text-[#1B9A46]">Shared ₹{mem.shared_cost_inr} (Save ₹{mem.savings_inr})</div>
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
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
        <h3 className="font-bold text-base text-[#14291D]">Transport Requests & Delivery Status Flow</h3>
        {requests.length === 0 ? (
          <div className="text-xs text-[#64748B]">No transport requests yet.</div>
        ) : (
          <div className="space-y-2.5 text-xs">
            {requests.map((r) => {
              const nxt = NEXT_STATUS[r.status];
              return (
                <div key={r.request_id} className="p-3.5 rounded-xl border border-[#E5E7EB] flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-[#14291D]">{r.request_id}</span>
                      <span className="px-2 py-0.5 rounded-full bg-[#F4F9F5] border border-[#E5E7EB] font-bold">{r.status}</span>
                      {r.is_sample && <SourceBadge source="SAMPLE" />}
                    </div>
                    <div className="text-[#64748B] mt-0.5">
                      {r.batch_id} ({r.quantity_kg} kg) · {r.pickup_location} → {r.destination} · Est. ₹{r.estimated_cost_inr}
                    </div>
                  </div>
                  {nxt && (
                    <button
                      onClick={() => advanceStatus(r.request_id, nxt)}
                      className="px-3.5 py-2 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold flex items-center gap-1 tap-target"
                    >
                      Mark "{nxt}" <ArrowRight className="w-3.5 h-3.5" />
                    </button>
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
          <h3 className="font-bold text-base text-[#14291D]">Completed Sales History</h3>
          <div className="flex items-center gap-2 border border-[#E5E7EB] rounded-xl px-3 py-1.5 text-xs">
            <Search className="w-3.5 h-3.5 text-[#64748B]" />
            <input
              value={salesQuery}
              onChange={(e) => setSalesQuery(e.target.value)}
              placeholder="Search sales by batch or buyer..."
              className="focus:outline-none"
            />
          </div>
        </div>
        {sales.length === 0 ? (
          <div className="text-xs text-[#64748B]">No completed sales recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-[#E5E7EB] text-[#64748B]">
                  <th className="py-2 px-3">Sale ID</th>
                  <th className="py-2 px-3">Batch</th>
                  <th className="py-2 px-3">Market / Buyer</th>
                  <th className="py-2 px-3">Qty</th>
                  <th className="py-2 px-3">Price</th>
                  <th className="py-2 px-3">Net Received</th>
                  <th className="py-2 px-3">Date</th>
                </tr>
              </thead>
              <tbody>
                {sales.map((s) => (
                  <tr key={s.sale_id} className="border-b border-[#E5E7EB]/60">
                    <td className="py-2.5 px-3 font-mono">{s.sale_id}</td>
                    <td className="py-2.5 px-3 font-semibold">{s.batch_id}</td>
                    <td className="py-2.5 px-3">{s.buyer_or_market}</td>
                    <td className="py-2.5 px-3">{s.quantity_kg} kg</td>
                    <td className="py-2.5 px-3">₹{s.price_per_kg_inr}/kg</td>
                    <td className="py-2.5 px-3 font-bold text-[#1B9A46]">₹{s.net_received_inr}</td>
                    <td className="py-2.5 px-3 text-[#64748B]">{new Date(s.sold_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
