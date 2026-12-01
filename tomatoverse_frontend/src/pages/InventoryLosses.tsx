import React, { useEffect, useState } from 'react';
import { Download, PlusCircle, AlertOctagon, IndianRupee } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import type { CrateBoardItem } from '../lib/types';

export const InventoryLosses: React.FC<{
  board: CrateBoardItem[];
  onRefresh: () => void;
}> = ({ board, onRefresh }) => {
  const [data, setData] = useState<any>({ batches: [], sales: [], losses: [] });
  const [crateId, setCrateId] = useState(board[0]?.crate_id || '');
  const [soldKg, setSoldKg] = useState('20');
  const [priceKg, setPriceKg] = useState('25');
  const [market, setMarket] = useState('Mysuru APMC (Bandipalya)');
  const [lossKg, setLossKg] = useState('2');
  const [lossCause, setLossCause] = useState('Heat / over-ripening');

  const load = () => apiFetch('/batches', {}, 'inventory_batches').then(setData);
  useEffect(() => {
    load();
  }, []);

  const submitSale = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!crateId) return;
    await apiFetch('/sales', {
      method: 'POST',
      body: JSON.stringify({
        crate_id: crateId,
        market_or_buyer: market,
        sold_kg: parseFloat(soldKg) || 1,
        price_per_kg_inr: parseFloat(priceKg) || 20,
        transport_cost_inr: 120,
        commission_inr: 20
      })
    });
    await load();
    onRefresh();
  };

  const submitLoss = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!crateId) return;
    await apiFetch('/losses', {
      method: 'POST',
      body: JSON.stringify({
        crate_id: crateId,
        spoiled_kg: parseFloat(lossKg) || 1,
        cause: lossCause
      })
    });
    await load();
    onRefresh();
  };

  const downloadCsv = async () => {
    const csvText = await apiFetch<string>('/export/csv');
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'tomatoverse_inventory_losses.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-black text-stone-900">Smart Inventory & Loss Ledger</h2>
          <p className="text-xs text-stone-600">Track batches, sales, spoilage, audit trail & export CSV</p>
        </div>
        <button
          onClick={downloadCsv}
          className="px-4 py-2.5 rounded-xl bg-stone-900 hover:bg-black text-white font-bold text-xs flex items-center gap-1.5 tap-target"
        >
          <Download className="w-4 h-4" /> Export CSV
        </button>
      </div>

      {/* Harvest Batches */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {(data.batches || []).map((b: any) => (
          <div key={b.batch_id} className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm space-y-2">
            <div className="flex items-center justify-between">
              <div className="font-black text-stone-900">{b.name}</div>
              <SourceBadge source={b.source || 'MANUAL'} />
            </div>
            <div className="text-xs text-stone-500">
              Batch {b.batch_id} · Harvested {b.harvest_date} · {b.variety}
            </div>
            <div className="grid grid-cols-4 gap-2 text-xs pt-2 border-t border-stone-100">
              <div><div className="text-stone-500">Initial</div><b>{b.initial_kg} kg</b></div>
              <div><div className="text-stone-500">Sold</div><b className="text-leaf-700">{b.sold_kg} kg</b></div>
              <div><div className="text-stone-500">Spoiled</div><b className="text-red-700">{b.spoiled_kg} kg</b></div>
              <div><div className="text-stone-500">Net Rev</div><b>₹{b.revenue_inr}</b></div>
            </div>
          </div>
        ))}
      </div>

      {/* Quick Forms: Record Sale & Record Loss */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <form onSubmit={submitSale} className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm space-y-3">
          <h3 className="font-extrabold text-sm text-leaf-700 flex items-center gap-1.5">
            <IndianRupee className="w-4 h-4" /> Record Crate Sale
          </h3>
          <select value={crateId} onChange={(e) => setCrateId(e.target.value)} className="w-full p-2.5 rounded-xl border text-sm">
            {board.map((c) => (
              <option key={c.crate_id} value={c.crate_id}>{c.label} ({c.weight_kg} kg)</option>
            ))}
          </select>
          <input value={market} onChange={(e) => setMarket(e.target.value)} className="w-full p-2.5 rounded-xl border text-sm" placeholder="Market or Buyer" />
          <div className="grid grid-cols-2 gap-2">
            <input type="number" step="0.5" value={soldKg} onChange={(e) => setSoldKg(e.target.value)} className="p-2.5 rounded-xl border text-sm" placeholder="Sold kg" />
            <input type="number" step="0.5" value={priceKg} onChange={(e) => setPriceKg(e.target.value)} className="p-2.5 rounded-xl border text-sm" placeholder="₹ / kg" />
          </div>
          <button type="submit" className="w-full py-3 rounded-xl bg-leaf-600 text-white font-bold text-sm tap-target flex items-center justify-center gap-1">
            <PlusCircle className="w-4 h-4" /> Save Sale
          </button>
        </form>

        <form onSubmit={submitLoss} className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm space-y-3">
          <h3 className="font-extrabold text-sm text-red-700 flex items-center gap-1.5">
            <AlertOctagon className="w-4 h-4" /> Record Spoilage / Loss
          </h3>
          <select value={crateId} onChange={(e) => setCrateId(e.target.value)} className="w-full p-2.5 rounded-xl border text-sm">
            {board.map((c) => (
              <option key={c.crate_id} value={c.crate_id}>{c.label} ({c.weight_kg} kg)</option>
            ))}
          </select>
          <input type="number" step="0.5" value={lossKg} onChange={(e) => setLossKg(e.target.value)} className="w-full p-2.5 rounded-xl border text-sm" placeholder="Spoiled kg" />
          <input value={lossCause} onChange={(e) => setLossCause(e.target.value)} className="w-full p-2.5 rounded-xl border text-sm" placeholder="Cause (e.g. bruising, heat)" />
          <button type="submit" className="w-full py-3 rounded-xl bg-red-600 text-white font-bold text-sm tap-target">
            Save Loss Record
          </button>
        </form>
      </div>

      {/* History Tables */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm">
          <h4 className="font-extrabold text-sm text-stone-900 mb-2">Recent Sales ({data.sales?.length || 0})</h4>
          <div className="space-y-2 text-xs">
            {(data.sales || []).map((s: any) => (
              <div key={s.sale_id} className="p-2.5 rounded-xl bg-stone-50 border border-stone-200 flex justify-between">
                <div>
                  <div className="font-bold">{s.market_or_buyer}</div>
                  <div className="text-stone-500">{s.crate_id} · {s.sold_kg} kg @ ₹{s.price_per_kg_inr}/kg</div>
                </div>
                <div className="font-black text-leaf-700">₹{s.net_received_inr}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm">
          <h4 className="font-extrabold text-sm text-stone-900 mb-2">Spoilage Audit Log ({data.losses?.length || 0})</h4>
          <div className="space-y-2 text-xs">
            {(data.losses || []).map((l: any) => (
              <div key={l.loss_id} className="p-2.5 rounded-xl bg-red-50/50 border border-red-200 flex justify-between">
                <div>
                  <div className="font-bold text-red-900">{l.cause}</div>
                  <div className="text-stone-600">{l.crate_id} · {l.spoiled_kg} kg spoiled</div>
                </div>
                <div className="font-black text-red-700">-₹{l.estimated_loss_inr}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
