import React, { useEffect, useState } from 'react';
import {
  Package,
  Scale,
  Thermometer,
  Bell,
  Sparkles,
  Truck,
  IndianRupee,
  ArrowRight,
  RefreshCw,
  AlertTriangle,
  CheckCircle2
} from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import { CategoryBadge, RiskChip } from '../components/RiskChip';
import type { LiveBridgePacket } from '../hooks/useLiveStream';
import type { UserProfile } from '../lib/types';

export type NavTab =
  | 'dashboard'
  | 'harvestvision'
  | 'freshguard'
  | 'mandiconnect'
  | 'harvestoptimizer'
  | 'smartlogistics'
  | 'settings';

export const DashboardPage: React.FC<{
  user: UserProfile;
  bridgePacket: LiveBridgePacket | null;
  onNavigate: (tab: NavTab) => void;
  onOpenBatch: (batchId: string) => void;
}> = ({ user, bridgePacket, onNavigate, onOpenBatch }) => {
  const [summary, setSummary] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch('/dashboard/summary', {}, 'dashboard_summary');
      setSummary(res);
    } catch (e: any) {
      setError(e.message || 'Could not load dashboard');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [bridgePacket?.timestamp]);

  if (loading && !summary) {
    return <div className="p-10 text-center text-sm text-[#64748B]">Loading TOMATOVERSE Dashboard...</div>;
  }

  if (error && !summary) {
    return (
      <div className="p-6 rounded-2xl bg-red-50 border border-red-200 text-sm text-red-800 flex items-center justify-between">
        <span>{error}</span>
        <button onClick={load} className="px-4 py-2 rounded-xl bg-red-600 text-white font-semibold text-xs">
          Retry
        </button>
      </div>
    );
  }

  const sensor = summary?.sensor_summary || {};
  const liveTemp = bridgePacket?.temperature ?? sensor.temperature_c ?? null;
  const liveHum = bridgePacket?.humidity ?? sensor.humidity_pct ?? null;
  const sensorSource = bridgePacket ? 'LIVE' : sensor.source || 'OFFLINE';
  const topRec = summary?.top_recommendation;

  return (
    <div className="space-y-6">
      {/* 1. Primary Highlight Card */}
      <section className="rounded-2xl bg-[#1B9A46] text-white p-6 sm:p-7 shadow-md">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div className="space-y-2 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-100">
              <span>5-Module Intelligence Summary · {user.village}, {user.district}</span>
              {summary?.test_mode_enabled && (
                <span className="px-2 py-0.5 rounded-full bg-amber-400 text-[#14291D] font-extrabold text-[10px]">
                  TEST MODE ACTIVE (SAMPLE)
                </span>
              )}
            </div>
            <div className="text-2xl sm:text-3xl font-bold tracking-tight leading-snug">
              {topRec
                ? `${topRec.category}: "${topRec.batch_name}" (${topRec.days_left_range_label} left)`
                : 'Register Your First Tomato Batch in HarvestVision'}
            </div>
            <p className="text-sm text-emerald-50">
              {topRec
                ? `Best option: ${topRec.best_market_or_buyer} · Est. net ₹${topRec.expected_net_inr?.toFixed(0)} (₹${topRec.expected_net_per_kg}/kg). ${summary?.optimizer_headline || ''}`
                : 'Connect HarvestVision batches, FreshGuard ESP32 telemetry, MandiConnect prices, HarvestOptimizer, and SmartLogistics.'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              onClick={() => onNavigate('harvestvision')}
              className="px-4 py-3 rounded-xl bg-white text-[#14291D] hover:bg-[#F4F9F5] font-semibold text-sm shadow-sm flex items-center gap-1.5 tap-target"
            >
              HarvestVision <ArrowRight className="w-4 h-4 text-[#1B9A46]" />
            </button>
            <button
              onClick={load}
              className="px-4 py-3 rounded-xl bg-[#14291D] hover:bg-black text-white font-semibold text-sm flex items-center gap-1.5 tap-target"
            >
              <RefreshCw className="w-4 h-4" /> Refresh
            </button>
          </div>
        </div>
      </section>

      {/* 2. KPI Summary Cards Across All 5 Modules */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <button
          onClick={() => onNavigate('harvestvision')}
          className="text-left bg-white rounded-2xl border border-[#E5E7EB] hover:border-[#1B9A46] p-5 shadow-sm transition"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Package className="w-4 h-4 text-[#1B9A46]" /> Active Batches
            </span>
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">
            {summary?.active_batches_count ?? 0}
          </div>
          <div className="text-xs text-[#64748B] mt-1 flex items-center gap-1">
            <Scale className="w-3.5 h-3.5 text-[#1B9A46]" /> {summary?.remaining_kg_total ?? 0} kg remaining
          </div>
        </button>

        <button
          onClick={() => onNavigate('freshguard')}
          className="text-left bg-white rounded-2xl border border-[#E5E7EB] hover:border-[#1B9A46] p-5 shadow-sm transition"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Thermometer className="w-4 h-4 text-[#1B9A46]" /> Live Storage
            </span>
            <SourceBadge source={sensorSource === 'OFFLINE' ? 'MANUAL' : sensorSource} />
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">
            {liveTemp != null ? `${liveTemp}°C` : 'Offline'}
            {liveHum != null && (
              <span className="text-base font-semibold text-[#64748B] ml-2">{liveHum}% RH</span>
            )}
          </div>
          <div className="text-xs text-[#64748B] mt-1 truncate">{sensor.status_message}</div>
        </button>

        <button
          onClick={() => onNavigate('freshguard')}
          className="text-left bg-white rounded-2xl border border-[#E5E7EB] hover:border-[#1B9A46] p-5 shadow-sm transition"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Bell className="w-4 h-4 text-red-600" /> Open Alerts
            </span>
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">
            {summary?.open_alerts_count ?? 0}
          </div>
          <div className="text-xs text-[#64748B] mt-1">
            {summary?.open_alerts_count > 0 ? 'Action required in FreshGuard' : 'All storage alerts clear'}
          </div>
        </button>

        <button
          onClick={() => onNavigate('smartlogistics')}
          className="text-left bg-white rounded-2xl border border-[#E5E7EB] hover:border-[#1B9A46] p-5 shadow-sm transition"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Truck className="w-4 h-4 text-[#1B9A46]" /> Logistics & Sales
            </span>
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">
            {summary?.pending_deliveries_count ?? 0} pending
          </div>
          <div className="text-xs text-[#64748B] mt-1">
            {summary?.recent_sales_count ?? 0} completed sale(s)
          </div>
        </button>
      </section>

      {/* 3. Module Flow Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Top Recommendation & Alerts (7 cols) */}
        <div className="lg:col-span-7 space-y-4">
          <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[#14291D] flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-[#1B9A46]" /> Top HarvestOptimizer Recommendation
              </h2>
              <button
                onClick={() => onNavigate('harvestoptimizer')}
                className="text-xs font-bold text-[#1B9A46] hover:underline"
              >
                Open Optimizer →
              </button>
            </div>

            {topRec ? (
              <div className="p-4 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <CategoryBadge category={topRec.category} />
                    <RiskChip risk={topRec.risk_level} />
                  </div>
                  <div className="flex gap-1.5">
                    <SourceBadge source={topRec.price_source} />
                    <SourceBadge source={topRec.source} />
                  </div>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <button
                      onClick={() => onOpenBatch(topRec.batch_id)}
                      className="font-bold text-[#14291D] hover:text-[#1B9A46] text-base"
                    >
                      {topRec.batch_name} ({topRec.batch_id})
                    </button>
                    <div className="text-xs text-[#64748B]">
                      {topRec.remaining_weight_kg} kg · Grade {topRec.grade} · {topRec.when_to_sell}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-lg font-extrabold text-[#1B9A46]">₹{topRec.expected_net_inr?.toFixed(0)}</div>
                    <div className="text-xs text-[#64748B]">₹{topRec.expected_net_per_kg}/kg net</div>
                  </div>
                </div>
                <ul className="text-xs text-[#14291D] space-y-1 pt-1 border-t border-[#E5E7EB]">
                  {(topRec.why || []).slice(0, 2).map((w: string, i: number) => (
                    <li key={i}>• {w}</li>
                  ))}
                </ul>
              </div>
            ) : (
              <div className="p-6 text-center text-xs text-[#64748B] border border-dashed border-[#E5E7EB] rounded-xl">
                No active batches yet. Register a batch in HarvestVision to generate recommendations.
              </div>
            )}
          </div>

          <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[#14291D] flex items-center gap-2">
                <AlertTriangle className="w-5 h-5 text-amber-600" /> Open FreshGuard Alerts
              </h2>
              <button
                onClick={() => onNavigate('freshguard')}
                className="text-xs font-bold text-[#1B9A46] hover:underline"
              >
                Manage in FreshGuard →
              </button>
            </div>

            {(summary?.open_alerts || []).length === 0 ? (
              <div className="p-4 rounded-xl bg-[#F4F9F5] text-xs text-[#14291D] flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-[#1B9A46]" /> No open alerts.
              </div>
            ) : (
              <div className="space-y-2">
                {summary.open_alerts.map((al: any) => (
                  <div key={al.alert_id} className="p-3 rounded-xl border border-amber-200 bg-amber-50 text-xs flex items-start justify-between gap-2">
                    <div>
                      <div className="font-bold text-[#14291D]">
                        {al.alert_type.replace(/_/g, ' ').toUpperCase()} · {al.batch_id || al.device_id}
                      </div>
                      <div className="text-[#64748B] mt-0.5">{al.message}</div>
                    </div>
                    <SourceBadge source={al.source} />
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Pending Deliveries & Recent Sales (5 cols) */}
        <div className="lg:col-span-5 space-y-4">
          <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[#14291D] flex items-center gap-2">
                <Truck className="w-5 h-5 text-[#1B9A46]" /> Pending Deliveries
              </h2>
              <button
                onClick={() => onNavigate('smartlogistics')}
                className="text-xs font-bold text-[#1B9A46] hover:underline"
              >
                SmartLogistics →
              </button>
            </div>
            {(summary?.pending_deliveries || []).length === 0 ? (
              <div className="text-xs text-[#64748B] p-4 rounded-xl border border-dashed border-[#E5E7EB] text-center">
                No pending transport requests.
              </div>
            ) : (
              <div className="space-y-2">
                {summary.pending_deliveries.slice(0, 4).map((d: any) => (
                  <div key={d.request_id} className="p-3 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] text-xs flex items-center justify-between gap-2">
                    <div>
                      <div className="font-bold text-[#14291D]">{d.batch_id} → {d.destination}</div>
                      <div className="text-[#64748B]">{d.quantity_kg} kg · Est. ₹{d.estimated_cost_inr}</div>
                    </div>
                    <span className="px-2.5 py-1 rounded-full bg-white border border-[#E5E7EB] font-bold text-[11px] text-[#14291D]">
                      {d.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[#14291D] flex items-center gap-2">
                <IndianRupee className="w-5 h-5 text-[#1B9A46]" /> Recent Completed Sales
              </h2>
              <button
                onClick={() => onNavigate('mandiconnect')}
                className="text-xs font-bold text-[#1B9A46] hover:underline"
              >
                MandiConnect →
              </button>
            </div>
            {(summary?.recent_sales || []).length === 0 ? (
              <div className="text-xs text-[#64748B] p-4 rounded-xl border border-dashed border-[#E5E7EB] text-center">
                No completed sales recorded yet.
              </div>
            ) : (
              <div className="space-y-2">
                {summary.recent_sales.slice(0, 4).map((s: any) => (
                  <div key={s.sale_id} className="p-3 rounded-xl bg-white border border-[#E5E7EB] text-xs flex items-center justify-between gap-2">
                    <div>
                      <div className="font-bold text-[#14291D]">{s.buyer_or_market}</div>
                      <div className="text-[#64748B]">
                        {s.batch_id} · {s.quantity_kg} kg @ ₹{s.price_per_kg_inr}/kg
                      </div>
                    </div>
                    <div className="text-right font-extrabold text-[#1B9A46]">₹{s.net_received_inr}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
