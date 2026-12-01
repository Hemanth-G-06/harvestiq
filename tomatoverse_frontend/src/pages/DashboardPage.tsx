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
  CheckCircle2,
  Droplets,
  Sun,
  Power,
  Wifi,
  WifiOff,
  Cpu
} from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import { CategoryBadge, RiskChip } from '../components/RiskChip';
import { sendRelayCommand, type LiveBridgePacket } from '../hooks/useLiveStream';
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
  const [relayBusy, setRelayBusy] = useState<1 | 2 | null>(null);
  const [relayNotice, setRelayNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch('/dashboard/summary', {}, 'dashboard_summary');
      setSummary(res);
    } catch (e: any) {
      setError(e.message || 'Could not load your farm overview');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleRelay = async (channel: 1 | 2, state: 'ON' | 'OFF') => {
    setRelayBusy(channel);
    setRelayNotice(null);
    try {
      const res = await sendRelayCommand(channel, state);
      setRelayNotice({
        ok: true,
        text: res.message || `Sent ${state} command to esp32/relay${channel}`,
      });
    } catch (e: any) {
      setRelayNotice({
        ok: false,
        text: e?.message || `Could not publish to esp32/relay${channel}`,
      });
    } finally {
      setRelayBusy(null);
    }
  };

  if (loading && !summary) {
    return <div className="p-10 text-center text-sm text-[#64748B]">Loading your farm overview...</div>;
  }

  if (error && !summary) {
    return (
      <div className="p-6 rounded-2xl bg-red-50 border border-red-200 text-sm text-red-800 flex items-center justify-between">
        <span>{error}</span>
        <button onClick={load} className="px-4 py-2 rounded-xl bg-red-600 text-white font-semibold text-xs">
          Try Again
        </button>
      </div>
    );
  }

  const sensor = summary?.sensor_summary || {};
  const liveTemp = bridgePacket?.temperature ?? (sensor.source === 'LIVE' ? sensor.temperature_c : null) ?? null;
  const liveHum = bridgePacket?.humidity ?? (sensor.source === 'LIVE' ? sensor.humidity_pct : null) ?? null;
  const sensorSource = bridgePacket ? 'LIVE' : sensor.source === 'LIVE' ? 'LIVE' : 'OFFLINE';
  const topRec = summary?.top_recommendation;

  return (
    <div className="space-y-6">
      {/* 1. Primary Highlight Card */}
      <section className="rounded-2xl bg-[#1B9A46] text-white p-6 sm:p-7 shadow-md">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div className="space-y-2 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-100">
              <span>Your Farm Summary · {user.village}, {user.district}</span>
              {summary?.test_mode_enabled && (
                <span className="px-2 py-0.5 rounded-full bg-amber-400 text-[#14291D] font-extrabold text-[10px]">
                  DEMO MODE (SAMPLE DATA)
                </span>
              )}
            </div>
            <div className="text-2xl sm:text-3xl font-bold tracking-tight leading-snug">
              {topRec
                ? `${topRec.category}: "${topRec.batch_name}" (${topRec.days_left_range_label} left fresh)`
                : 'Add Your First Crop Batch in HarvestVision'}
            </div>
            <p className="text-sm text-emerald-50">
              {topRec
                ? `Best place to sell: ${topRec.best_market_or_buyer} · Expected profit ₹${topRec.expected_net_inr?.toFixed(0)} (₹${topRec.expected_net_per_kg}/kg). ${summary?.optimizer_headline || ''}`
                : 'Use HarvestVision for crop batches, FreshGuard for storage health, MandiConnect for prices & buyers, HarvestOptimizer for selling advice, and SmartLogistics for transport.'}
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
              <Package className="w-4 h-4 text-[#1B9A46]" /> Crop Batches
            </span>
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">
            {summary?.active_batches_count ?? 0}
          </div>
          <div className="text-xs text-[#64748B] mt-1 flex items-center gap-1">
            <Scale className="w-3.5 h-3.5 text-[#1B9A46]" /> {summary?.remaining_kg_total ?? 0} kg left to sell
          </div>
        </button>

        <button
          onClick={() => onNavigate('freshguard')}
          className="text-left bg-white rounded-2xl border border-[#E5E7EB] hover:border-[#1B9A46] p-5 shadow-sm transition"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Thermometer className="w-4 h-4 text-[#1B9A46]" /> Storage Now
            </span>
            {sensorSource === 'LIVE' ? (
              <SourceBadge source="LIVE" />
            ) : (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-bold tracking-wide uppercase rounded-full border bg-slate-100 text-slate-700 border-slate-300">
                OFFLINE
              </span>
            )}
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">
            {liveTemp != null ? `${liveTemp}°C` : 'Offline'}
            {liveHum != null && (
              <span className="text-base font-semibold text-[#64748B] ml-2">{liveHum}% RH</span>
            )}
          </div>
          <div className="text-xs text-[#64748B] mt-1 truncate">
            {sensorSource === 'LIVE'
              ? bridgePacket
                ? `Live from ${bridgePacket.deviceId} · esp32/telemetry`
                : sensor.status_message
              : 'Waiting for live ESP32 data on esp32/telemetry'}
          </div>
        </button>

        <button
          onClick={() => onNavigate('freshguard')}
          className="text-left bg-white rounded-2xl border border-[#E5E7EB] hover:border-[#1B9A46] p-5 shadow-sm transition"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Bell className="w-4 h-4 text-red-600" /> Storage Warnings
            </span>
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">
            {summary?.open_alerts_count ?? 0}
          </div>
          <div className="text-xs text-[#64748B] mt-1">
            {summary?.open_alerts_count > 0 ? 'Needs attention in FreshGuard' : 'Storage looks good'}
          </div>
        </button>

        <button
          onClick={() => onNavigate('smartlogistics')}
          className="text-left bg-white rounded-2xl border border-[#E5E7EB] hover:border-[#1B9A46] p-5 shadow-sm transition"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Truck className="w-4 h-4 text-[#1B9A46]" /> Transport & Sales
            </span>
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">
            {summary?.pending_deliveries_count ?? 0} waiting
          </div>
          <div className="text-xs text-[#64748B] mt-1">
            {summary?.recent_sales_count ?? 0} completed sale(s)
          </div>
        </button>
      </section>

      {/* 2.5 Live ESP32 MQTT Telemetry & Controls */}
      <section className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-[#14291D] flex items-center gap-2">
              <Cpu className="w-5 h-5 text-[#1B9A46]" /> Live ESP32 Sensor Telemetry
            </h2>
            <p className="text-xs text-[#64748B] mt-0.5">
              Broker <span className="font-mono font-semibold text-[#14291D]">10.132.26.49:1883</span> · Topic{' '}
              <span className="font-mono font-semibold text-[#14291D]">esp32/telemetry</span> · Device{' '}
              <span className="font-mono font-semibold text-[#14291D]">
                {bridgePacket?.deviceId || 'Waiting...'}
              </span>
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {bridgePacket ? (
              <SourceBadge source="LIVE" />
            ) : (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-bold tracking-wide uppercase rounded-full border bg-slate-100 text-slate-700 border-slate-300">
                <WifiOff className="w-3.5 h-3.5" /> Waiting for Live ESP32 Packet
              </span>
            )}
            <span className="text-xs text-[#64748B]">
              {bridgePacket?.timestamp
                ? `Updated ${new Date(bridgePacket.timestamp).toLocaleTimeString()}`
                : 'No live telemetry received yet'}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <div className="p-3.5 rounded-xl bg-[#F8FAF9] border border-[#E5E7EB]">
            <div className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Thermometer className="w-3.5 h-3.5 text-[#1B9A46]" /> Temperature
            </div>
            <div className="text-xl font-bold text-[#14291D] mt-1">
              {bridgePacket?.temperature != null ? `${bridgePacket.temperature}°C` : '--'}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-[#F8FAF9] border border-[#E5E7EB]">
            <div className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Droplets className="w-3.5 h-3.5 text-sky-600" /> Humidity
            </div>
            <div className="text-xl font-bold text-[#14291D] mt-1">
              {bridgePacket?.humidity != null ? `${bridgePacket.humidity}%` : '--'}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-[#F8FAF9] border border-[#E5E7EB]">
            <div className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Droplets className="w-3.5 h-3.5 text-emerald-600" /> Soil Moisture
            </div>
            <div className="text-xl font-bold text-[#14291D] mt-1">
              {bridgePacket?.soilPct != null ? `${bridgePacket.soilPct}%` : '--'}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-[#F8FAF9] border border-[#E5E7EB]">
            <div className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Sun className="w-3.5 h-3.5 text-amber-500" /> Light (LDR)
            </div>
            <div className="text-xl font-bold text-[#14291D] mt-1">
              {bridgePacket?.ldrPct != null ? `${bridgePacket.ldrPct}%` : '--'}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-[#F8FAF9] border border-[#E5E7EB]">
            <div className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Wifi className="w-3.5 h-3.5 text-[#1B9A46]" /> ESP32 MQTT
            </div>
            <div className="text-base font-bold text-[#14291D] mt-1.5">
              {bridgePacket?.mqtt === 1
                ? 'Connected (1)'
                : bridgePacket?.mqtt === 0
                ? 'Disconnected (0)'
                : '--'}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-[#F8FAF9] border border-[#E5E7EB]">
            <div className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-[#64748B]" /> Device ID
            </div>
            <div className="text-base font-bold font-mono text-[#14291D] mt-1.5 truncate">
              {bridgePacket?.deviceId ?? '--'}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
          {[
            { channel: 1 as const, label: 'Relay 1', topic: 'esp32/relay1', value: bridgePacket?.relay1 ?? null },
            { channel: 2 as const, label: 'Relay 2', topic: 'esp32/relay2', value: bridgePacket?.relay2 ?? null },
          ].map((relay) => (
            <div
              key={relay.channel}
              className="flex flex-wrap items-center justify-between gap-3 p-3.5 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB]"
            >
              <div>
                <div className="text-sm font-bold text-[#14291D] flex items-center gap-1.5">
                  <Power className="w-4 h-4 text-[#1B9A46]" /> {relay.label}
                  <span
                    className={`ml-1 px-2 py-0.5 rounded-full text-[11px] font-bold ${
                      relay.value === 1
                        ? 'bg-emerald-100 text-emerald-900'
                        : relay.value === 0
                        ? 'bg-slate-200 text-slate-800'
                        : 'bg-slate-100 text-slate-500'
                    }`}
                  >
                    {relay.value === 1 ? 'ON (1)' : relay.value === 0 ? 'OFF (0)' : '--'}
                  </span>
                </div>
                <div className="text-xs text-[#64748B] font-mono mt-0.5">Topic: {relay.topic}</div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={relayBusy === relay.channel}
                  onClick={() => handleRelay(relay.channel, 'ON')}
                  className="px-3 py-1.5 rounded-lg text-xs font-bold bg-[#1B9A46] hover:bg-[#157c38] text-white disabled:opacity-50 transition"
                >
                  Turn ON
                </button>
                <button
                  type="button"
                  disabled={relayBusy === relay.channel}
                  onClick={() => handleRelay(relay.channel, 'OFF')}
                  className="px-3 py-1.5 rounded-lg text-xs font-bold bg-white hover:bg-slate-100 text-[#14291D] border border-[#E5E7EB] disabled:opacity-50 transition"
                >
                  Turn OFF
                </button>
              </div>
            </div>
          ))}
        </div>

        {relayNotice && (
          <div
            className={`p-3 rounded-xl text-xs font-semibold border ${
              relayNotice.ok
                ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                : 'bg-red-50 border-red-200 text-red-800'
            }`}
          >
            {relayNotice.text}
          </div>
        )}
      </section>

      {/* 3. Module Flow Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Top Recommendation & Alerts (7 cols) */}
        <div className="lg:col-span-7 space-y-4">
          <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[#14291D] flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-[#1B9A46]" /> HarvestOptimizer: What to Sell First
              </h2>
              <button
                onClick={() => onNavigate('harvestoptimizer')}
                className="text-xs font-bold text-[#1B9A46] hover:underline"
              >
                See Full Advice →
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
                    <div className="text-xs text-[#64748B]">₹{topRec.expected_net_per_kg}/kg after costs</div>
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
                No crop batches added yet. Add a crop batch in HarvestVision to get selling advice.
              </div>
            )}
          </div>

          <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[#14291D] flex items-center gap-2">
                <AlertTriangle className="w-5 h-5 text-amber-600" /> FreshGuard Storage Warnings
              </h2>
              <button
                onClick={() => onNavigate('freshguard')}
                className="text-xs font-bold text-[#1B9A46] hover:underline"
              >
                Check in FreshGuard →
              </button>
            </div>

            {(summary?.open_alerts || []).length === 0 ? (
              <div className="p-4 rounded-xl bg-[#F4F9F5] text-xs text-[#14291D] flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-[#1B9A46]" /> No storage warnings right now.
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
                <Truck className="w-5 h-5 text-[#1B9A46]" /> Upcoming Deliveries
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
                No transport trips waiting right now.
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
                <IndianRupee className="w-5 h-5 text-[#1B9A46]" /> Recent Sales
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
                No sales recorded yet.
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
