import React, { useEffect, useState } from 'react';
import { Truck, Sparkles, ArrowRight } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import { CategoryBadge } from '../components/RiskChip';

export const SplitSalePlan: React.FC = () => {
  const [planData, setPlanData] = useState<any>(null);

  useEffect(() => {
    apiFetch('/plan/split-sale', {}, 'split_sale_plan').then(setPlanData);
  }, []);

  if (!planData) return <div className="p-8 text-center text-stone-500">Optimizing multi-crate trips...</div>;

  return (
    <div className="space-y-5">
      <div className="bg-gradient-to-r from-leaf-600 to-leaf-700 text-white rounded-3xl p-5 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-leaf-100">
            <Sparkles className="w-4 h-4" /> Dynamic Split-Sale Intelligence
          </div>
          <div className="flex gap-1.5">
            <SourceBadge source={planData.price_source} />
            <SourceBadge source={planData.calculation_source} />
          </div>
        </div>
        <h2 className="text-2xl font-black mt-2">{planData.summary_headline}</h2>
        <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm">
          <div className="bg-white/15 rounded-2xl p-3">
            <div className="text-xs text-leaf-100">Combined Optimized Net</div>
            <div className="text-xl font-black">₹{planData.combined_net_return_inr?.toFixed(0)}</div>
          </div>
          <div className="bg-white/15 rounded-2xl p-3">
            <div className="text-xs text-leaf-100">Baseline ({planData.baseline_nearest_market_name})</div>
            <div className="text-xl font-black">₹{planData.baseline_nearest_market_inr?.toFixed(0)}</div>
          </div>
          <div className="bg-white/25 rounded-2xl p-3 border border-white/30">
            <div className="text-xs text-white font-bold">Extra Money You Keep</div>
            <div className="text-xl font-black">+₹{planData.extra_earned_inr?.toFixed(0)}</div>
          </div>
        </div>
      </div>

      <div className="space-y-3">
        {(planData.plan || []).map((row: any) => (
          <div
            key={row.crate_id}
            className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3"
          >
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CategoryBadge category={row.category} />
                <span className="font-black text-stone-900 text-base">{row.crate_label}</span>
                <span className="text-xs text-stone-500">
                  {row.weight_kg} kg · Grade {row.grade} · {row.shelf_life_label}
                </span>
              </div>
              <div className="text-sm font-bold text-tomato-700 flex items-center gap-1.5">
                <ArrowRight className="w-4 h-4 shrink-0" /> {row.instruction}
              </div>
            </div>
            <div className="flex items-center gap-4 shrink-0 bg-stone-50 px-3.5 py-2.5 rounded-xl border border-stone-200">
              <div className="text-xs text-stone-600">
                <div className="flex items-center gap-1">
                  <Truck className="w-3.5 h-3.5" /> {row.shared_trip_crates > 1 ? `Shared (${row.shared_trip_crates})` : 'Solo'}
                </div>
                <div>Transport ₹{row.transport_share_inr}</div>
              </div>
              <div className="text-right">
                <div className="text-xs text-stone-500">Expected Net</div>
                <div className="text-lg font-black text-leaf-700">₹{row.expected_net_return_inr.toFixed(0)}</div>
              </div>
            </div>
          </div>
        ))}
      </div>

      <p className="text-xs text-stone-500">{planData.algorithm_note}</p>
    </div>
  );
};
