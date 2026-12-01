import React from 'react';
import { AlertTriangle, CheckCircle2, Clock } from 'lucide-react';

export const CategoryBadge: React.FC<{ category: string; label?: string }> = ({ category, label }) => {
  const normalized = category.replace('_', ' ');
  if (normalized === 'SELL FIRST') {
    return (
      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-extrabold bg-red-600 text-white shadow-sm">
        <AlertTriangle className="w-3.5 h-3.5" />
        {label || 'SELL FIRST'}
      </span>
    );
  }
  if (normalized === 'SELL SOON') {
    return (
      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-extrabold bg-amber-500 text-stone-950 shadow-sm">
        <Clock className="w-3.5 h-3.5" />
        {label || 'SELL SOON'}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-extrabold bg-leaf-600 text-white shadow-sm">
      <CheckCircle2 className="w-3.5 h-3.5" />
      {label || 'HOLD'}
    </span>
  );
};

export const RiskChip: React.FC<{ risk: string }> = ({ risk }) => {
  const cls =
    risk === 'High'
      ? 'bg-red-50 text-red-800 border-red-300'
      : risk === 'Medium'
      ? 'bg-amber-50 text-amber-900 border-amber-300'
      : 'bg-leaf-50 text-leaf-700 border-leaf-500/40';
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-bold border ${cls}`}>
      {risk} Risk
    </span>
  );
};
