import React from 'react';
import type { SourceBadgeType } from '../lib/types';

const STYLES: Record<SourceBadgeType, string> = {
  LIVE: 'bg-emerald-100 text-emerald-900 border-emerald-400',
  MANUAL: 'bg-sky-100 text-sky-900 border-sky-400',
  SAMPLE: 'bg-amber-100 text-amber-950 border-amber-400',
  ESTIMATE: 'bg-purple-100 text-purple-900 border-purple-400',
  SIMULATED: 'bg-orange-100 text-orange-950 border-orange-500'
};

export const SourceBadge: React.FC<{ source: SourceBadgeType | string; className?: string }> = ({
  source,
  className = ''
}) => {
  const key = (source as SourceBadgeType) in STYLES ? (source as SourceBadgeType) : 'SAMPLE';
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-bold tracking-wide uppercase rounded-full border ${STYLES[key]} ${className}`}
    >
      {key === 'LIVE' && <span className="w-1.5 h-1.5 rounded-full bg-emerald-600 animate-pulse" />}
      {source}
    </span>
  );
};
