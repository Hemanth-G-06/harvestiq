import React, { useEffect, useState } from 'react';
import {
  Thermometer,
  Droplets,
  Scale,
  Sprout,
  Link2,
  Bell,
  CheckCircle2,
  Wifi,
  WifiOff,
  SlidersHorizontal,
  ShieldAlert
} from 'lucide-react';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import { RiskChip } from '../components/RiskChip';
import type { LiveBridgePacket } from '../hooks/useLiveStream';
import type { FreshGuardAssessment, UserProfile } from '../lib/types';

export const FreshGuardPage: React.FC<{
  user: UserProfile;
  bridgePacket: LiveBridgePacket | null;
  onOpenSettings: () => void;
}> = ({ user, bridgePacket, onOpenSettings }) => {
  const [overview, setOverview] = useState<any>(null);
  const [selectedBatchId, setSelectedBatchId] = useState<string>('');
  const [batchDetail, setBatchDetail] = useState<any>(null);
  const [timeRange, setTimeRange] = useState<'1h' | '6h' | '24h' | '7d' | 'all'>('24h');
  const [error, setError] = useState('');
  const [msg, setMsg] = useState('');

  // Device link form
  const [deviceIdInput, setDeviceIdInput] = useState('esp32-01');
  const [crateLabel, setCrateLabel] = useState('');

  // Manual reading fallback
  const [manualTemp, setManualTemp] = useState('26.5');
  const [manualHum, setManualHum] = useState('84');
  const [manualWeight, setManualWeight] = useState('');

  // Threshold config
  const [showThresholds, setShowThresholds] = useState(false);
  const [thresholds, setThresholds] = useState<any>({
    temp_high_c: 30,
    temp_critical_c: 34,
    temp_low_c: 10,
    humidity_high_pct: 95,
    humidity_low_pct: 75,
    sudden_weight_drop_pct: 3.5,
    offline_minutes: 15
  });

  const loadOverview = async () => {
    try {
      const res = await apiFetch('/fresh-guard/overview', {}, 'fg_overview');
      setOverview(res);
      if (res.thresholds) setThresholds(res.thresholds);
      if (!selectedBatchId && res.assessments?.length > 0) {
        setSelectedBatchId(res.assessments[0].batch_id);
      }
    } catch (e: any) {
      setError(e.message || 'Could not load FreshGuard storage details');
    }
  };

  const loadBatchTelemetry = async (bid: string, rng: string) => {
    if (!bid) return;
    try {
      const res = await apiFetch(`/fresh-guard/batches/${bid}?range=${rng}`);
      setBatchDetail(res);
    } catch (e: any) {
      setError(e.message || 'Could not load storage readings for this lot');
    }
  };

  useEffect(() => {
    loadOverview();
  }, [bridgePacket?.timestamp]);

  useEffect(() => {
    if (selectedBatchId) loadBatchTelemetry(selectedBatchId, timeRange);
  }, [selectedBatchId, timeRange, bridgePacket?.timestamp]);

  const handleLinkDevice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedBatchId || !deviceIdInput.trim()) return;
    setError('');
    setMsg('');
    try {
      await apiFetch('/fresh-guard/links', {
        method: 'POST',
        body: JSON.stringify({
          device_id: deviceIdInput.trim(),
          batch_id: selectedBatchId,
          crate_label: crateLabel.trim() || undefined
        })
      });
      setMsg(`Sensor ${deviceIdInput.trim()} is now linked to ${selectedBatchId}.`);
      await loadOverview();
      await loadBatchTelemetry(selectedBatchId, timeRange);
    } catch (e: any) {
      setError(e.message || 'Could not link sensor to this lot');
    }
  };

  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedBatchId) return;
    setError('');
    try {
      await apiFetch('/fresh-guard/readings/manual', {
        method: 'POST',
        body: JSON.stringify({
          batch_id: selectedBatchId,
          temperature_c: parseFloat(manualTemp),
          humidity_pct: parseFloat(manualHum),
          weight_kg: manualWeight ? parseFloat(manualWeight) : null
        })
      });
      setMsg('Your storage reading is saved and freshness is updated.');
      await loadOverview();
      await loadBatchTelemetry(selectedBatchId, timeRange);
    } catch (e: any) {
      setError(e.message || 'Could not save your reading');
    }
  };

  const handleAckAlert = async (alertId: string) => {
    await apiFetch(`/fresh-guard/alerts/${alertId}/ack`, { method: 'POST' });
    await loadOverview();
  };

  const handleSaveThresholds = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch('/fresh-guard/thresholds', {
      method: 'PUT',
      body: JSON.stringify(thresholds)
    });
    setMsg('Warning limits saved.');
    setShowThresholds(false);
    await loadOverview();
  };

  const assessments: FreshGuardAssessment[] = overview?.assessments || [];
  const activeAssessment: FreshGuardAssessment | undefined =
    batchDetail?.assessment || assessments.find((a) => a.batch_id === selectedBatchId);
  const readings = batchDetail?.telemetry?.readings || [];
  const chartData = readings
    .filter((r: any) => r.is_valid !== false)
    .map((r: any) => ({
      time: new Date(r.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      temp: r.temperature_c,
      humidity: r.humidity_pct,
      source: r.source
    }));

  const isOnline = activeAssessment?.connection_status === 'Online' || activeAssessment?.connection_status === 'Delayed';
  const tempDisplay = activeAssessment?.latest_temp_c ?? bridgePacket?.temperature ?? null;
  const humDisplay = activeAssessment?.latest_humidity_pct ?? bridgePacket?.humidity ?? null;
  const hxWeight = activeAssessment?.latest_hx711_weight_kg ?? null;
  const moistureVal = activeAssessment?.latest_moisture_pct ?? bridgePacket?.soilPct ?? null;

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="rounded-2xl bg-[#1B9A46] text-white p-6 shadow-md">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/15 text-xs font-semibold">
              {isOnline || bridgePacket ? <Wifi className="w-3.5 h-3.5 animate-pulse" /> : <WifiOff className="w-3.5 h-3.5" />}
              FreshGuard — Storage Health Monitor
            </div>
            <h2 className="text-2xl font-bold tracking-tight">Storage Conditions & Crop Freshness</h2>
            <p className="text-xs text-emerald-50">
              Shows temperature, air moisture, and weight from your storage sensor. If the sensor is offline, it shows when the last reading arrived.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => setShowThresholds((v) => !v)}
              className="px-4 py-2.5 rounded-xl bg-[#14291D] hover:bg-black text-white font-semibold text-xs flex items-center gap-1.5 tap-target"
            >
              <SlidersHorizontal className="w-4 h-4" /> Warning Limits
            </button>
          </div>
        </div>
      </div>

      {error && <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs font-semibold text-red-700">{error}</div>}
      {msg && <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#1B9A46]/40 text-xs font-semibold text-[#14291D]">{msg}</div>}

      {/* Configurable Alert Thresholds */}
      {showThresholds && (
        <form onSubmit={handleSaveThresholds} className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
          <h3 className="font-bold text-sm text-[#14291D]">Set FreshGuard Warning Limits</h3>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <label className="font-semibold text-[#64748B]">Too Warm (°C)</label>
              <input type="number" step="0.5" value={thresholds.temp_high_c} onChange={(e) => setThresholds({ ...thresholds, temp_high_c: parseFloat(e.target.value) })} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="font-semibold text-[#64748B]">Dangerously Hot (°C)</label>
              <input type="number" step="0.5" value={thresholds.temp_critical_c} onChange={(e) => setThresholds({ ...thresholds, temp_critical_c: parseFloat(e.target.value) })} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="font-semibold text-[#64748B]">Too Damp / Humid (%)</label>
              <input type="number" step="1" value={thresholds.humidity_high_pct} onChange={(e) => setThresholds({ ...thresholds, humidity_high_pct: parseFloat(e.target.value) })} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="font-semibold text-[#64748B]">Too Dry (%)</label>
              <input type="number" step="1" value={thresholds.humidity_low_pct} onChange={(e) => setThresholds({ ...thresholds, humidity_low_pct: parseFloat(e.target.value) })} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
            </div>
          </div>
          <button type="submit" className="px-4 py-2.5 rounded-xl bg-[#1B9A46] text-white font-semibold text-xs">
            Save Limits
          </button>
        </form>
      )}

      {/* Batch Selector + Link ESP32 Device */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-4 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <label className="text-xs font-bold text-[#14291D]">Select Crop Batch:</label>
          <select
            value={selectedBatchId}
            onChange={(e) => setSelectedBatchId(e.target.value)}
            className="p-2.5 rounded-xl border border-[#E5E7EB] text-sm font-semibold bg-[#F4F9F5]"
          >
            {assessments.length === 0 && <option value="">No crop batches yet</option>}
            {assessments.map((a) => (
              <option key={a.batch_id} value={a.batch_id}>
                {a.batch_name} ({a.batch_id})
              </option>
            ))}
          </select>
          {activeAssessment && (
            <span className="text-xs font-semibold px-3 py-1 rounded-full bg-[#F4F9F5] border border-[#E5E7EB] text-[#14291D]">
              {activeAssessment.status_message}
            </span>
          )}
        </div>

        <form onSubmit={handleLinkDevice} className="flex flex-wrap items-center gap-2 text-xs">
          <input
            value={deviceIdInput}
            onChange={(e) => setDeviceIdInput(e.target.value)}
            placeholder="ESP32 Device ID (e.g. esp32-01)"
            className="p-2.5 rounded-xl border border-[#E5E7EB] font-mono"
          />
          <input
            value={crateLabel}
            onChange={(e) => setCrateLabel(e.target.value)}
            placeholder="Crate name (optional)"
            className="p-2.5 rounded-xl border border-[#E5E7EB]"
          />
          <button type="submit" className="px-4 py-2.5 rounded-xl bg-[#14291D] text-white font-semibold flex items-center gap-1.5 tap-target">
            <Link2 className="w-3.5 h-3.5" /> Link Sensor to Lot
          </button>
        </form>
      </div>

      {/* Telemetry Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-[#64748B] flex items-center gap-1.5">
              <Thermometer className="w-4 h-4 text-orange-600" /> Temperature
            </span>
            <SourceBadge source={activeAssessment?.telemetry_source || (bridgePacket ? 'LIVE' : 'MANUAL')} />
          </div>
          <div className="text-3xl font-bold text-[#14291D] mt-2">
            {tempDisplay != null ? `${tempDisplay}°C` : '--'}
          </div>
          <div className="text-xs text-[#64748B] mt-1">
            {activeAssessment?.connection_status === 'Offline' ? activeAssessment.status_message : 'Best: 13–21°C'}
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-[#64748B] flex items-center gap-1.5">
              <Droplets className="w-4 h-4 text-sky-600" /> Storage Air Moisture
            </span>
            <SourceBadge source={activeAssessment?.telemetry_source || (bridgePacket ? 'LIVE' : 'MANUAL')} />
          </div>
          <div className="text-3xl font-bold text-[#14291D] mt-2">
            {humDisplay != null ? `${humDisplay}%` : '--'}
          </div>
          <div className="text-xs text-[#64748B] mt-1">Best range: 85–92%</div>
        </div>

        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-[#64748B] flex items-center gap-1.5">
              <Scale className="w-4 h-4 text-[#1B9A46]" /> Crate Weight (HX711)
            </span>
            <SourceBadge source={hxWeight != null ? activeAssessment?.telemetry_source || 'LIVE' : 'MANUAL'} />
          </div>
          <div className="text-3xl font-bold text-[#14291D] mt-2">
            {hxWeight != null ? `${hxWeight} kg` : 'No weight reading yet'}
          </div>
          <div className="text-xs text-[#64748B] mt-1">
            Weight lost: {activeAssessment?.weight_loss_pct ?? 0}%
          </div>
        </div>

        {/* Isolated Soil Moisture Card */}
        <div className="bg-amber-50/70 rounded-2xl border-2 border-amber-300 p-5 shadow-sm">
          <div className="flex items-center justify-between gap-1">
            <span className="text-[11px] font-bold text-amber-950 flex items-center gap-1">
              <Sprout className="w-4 h-4 text-amber-700" /> {activeAssessment?.moisture_label || 'Soil Moisture (optional, pre-harvest)'}
            </span>
            <SourceBadge source={moistureVal != null ? (bridgePacket ? 'LIVE' : activeAssessment?.telemetry_source || 'MANUAL') : 'MANUAL'} />
          </div>
          <div className="text-3xl font-bold text-[#14291D] mt-2">
            {moistureVal != null ? `${moistureVal}%` : '--'}
          </div>
          <button onClick={onOpenSettings} className="text-[11px] font-bold text-amber-900 underline mt-1 text-left">
            Isolated from crop freshness · Type: {user.moisture_sensor_type} →
          </button>
        </div>
      </div>

      {/* Freshness Risk Card + Practical Actions */}
      {activeAssessment && (
        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-lg font-bold text-[#14291D]">Freshness & Spoilage Check</h3>
                <RiskChip risk={activeAssessment.risk_level} />
                <SourceBadge source={activeAssessment.days_left_source} />
              </div>
              <p className="text-sm text-[#14291D] mt-1">
                How many days it may stay fresh: <b>{activeAssessment.days_left_range_label}</b> · Certainty:{' '}
                <b>{activeAssessment.confidence}</b>
              </p>
            </div>
            <div className="text-[11px] text-[#64748B] max-w-xs text-right">
              Rules: {activeAssessment.rule_source}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="p-4 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] space-y-1.5 text-xs">
              <div className="font-bold text-[#14291D]">Why We Estimate This:</div>
              {activeAssessment.factors.map((f, i) => (
                <div key={i} className="text-[#14291D]">• {f}</div>
              ))}
            </div>
            <div className="p-4 rounded-xl bg-white border border-[#E5E7EB] space-y-2 text-xs">
              <div className="font-bold text-[#14291D] flex items-center gap-1.5">
                <ShieldAlert className="w-4 h-4 text-[#1B9A46]" /> What You Can Do to Keep Produce Fresh
              </div>
              {activeAssessment.storage_actions.map((act, i) => (
                <div key={i} className="p-2 rounded-lg bg-stone-50 border border-[#E5E7EB]">
                  <div className="font-bold text-[#14291D]">{act.action}</div>
                  <div className="text-[#64748B]">{act.reason}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Historical Chart + Manual Entry */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-bold text-[#14291D] text-base">Past Storage Readings</h3>
              <p className="text-xs text-[#64748B]">Temperature and air moisture recorded over time</p>
            </div>
            <div className="flex gap-1">
              {(['1h', '6h', '24h', '7d', 'all'] as const).map((r) => (
                <button
                  key={r}
                  onClick={() => setTimeRange(r)}
                  className={`px-2.5 py-1 rounded-lg text-xs font-bold ${
                    timeRange === r ? 'bg-[#1B9A46] text-white' : 'bg-[#F4F9F5] text-[#64748B]'
                  }`}
                >
                  {r.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          <div className="h-64 w-full">
            {chartData.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-[#64748B] border border-dashed border-[#E5E7EB] rounded-xl">
                No readings for this time yet. Link your sensor or enter a reading on the right.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Area type="monotone" dataKey="temp" stroke="#e03e2d" fill="#fee2e2" strokeWidth={2} name="Temp (°C)" />
                  <Area type="monotone" dataKey="humidity" stroke="#0284c7" fill="#e0f2fe" strokeWidth={2} name="Humidity (%)" />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <form onSubmit={handleManualSubmit} className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-[#14291D] text-base">Enter Readings Yourself</h3>
            <SourceBadge source="MANUAL" />
          </div>
          <p className="text-xs text-[#64748B]">Enter storage temperature and air moisture yourself if your sensor is offline.</p>
          <div className="grid grid-cols-3 gap-2 text-xs">
            <div>
              <label className="font-semibold text-[#14291D]">Temp °C</label>
              <input type="number" step="0.1" value={manualTemp} onChange={(e) => setManualTemp(e.target.value)} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="font-semibold text-[#14291D]">Moisture %</label>
              <input type="number" step="0.5" value={manualHum} onChange={(e) => setManualHum(e.target.value)} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
            </div>
            <div>
              <label className="font-semibold text-[#14291D]">Weight kg</label>
              <input type="number" step="0.1" value={manualWeight} onChange={(e) => setManualWeight(e.target.value)} placeholder="optional" className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
            </div>
          </div>
          <button type="submit" disabled={!selectedBatchId} className="w-full py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm tap-target">
            Save Your Reading
          </button>
        </form>
      </div>

      {/* Deduplicated Threshold Alerts */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
        <h3 className="font-bold text-[#14291D] text-base flex items-center gap-2">
          <Bell className="w-5 h-5 text-red-600" /> Storage Warning Alerts
        </h3>
        {(overview?.alerts || []).length === 0 ? (
          <div className="text-xs text-[#64748B]">No storage warnings right now.</div>
        ) : (
          <div className="space-y-2">
            {overview.alerts.map((al: any) => (
              <div
                key={al.alert_id}
                className={`p-3 rounded-xl border text-xs flex flex-wrap items-center justify-between gap-2 ${
                  al.acknowledged ? 'bg-stone-50 border-[#E5E7EB] opacity-70' : 'bg-red-50 border-red-200'
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-[#14291D]">{al.alert_type.replace(/_/g, ' ').toUpperCase()}</span>
                    <span className="px-2 py-0.5 rounded-full bg-white border text-[10px] font-bold">{al.severity}</span>
                    <SourceBadge source={al.source} />
                  </div>
                  <div className="text-[#14291D] mt-0.5">{al.message}</div>
                </div>
                {!al.acknowledged ? (
                  <button
                    onClick={() => handleAckAlert(al.alert_id)}
                    className="px-3 py-1.5 rounded-lg bg-[#14291D] text-white font-semibold text-xs"
                  >
                    Mark as Seen
                  </button>
                ) : (
                  <span className="text-[11px] font-semibold text-[#1B9A46] flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Seen
                  </span>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
