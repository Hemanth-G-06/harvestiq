import React, { useEffect, useState } from 'react';
import { Sparkles, HelpCircle, Calculator, ArrowRight, RefreshCw, History } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import { CategoryBadge, RiskChip } from '../components/RiskChip';
import type { OptimizerRecommendation } from '../lib/types';

export const HarvestOptimizerPage: React.FC<{
  onOpenBatch: (batchId: string) => void;
}> = ({ onOpenBatch }) => {
  const [data, setData] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [whyOpen, setWhyOpen] = useState<Record<string, boolean>>({});
  const [calcOpen, setCalcOpen] = useState<Record<string, boolean>>({});
  const [showHistory, setShowHistory] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const [recRes, histRes] = await Promise.all([
        apiFetch('/harvest-optimizer/recommendations?save=true'),
        apiFetch('/harvest-optimizer/history?limit=15')
      ]);
      setData(recRes);
      setHistory(histRes.history || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (loading && !data) {
    return <div className="p-8 text-center text-sm text-[#64748B]">Checking the best selling plan for your harvest...</div>;
  }

  const summary = data?.summary || {};
  const recs: OptimizerRecommendation[] = data?.recommendations || [];

  return (
    <div className="space-y-6">
      {/* Summary Highlight */}
      <div className="rounded-2xl bg-[#1B9A46] text-white p-6 shadow-md space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-100">
            <Sparkles className="w-4 h-4" /> HarvestOptimizer — Best Plan to Sell Your Harvest
          </span>
          <div className="flex items-center gap-2">
            <SourceBadge source="ESTIMATE" />
            <button onClick={load} className="px-3 py-1.5 rounded-xl bg-white/15 hover:bg-white/25 text-xs font-semibold flex items-center gap-1">
              <RefreshCw className="w-3.5 h-3.5" /> Update Plan
            </button>
          </div>
        </div>
        <h2 className="text-2xl font-bold">{summary.headline}</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm pt-1">
          <div className="bg-white/15 rounded-xl p-3">
            <div className="text-xs text-emerald-100">Best Possible Profit</div>
            <div className="text-xl font-bold">₹{(summary.optimized_total_net_inr || 0).toFixed(0)}</div>
          </div>
          <div className="bg-white/15 rounded-xl p-3">
            <div className="text-xs text-emerald-100">If Sold at Nearest Mandi ({summary.baseline_nearest_market_name || 'N/A'})</div>
            <div className="text-xl font-bold">₹{(summary.baseline_total_net_inr || 0).toFixed(0)}</div>
          </div>
          <div className="bg-white/25 rounded-xl p-3 border border-white/30">
            <div className="text-xs font-semibold">Extra Money You Can Earn</div>
            <div className="text-xl font-bold">+₹{(summary.extra_vs_baseline_inr || 0).toFixed(0)}</div>
          </div>
        </div>
      </div>

      {/* Weights Transparency Strip */}
      <div className="p-3.5 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] text-xs text-[#14291D] flex flex-wrap items-center justify-between gap-2">
        <span>
          <b>How Advice Is Ranked:</b> Freshness Urgency {data?.weights?.urgency_weight} · Profit {data?.weights?.net_return_weight} · Buyer Need {data?.weights?.demand_fit_weight} ({data?.rule_source})
        </span>
        <button
          onClick={() => setShowHistory((v) => !v)}
          className="font-semibold text-[#1B9A46] flex items-center gap-1 hover:underline"
        >
          <History className="w-3.5 h-3.5" /> {showHistory ? 'Hide Past Advice' : `Past Advice (${history.length})`}
        </button>
      </div>

      {/* Ranked Recommendations */}
      {recs.length === 0 ? (
        <div className="bg-white rounded-2xl border border-dashed border-[#E5E7EB] p-10 text-center text-sm text-[#64748B]">
          No crop batches yet. Add a crop batch in HarvestVision first.
        </div>
      ) : (
        <div className="space-y-4">
          {recs.map((rec, idx) => (
            <div key={rec.rec_id} className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2.5 py-0.5 rounded-full bg-[#14291D] text-white text-xs font-bold">
                      #{idx + 1} · Priority {rec.total_score}
                    </span>
                    <CategoryBadge category={rec.category} />
                    <RiskChip risk={rec.risk_level} />
                    <SourceBadge source={rec.price_source} />
                    <SourceBadge source={rec.source} />
                  </div>
                  <button
                    onClick={() => onOpenBatch(rec.batch_id)}
                    className="text-lg font-bold text-[#14291D] hover:text-[#1B9A46] text-left"
                  >
                    {rec.batch_name} ({rec.batch_id})
                  </button>
                  <div className="text-xs text-[#64748B]">
                    {rec.remaining_weight_kg} kg · Grade {rec.grade} · {rec.days_left_range_label} left fresh ({rec.confidence} certainty) ·{' '}
                    <b>{rec.when_to_sell}</b>
                  </div>
                </div>

                <div className="text-right bg-[#F4F9F5] px-4 py-2.5 rounded-xl border border-[#E5E7EB]">
                  <div className="text-[11px] text-[#64748B]">Expected Profit</div>
                  <div className="text-xl font-bold text-[#1B9A46]">₹{rec.expected_net_inr.toFixed(0)}</div>
                  <div className="text-xs text-[#64748B]">₹{rec.expected_net_per_kg}/kg</div>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] text-sm font-semibold text-[#14291D] flex items-center gap-2">
                <ArrowRight className="w-4 h-4 text-[#1B9A46] shrink-0" />
                Best Place to Sell: {rec.best_market_or_buyer}
              </div>

              {/* Split-sale breakdown if applicable */}
              {rec.split_plan && rec.split_plan.length > 1 && (
                <div className="p-3 rounded-xl bg-sky-50/70 border border-sky-200 text-xs space-y-1.5">
                  <div className="font-bold text-sky-950">Suggested Way to Split This Lot:</div>
                  {rec.split_plan.map((sp: any, i: number) => (
                    <div key={i} className="flex justify-between text-sky-900">
                      <span>{sp.allocated_kg} kg → {sp.target_name} @ ₹{sp.selling_price_per_kg}/kg</span>
                      <b>Profit ₹{sp.expected_net_inr}</b>
                    </div>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  onClick={() => setWhyOpen((p) => ({ ...p, [rec.batch_id]: !p[rec.batch_id] }))}
                  className="px-3.5 py-2 rounded-xl border border-[#E5E7EB] hover:bg-[#F4F9F5] text-xs font-semibold text-[#14291D] flex items-center gap-1.5"
                >
                  <HelpCircle className="w-4 h-4 text-[#1B9A46]" /> {whyOpen[rec.batch_id] ? 'Hide Reason' : 'Why This Advice?'}
                </button>
                <button
                  onClick={() => setCalcOpen((p) => ({ ...p, [rec.batch_id]: !p[rec.batch_id] }))}
                  className="px-3.5 py-2 rounded-xl border border-[#E5E7EB] hover:bg-[#F4F9F5] text-xs font-semibold text-[#14291D] flex items-center gap-1.5"
                >
                  <Calculator className="w-4 h-4 text-[#1B9A46]" /> {calcOpen[rec.batch_id] ? 'Hide Math' : 'See How It Was Calculated'}
                </button>
              </div>

              {whyOpen[rec.batch_id] && (
                <div className="p-3.5 rounded-xl bg-stone-50 border border-[#E5E7EB] text-xs space-y-1">
                  <div className="font-bold text-[#14291D]">Why sell this lot here and now?</div>
                  {rec.why.map((line, i) => (
                    <div key={i}>• {line}</div>
                  ))}
                </div>
              )}

              {calcOpen[rec.batch_id] && (
                <div className="p-3.5 rounded-xl bg-stone-50 border border-[#E5E7EB] text-xs space-y-2">
                  <div className="font-bold text-[#14291D]">Step-by-Step Profit Calculation (Ref: {rec.rec_id})</div>
                  {rec.calculation.formula_steps.map((st, i) => (
                    <div key={i} className="font-mono text-[11px] text-[#14291D]">{st}</div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {showHistory && (
        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-2 text-xs">
          <h3 className="font-bold text-sm text-[#14291D]">Past Selling Advice</h3>
          {history.map((h) => (
            <div key={h.rec_id} className="p-2.5 rounded-lg bg-[#F4F9F5] border border-[#E5E7EB] flex justify-between gap-2">
              <span><b>{h.batch_id}</b> · {h.category} → {h.best_market_or_buyer}</span>
              <span>₹{h.expected_net_inr} · {new Date(h.created_at).toLocaleString()}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
