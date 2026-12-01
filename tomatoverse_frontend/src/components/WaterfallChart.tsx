import React from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, ReferenceLine } from 'recharts';
import type { MarketNetReturn } from '../lib/types';
import { SourceBadge } from './SourceBadge';

export const WaterfallChart: React.FC<{ market: MarketNetReturn }> = ({ market }) => {
  const steps = market.breakdown || market.waterfall || [];
  const data = steps.map((w) => ({
    name: w.step,
    amount: w.total_inr,
    perKg: w.per_kg,
    isFinal: w.step.includes('Net'),
    isPositive: w.total_inr >= 0
  }));

  return (
    <div className="bg-white rounded-2xl border border-[#E5E7EB] p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <h4 className="font-extrabold text-[#14291D] text-base">
            Your Profit Breakdown — {market.name || market.market_name}
          </h4>
          <p className="text-xs text-[#64748B]">
            {market.quantity_kg} kg (Grade {market.grade}) · {market.distance_km} km ·{' '}
            {market.target_type === 'buyer_offer' ? 'Buyer Offer' : 'Mandi'}
          </p>
        </div>
        <div className="flex gap-1.5">
          <SourceBadge source={market.price_source} />
          <SourceBadge source={market.calculation_source} />
        </div>
      </div>

      <div className="h-56 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 10, right: 12, left: 0, bottom: 8 }}>
            <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#44403c' }} />
            <YAxis tick={{ fontSize: 11, fill: '#44403c' }} />
            <ReferenceLine y={0} stroke="#a8a29e" />
            <Tooltip
              formatter={(value: any, _name: any, props: any) => [
                `₹${Number(value).toFixed(0)} (₹${props.payload.perKg}/kg)`,
                props.payload.name
              ]}
            />
            <Bar dataKey="amount" radius={[6, 6, 0, 0]}>
              {data.map((entry, i) => (
                <Cell
                  key={i}
                  fill={entry.isFinal ? '#1B9A46' : entry.isPositive ? '#0284c7' : '#e03e2d'}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-3 grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
        {steps.map((w) => (
          <div
            key={w.step}
            className={`p-2 rounded-xl border ${
              w.step.includes('Net')
                ? 'bg-[#F4F9F5] border-[#1B9A46]/40 font-bold'
                : 'bg-stone-50 border-[#E5E7EB]'
            }`}
          >
            <div className="text-[#64748B]">{w.step}</div>
            <div className={`text-sm font-extrabold ${w.total_inr < 0 ? 'text-red-700' : 'text-[#14291D]'}`}>
              {w.total_inr >= 0 ? `₹${w.total_inr.toFixed(0)}` : `-₹${Math.abs(w.total_inr).toFixed(0)}`}
            </div>
            <div className="text-[11px] text-[#64748B]">₹{w.per_kg}/kg</div>
          </div>
        ))}
      </div>
    </div>
  );
};
