import React from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, ReferenceLine } from 'recharts';
import type { MarketNetReturn } from '../lib/types';
import { SourceBadge } from './SourceBadge';

export const WaterfallChart: React.FC<{ market: MarketNetReturn }> = ({ market }) => {
  const data = market.waterfall.map((w) => ({
    name: w.step,
    amount: w.total_inr,
    perKg: w.per_kg,
    isFinal: w.step === 'Net You Keep',
    isPositive: w.total_inr >= 0
  }));

  return (
    <div className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <h4 className="font-extrabold text-stone-900 text-base">
            Net-Return Breakdown — {market.market_name}
          </h4>
          <p className="text-xs text-stone-600">
            {market.weight_kg} kg (Grade {market.grade}) · {market.distance_km} km ·{' '}
            {market.shared_crates_in_trip > 1 ? `Shared among ${market.shared_crates_in_trip} crates` : 'Single-crate trip'}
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
                  fill={entry.isFinal ? '#1f8a4c' : entry.isPositive ? '#0284c7' : '#e03e2d'}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-3 grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
        {market.waterfall.map((w) => (
          <div
            key={w.step}
            className={`p-2 rounded-xl border ${
              w.step === 'Net You Keep' ? 'bg-leaf-50 border-leaf-500/40 font-bold' : 'bg-stone-50 border-stone-200'
            }`}
          >
            <div className="text-stone-600">{w.step}</div>
            <div className={`text-sm font-extrabold ${w.total_inr < 0 ? 'text-red-700' : 'text-stone-900'}`}>
              {w.total_inr >= 0 ? `₹${w.total_inr.toFixed(0)}` : `-₹${Math.abs(w.total_inr).toFixed(0)}`}
            </div>
            <div className="text-[11px] text-stone-500">₹{w.per_kg}/kg</div>
          </div>
        ))}
      </div>
    </div>
  );
};
