import React, { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import { BrainCircuit, TrendingDown, Award, CheckCircle2, Info } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import type { CrateBoardItem } from '../lib/types';

export const AnalyticsLearning: React.FC<{ board: CrateBoardItem[] }> = ({ board }) => {
  const [summary, setSummary] = useState<any>(null);
  const [crateId, setCrateId] = useState(board[0]?.crate_id || '');
  const [actionTaken, setActionTaken] = useState('Followed recommendation: sold at Mysuru APMC');
  const [actualDays, setActualDays] = useState('3.5');
  const [spoilPct, setSpoilPct] = useState('4');
  const [priceKg, setPriceKg] = useState('25');

  const load = () => apiFetch('/analytics/summary', {}, 'analytics_summary').then(setSummary);
  useEffect(() => {
    load();
  }, []);

  const submitOutcome = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!crateId) return;
    await apiFetch('/outcomes', {
      method: 'POST',
      body: JSON.stringify({
        crate_id: crateId,
        farmer_action: actionTaken,
        actual_shelf_life_days: parseFloat(actualDays) || 3,
        actual_spoilage_pct: parseFloat(spoilPct) || 4,
        actual_price_per_kg: parseFloat(priceKg) || 24,
        actual_transport_inr: 130
      })
    });
    await load();
  };

  if (!summary) return <div className="p-8 text-center text-stone-500">Loading analytics...</div>;

  const insight = summary.loss_pattern_insight;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm">
          <div className="text-xs text-stone-500 font-bold">Total Revenue</div>
          <div className="text-2xl font-black text-leaf-700 mt-1">₹{summary.total_revenue_inr}</div>
          <div className="text-[11px] text-stone-500">{summary.total_sold_kg} kg sold</div>
        </div>
        <div className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm">
          <div className="text-xs text-stone-500 font-bold flex items-center gap-1">
            <TrendingDown className="w-3.5 h-3.5 text-red-600" /> Post-Harvest Loss
          </div>
          <div className="text-2xl font-black text-red-700 mt-1">{summary.loss_pct}%</div>
          <div className="text-[11px] text-stone-500">{summary.total_spoiled_kg} kg (₹{summary.total_loss_inr})</div>
        </div>
        <div className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm">
          <div className="text-xs text-stone-500 font-bold flex items-center gap-1">
            <Award className="w-3.5 h-3.5 text-amber-600" /> Best Market
          </div>
          <div className="text-sm font-black text-stone-900 mt-2">{summary.best_performing_market || 'Not enough sales yet'}</div>
        </div>
        <div className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm">
          <div className="text-xs text-stone-500 font-bold flex items-center justify-between">
            <span>Est. Money Saved</span>
            <SourceBadge source="ESTIMATE" />
          </div>
          <div className="text-2xl font-black text-leaf-700 mt-1">₹{summary.estimated_money_saved_inr}</div>
          <div className="text-[11px] text-stone-500">
            Prediction accuracy:{' '}
            {summary.prediction_accuracy_pct != null ? `${summary.prediction_accuracy_pct}%` : 'Pending outcomes'}
          </div>
        </div>
      </div>

      {/* Gated Learning Engine Insight */}
      <div
        className={`rounded-2xl border-2 p-4 flex items-start gap-3 ${
          insight.ready ? 'bg-leaf-50 border-leaf-500/40' : 'bg-amber-50 border-amber-300'
        }`}
      >
        <BrainCircuit className={`w-6 h-6 shrink-0 mt-0.5 ${insight.ready ? 'text-leaf-700' : 'text-amber-700'}`} />
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <h3 className="font-black text-sm text-stone-900">Loss Pattern Insight & Rule Learning</h3>
            <SourceBadge source="ESTIMATE" />
          </div>
          <p className="text-sm text-stone-800 font-medium">{insight.message}</p>
          <div className="text-xs text-stone-600 flex items-center gap-1">
            <Info className="w-3.5 h-3.5" /> {summary.calibration.message}
          </div>
        </div>
      </div>

      {/* Top Loss Causes + Record Outcome Form */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm">
          <h3 className="font-extrabold text-sm text-stone-900 mb-3">Top Loss Causes (kg spoiled)</h3>
          {(summary.top_loss_causes || []).length === 0 ? (
            <div className="h-44 flex items-center justify-center text-xs text-stone-500">No spoilage recorded yet.</div>
          ) : (
            <div className="h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={summary.top_loss_causes}>
                  <XAxis dataKey="cause" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="spoiled_kg" fill="#e03e2d" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <form onSubmit={submitOutcome} className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm space-y-3">
          <h3 className="font-extrabold text-sm text-stone-900 flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4 text-leaf-600" /> Record Real Outcome (Trains Learning Engine)
          </h3>
          <select value={crateId} onChange={(e) => setCrateId(e.target.value)} className="w-full p-2.5 rounded-xl border text-sm">
            {board.map((c) => (
              <option key={c.crate_id} value={c.crate_id}>{c.label}</option>
            ))}
          </select>
          <input value={actionTaken} onChange={(e) => setActionTaken(e.target.value)} className="w-full p-2.5 rounded-xl border text-sm" placeholder="What action did you take?" />
          <div className="grid grid-cols-3 gap-2 text-xs">
            <div>
              <label className="font-bold text-stone-600">Actual Days</label>
              <input type="number" step="0.5" value={actualDays} onChange={(e) => setActualDays(e.target.value)} className="w-full p-2 rounded-xl border mt-1" />
            </div>
            <div>
              <label className="font-bold text-stone-600">Spoilage %</label>
              <input type="number" step="0.5" value={spoilPct} onChange={(e) => setSpoilPct(e.target.value)} className="w-full p-2 rounded-xl border mt-1" />
            </div>
            <div>
              <label className="font-bold text-stone-600">Price ₹/kg</label>
              <input type="number" step="0.5" value={priceKg} onChange={(e) => setPriceKg(e.target.value)} className="w-full p-2 rounded-xl border mt-1" />
            </div>
          </div>
          <button type="submit" className="w-full py-3 rounded-xl bg-tomato-600 text-white font-extrabold text-sm tap-target">
            Save Outcome ({insight.outcomes_recorded}/{insight.outcomes_required} for insight)
          </button>
        </form>
      </div>
    </div>
  );
};
