import React, { useEffect, useState } from 'react';
import { LifeBuoy, PhoneCall, MessageSquare, MapPin, Clock, CheckSquare } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import type { CrateBoardItem, RescueBuyer } from '../lib/types';

export const RescueMode: React.FC<{
  board: CrateBoardItem[];
  initialCrateId?: string | null;
}> = ({ board, initialCrateId }) => {
  const defaultCrate =
    initialCrateId ||
    board.find((b) => b.rescue_recommended)?.crate_id ||
    board[0]?.crate_id ||
    '';
  const [crateId, setCrateId] = useState(defaultCrate);
  const [rescueData, setRescueData] = useState<any>(null);

  useEffect(() => {
    if (!crateId) return;
    apiFetch(`/rescue/${crateId}`, {}, `rescue_${crateId}`).then(setRescueData);
  }, [crateId]);

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-2xl border-2 border-red-300 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="p-2.5 rounded-xl bg-red-100 text-red-700">
            <LifeBuoy className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-lg font-black text-stone-900">Smart Rescue Mode</h2>
            <p className="text-xs text-stone-600">
              Urgent alternative buyers (hotels, pulp/ketchup processors, retailers, FPOs) to stop zero-value dumping.
            </p>
          </div>
        </div>

        <select
          value={crateId}
          onChange={(e) => setCrateId(e.target.value)}
          className="p-2.5 rounded-xl border border-stone-300 text-sm font-bold"
        >
          {board.map((b) => (
            <option key={b.crate_id} value={b.crate_id}>
              {b.label} ({b.risk} Risk)
            </option>
          ))}
        </select>
      </div>

      {rescueData && (
        <>
          {/* Rescue Plan Card */}
          <div className="bg-red-50 border-2 border-red-300 rounded-2xl p-4 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-black text-red-950 text-base">
                {rescueData.crate_label} · {rescueData.shelf_life_label} left ({rescueData.weight_kg} kg)
              </div>
              <SourceBadge source="ESTIMATE" />
            </div>
            <div className="text-xs font-bold text-red-800">{rescueData.trigger_reason}</div>
            <div className="bg-white rounded-xl p-3 border border-red-200 space-y-1.5">
              <div className="text-xs font-extrabold uppercase text-stone-700 flex items-center gap-1">
                <CheckSquare className="w-4 h-4 text-tomato-600" /> Recommended Rescue Plan
              </div>
              {rescueData.rescue_plan.map((step: string, i: number) => (
                <div key={i} className="text-sm text-stone-800 font-medium">
                  {step}
                </div>
              ))}
            </div>
          </div>

          {/* Ranked Sample Buyer Directory */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-black text-stone-900 text-base">Ranked Local Buyers (Urgency-Weighted)</h3>
              <SourceBadge source={rescueData.buyer_directory_source} />
            </div>

            {rescueData.ranked_buyers.map((b: RescueBuyer, idx: number) => (
              <div
                key={b.buyer_id}
                className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2 py-0.5 rounded-full bg-tomato-100 text-tomato-800 text-xs font-extrabold">
                      #{idx + 1} · Score {b.urgency_score}
                    </span>
                    <span className="text-xs font-bold text-stone-600">{b.category_label}</span>
                    <SourceBadge source={b.source} />
                  </div>
                  <h4 className="font-black text-stone-900 text-base">{b.name}</h4>
                  <div className="text-xs text-stone-600 flex flex-wrap gap-3">
                    <span className="flex items-center gap-1"><MapPin className="w-3.5 h-3.5" /> {b.district} ({b.distance_km} km)</span>
                    <span className="flex items-center gap-1"><Clock className="w-3.5 h-3.5" /> ~{b.travel_time_mins} mins</span>
                    <span>Accepts: Grade {b.accepted_qualities.join(', ')}</span>
                  </div>
                  <p className="text-xs text-stone-500">{b.notes}</p>
                </div>

                <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 shrink-0">
                  <div className="bg-stone-50 px-3.5 py-2 rounded-xl border border-stone-200 text-right">
                    <div className="text-[11px] text-stone-500">
                      ₹{b.price_band_min_inr}–{b.price_band_max_inr}/kg band
                    </div>
                    <div className="text-lg font-black text-leaf-700">~₹{b.estimated_net_total_inr.toFixed(0)} net</div>
                  </div>
                  <a
                    href={b.call_link}
                    className="px-4 py-3 rounded-xl bg-stone-900 hover:bg-black text-white font-bold text-xs flex items-center justify-center gap-1.5 tap-target"
                  >
                    <PhoneCall className="w-4 h-4" /> Call
                  </a>
                  <a
                    href={b.whatsapp_link}
                    target="_blank"
                    rel="noreferrer"
                    className="px-4 py-3 rounded-xl bg-leaf-600 hover:bg-leaf-700 text-white font-bold text-xs flex items-center justify-center gap-1.5 tap-target"
                  >
                    <MessageSquare className="w-4 h-4" /> WhatsApp
                  </a>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
};
