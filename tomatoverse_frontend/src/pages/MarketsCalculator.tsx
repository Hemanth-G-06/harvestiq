import React, { useEffect, useState } from 'react';
import { AlertTriangle, TrendingUp, Truck } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import { WaterfallChart } from '../components/WaterfallChart';
import type { CrateBoardItem, MarketNetReturn } from '../lib/types';

export const MarketsCalculator: React.FC<{ board: CrateBoardItem[] }> = ({ board }) => {
  const [selectedCrateId, setSelectedCrateId] = useState<string>('');
  const [weightKg, setWeightKg] = useState('25');
  const [grade, setGrade] = useState<'A' | 'B' | 'C'>('B');
  const [risk, setRisk] = useState<'Low' | 'Medium' | 'High'>('Medium');
  const [sharedCrates, setSharedCrates] = useState('1');
  const [result, setResult] = useState<any>(null);
  const [activeWaterfall, setActiveWaterfall] = useState<MarketNetReturn | null>(null);

  const calculate = async () => {
    const res = await apiFetch('/markets/net-return', {
      method: 'POST',
      body: JSON.stringify({
        crate_id: selectedCrateId || null,
        weight_kg: parseFloat(weightKg) || 25,
        grade,
        risk,
        shared_crates_in_trip: parseInt(sharedCrates, 10) || 1
      })
    });
    setResult(res);
    setActiveWaterfall(res.best_market || res.ranked_markets?.[0] || null);
  };

  useEffect(() => {
    calculate();
  }, [selectedCrateId, weightKg, grade, risk, sharedCrates]);

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-black text-stone-900 flex items-center gap-2">
              <TrendingUp className="w-5 h-5 text-leaf-600" /> Multi-Market Net Profit Calculator
            </h2>
            <p className="text-xs text-stone-600">
              Net Return = Market Price − Transport − Commission − Quality Discount (Agmarknet live adapter: planned stub)
            </p>
          </div>
          <SourceBadge source="SAMPLE" />
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <div>
            <label className="font-bold text-stone-700">Pick Crate (optional)</label>
            <select
              value={selectedCrateId}
              onChange={(e) => {
                const cid = e.target.value;
                setSelectedCrateId(cid);
                const found = board.find((b) => b.crate_id === cid);
                if (found) {
                  setWeightKg(String(found.weight_kg));
                  setGrade(found.estimated_grade);
                  setRisk(found.risk);
                }
              }}
              className="mt-1 w-full p-2.5 rounded-xl border border-stone-300"
            >
              <option value="">Custom Load</option>
              {board.map((b) => (
                <option key={b.crate_id} value={b.crate_id}>
                  {b.label} ({b.weight_kg}kg)
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="font-bold text-stone-700">Weight (kg)</label>
            <input
              type="number"
              value={weightKg}
              disabled={Boolean(selectedCrateId)}
              onChange={(e) => setWeightKg(e.target.value)}
              className="mt-1 w-full p-2.5 rounded-xl border border-stone-300 disabled:bg-stone-100"
            />
          </div>

          <div>
            <label className="font-bold text-stone-700">Grade</label>
            <select
              value={grade}
              disabled={Boolean(selectedCrateId)}
              onChange={(e) => setGrade(e.target.value as any)}
              className="mt-1 w-full p-2.5 rounded-xl border border-stone-300 disabled:bg-stone-100"
            >
              <option value="A">Grade A (Firm)</option>
              <option value="B">Grade B (Standard)</option>
              <option value="C">Grade C (Soft/Mixed)</option>
            </select>
          </div>

          <div>
            <label className="font-bold text-stone-700">Spoilage Risk</label>
            <select
              value={risk}
              disabled={Boolean(selectedCrateId)}
              onChange={(e) => setRisk(e.target.value as any)}
              className="mt-1 w-full p-2.5 rounded-xl border border-stone-300 disabled:bg-stone-100"
            >
              <option value="Low">Low (0% disc.)</option>
              <option value="Medium">Medium (5% disc.)</option>
              <option value="High">High (14%+ disc.)</option>
            </select>
          </div>

          <div>
            <label className="font-bold text-stone-700 flex items-center gap-1">
              <Truck className="w-3.5 h-3.5" /> Crates in Truck
            </label>
            <input
              type="number"
              min="1"
              max="20"
              value={sharedCrates}
              onChange={(e) => setSharedCrates(e.target.value)}
              className="mt-1 w-full p-2.5 rounded-xl border border-stone-300"
            />
          </div>
        </div>
      </div>

      {/* Warning when highest sticker price is NOT best net profit */}
      {result?.highest_price_not_best_net && (
        <div className="bg-amber-50 border-2 border-amber-400 rounded-2xl p-4 flex items-start gap-3">
          <AlertTriangle className="w-6 h-6 text-amber-700 shrink-0 mt-0.5" />
          <div>
            <div className="font-extrabold text-amber-950 text-sm">
              Highest Market Price ≠ Highest Profit in Your Hand!
            </div>
            <p className="text-xs text-amber-900 mt-0.5">{result.highest_price_warning}</p>
          </div>
        </div>
      )}

      {/* Ranked Markets Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {(result?.ranked_markets || []).map((m: MarketNetReturn, idx: number) => {
          const isBest = idx === 0;
          const isSelected = activeWaterfall?.market_id === m.market_id;
          return (
            <button
              key={m.market_id}
              onClick={() => setActiveWaterfall(m)}
              className={`text-left p-4 rounded-2xl border-2 transition ${
                isSelected
                  ? 'border-tomato-600 bg-tomato-50/40 shadow-md'
                  : isBest
                  ? 'border-leaf-500 bg-white'
                  : 'border-stone-200 bg-white hover:border-stone-300'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-extrabold text-stone-500">
                  #{idx + 1} · {m.distance_km} km
                </span>
                {isBest && (
                  <span className="px-2 py-0.5 rounded-full bg-leaf-600 text-white text-[10px] font-extrabold">
                    BEST NET
                  </span>
                )}
              </div>
              <div className="font-black text-stone-900 text-base mt-1">{m.market_name}</div>
              <div className="mt-2 flex items-baseline justify-between">
                <div>
                  <span className={`text-2xl font-black ${m.net_return_total_inr >= 0 ? 'text-leaf-700' : 'text-red-700'}`}>
                    ₹{m.net_return_total_inr.toFixed(0)}
                  </span>
                  <span className="text-xs text-stone-500 ml-1">net total</span>
                </div>
                <div className="text-xs font-bold text-stone-700">₹{m.net_return_per_kg}/kg net</div>
              </div>
              <div className="text-[11px] text-stone-500 mt-2">
                Gross ₹{m.gross_price_per_kg}/kg · Transport ₹{m.transport_total_inr} · Comm {m.commission_pct}%
              </div>
            </button>
          );
        })}
      </div>

      {activeWaterfall && <WaterfallChart market={activeWaterfall} />}
    </div>
  );
};
