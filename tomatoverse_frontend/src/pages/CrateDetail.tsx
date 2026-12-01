import React, { useEffect, useState } from 'react';
import {
  ArrowLeft,
  CheckCircle2,
  ClipboardCheck,
  RefreshCw,
  Thermometer,
  Droplets,
  Scale,
  AlertCircle
} from 'lucide-react';
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import { CategoryBadge, RiskChip } from '../components/RiskChip';
import type { StorageAction } from '../lib/types';

export const CrateDetail: React.FC<{
  crateId: string;
  onBack: () => void;
  onOpenRescue: (crateId: string) => void;
  onRefreshParent: () => void;
}> = ({ crateId, onBack, onOpenRescue, onRefreshParent }) => {
  const [statusData, setStatusData] = useState<any>(null);
  const [readings, setReadings] = useState<any[]>([]);
  const [actions, setActions] = useState<StorageAction[]>([]);
  const [temp, setTemp] = useState('25.5');
  const [hum, setHum] = useState('84');
  const [weight, setWeight] = useState('24.0');
  const [saving, setSaving] = useState(false);

  const loadAll = async () => {
    const [st, rd, adv] = await Promise.all([
      apiFetch(`/crates/${crateId}/status`, {}, `crate_status_${crateId}`),
      apiFetch(`/crates/${crateId}/readings?limit=25`, {}, `crate_readings_${crateId}`),
      apiFetch(`/advisor/${crateId}`, {}, `crate_adv_${crateId}`)
    ]);
    setStatusData(st);
    setReadings(rd.readings || []);
    setActions(adv.actions || []);
    if (st?.evaluation?.weight_kg) setWeight(String(st.evaluation.weight_kg));
  };

  useEffect(() => {
    loadAll();
  }, [crateId]);

  const submitManual = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch('/readings/manual', {
        method: 'POST',
        body: JSON.stringify({
          crate_id: crateId,
          temperature_c: parseFloat(temp),
          humidity_pct: parseFloat(hum),
          weight_kg: parseFloat(weight)
        })
      });
      await loadAll();
      onRefreshParent();
    } finally {
      setSaving(false);
    }
  };

  const markDone = async (actionId: string) => {
    await apiFetch(`/advisor/actions/${actionId}/done`, { method: 'POST' });
    await loadAll();
  };

  const verifyAction = async (actionId: string) => {
    await apiFetch(`/advisor/actions/${actionId}/verify`, { method: 'POST' });
    await loadAll();
  };

  if (!statusData) {
    return <div className="p-8 text-center text-stone-500">Loading crate telemetry...</div>;
  }

  const ev = statusData.evaluation;
  const chartData = readings
    .filter((r) => r.is_valid !== false)
    .map((r) => ({
      time: new Date(r.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      temp: r.temperature_c,
      humidity: r.humidity_pct,
      weight: r.weight_kg
    }));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          onClick={onBack}
          className="px-3.5 py-2 rounded-xl bg-white border border-stone-300 font-bold text-sm flex items-center gap-1.5 tap-target"
        >
          <ArrowLeft className="w-4 h-4" /> Back to Sell-First Board
        </button>
        <button
          onClick={() => onOpenRescue(crateId)}
          className="px-4 py-2 rounded-xl bg-red-600 text-white font-extrabold text-sm tap-target"
        >
          Open Rescue Mode
        </button>
      </div>

      {/* Crate Summary Card */}
      <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="text-xs font-mono text-stone-500">{crateId}</div>
            <h2 className="text-xl font-black text-stone-900">{ev.label}</h2>
            <div className="text-xs text-stone-600 mt-1">
              Shelf-Life Estimate: <b className="text-stone-900">{ev.shelf_life_label}</b> ({ev.confidence} confidence){' '}
              <SourceBadge source="ESTIMATE" />
            </div>
          </div>
          <div className="flex items-center gap-2">
            <RiskChip risk={ev.risk} />
            <CategoryBadge category={ev.category} />
          </div>
        </div>

        <div className="grid grid-cols-3 gap-3">
          <div className="bg-stone-50 p-3 rounded-xl border border-stone-200">
            <div className="text-xs text-stone-500 flex items-center justify-between">
              <span className="flex items-center gap-1"><Thermometer className="w-3.5 h-3.5" /> Temp</span>
              <SourceBadge source={ev.telemetry_source} />
            </div>
            <div className="text-lg font-black mt-1">
              {ev.latest_temperature_c != null ? `${ev.latest_temperature_c}°C` : '--'}
            </div>
          </div>
          <div className="bg-stone-50 p-3 rounded-xl border border-stone-200">
            <div className="text-xs text-stone-500 flex items-center justify-between">
              <span className="flex items-center gap-1"><Droplets className="w-3.5 h-3.5" /> RH</span>
              <SourceBadge source={ev.telemetry_source} />
            </div>
            <div className="text-lg font-black mt-1">
              {ev.latest_humidity_pct != null ? `${ev.latest_humidity_pct}%` : '--'}
            </div>
          </div>
          <div className="bg-stone-50 p-3 rounded-xl border border-stone-200">
            <div className="text-xs text-stone-500 flex items-center justify-between">
              <span className="flex items-center gap-1"><Scale className="w-3.5 h-3.5" /> Weight</span>
              <SourceBadge source={ev.weight_source} />
            </div>
            <div className="text-lg font-black mt-1">{ev.weight_kg} kg</div>
            <div className="text-[11px] text-stone-500">Shrink: {ev.weight_loss_pct}%</div>
          </div>
        </div>

        {/* Why? Explanation */}
        <div className="bg-purple-50 border border-purple-200 rounded-xl p-3.5 text-xs space-y-1">
          <div className="font-extrabold text-purple-950">Decision Engine Explanation ("Why?")</div>
          <ul className="list-disc pl-4 space-y-0.5 text-purple-900">
            {ev.factors.map((f: string, idx: number) => (
              <li key={idx}>{f}</li>
            ))}
          </ul>
        </div>
      </div>

      {/* History Chart + Manual Entry */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-white rounded-2xl border border-stone-200 p-4 shadow-sm">
          <h3 className="font-extrabold text-stone-900 text-sm mb-3">Crate Exposure History</h3>
          {chartData.length === 0 ? (
            <div className="h-48 flex items-center justify-center text-xs text-stone-500">
              No valid sensor readings yet. Add a manual reading or connect ESP32.
            </div>
          ) : (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                  <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="temp" stroke="#e03e2d" strokeWidth={2.5} name="Temp (°C)" />
                  <Line type="monotone" dataKey="humidity" stroke="#0284c7" strokeWidth={2} name="Humidity (%)" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <form onSubmit={submitManual} className="bg-white rounded-2xl border border-stone-200 p-4 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-extrabold text-stone-900 text-sm">Manual Sensor Entry</h3>
            <SourceBadge source="MANUAL" />
          </div>
          <p className="text-[11px] text-stone-500">
            Use when ESP32 hardware is offline. Readings are clearly marked <b>MANUAL</b>.
          </p>
          <div>
            <label className="text-xs font-bold text-stone-700">Temperature (°C)</label>
            <input
              type="number"
              step="0.1"
              value={temp}
              onChange={(e) => setTemp(e.target.value)}
              className="w-full p-2.5 rounded-xl border border-stone-300 text-sm"
            />
          </div>
          <div>
            <label className="text-xs font-bold text-stone-700">Humidity (%)</label>
            <input
              type="number"
              step="0.5"
              value={hum}
              onChange={(e) => setHum(e.target.value)}
              className="w-full p-2.5 rounded-xl border border-stone-300 text-sm"
            />
          </div>
          <div>
            <label className="text-xs font-bold text-stone-700">Current Crate Weight (kg)</label>
            <input
              type="number"
              step="0.1"
              value={weight}
              onChange={(e) => setWeight(e.target.value)}
              className="w-full p-2.5 rounded-xl border border-stone-300 text-sm"
            />
          </div>
          <button
            disabled={saving}
            type="submit"
            className="w-full py-3 rounded-xl bg-sky-600 hover:bg-sky-700 text-white font-extrabold text-sm tap-target"
          >
            {saving ? 'Recording...' : 'Save Manual Reading'}
          </button>
        </form>
      </div>

      {/* Innovation C: Smart Storage Action Advisor */}
      <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ClipboardCheck className="w-5 h-5 text-leaf-600" />
            <h3 className="font-black text-stone-900 text-base">Smart Storage Action Advisor</h3>
          </div>
          <span className="text-xs text-stone-500">Tap Done, then Verify after cooling/sorting</span>
        </div>

        <div className="space-y-2.5">
          {actions.map((act) => (
            <div
              key={act.action_id}
              className={`p-3.5 rounded-xl border-2 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                act.status === 'worked'
                  ? 'border-leaf-500/40 bg-leaf-50/50'
                  : act.status === 'not_yet'
                  ? 'border-amber-300 bg-amber-50/50'
                  : 'border-stone-200 bg-stone-50/60'
              }`}
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 text-[10px] font-extrabold rounded bg-stone-200 text-stone-800">
                    P{act.priority}
                  </span>
                  <span className="font-extrabold text-sm text-stone-900">{act.title}</span>
                </div>
                <p className="text-xs text-stone-600">{act.instructions}</p>
                {act.verification_message && (
                  <div
                    className={`text-xs font-bold flex items-center gap-1 ${
                      act.status === 'worked' ? 'text-leaf-700' : 'text-amber-800'
                    }`}
                  >
                    {act.status === 'worked' ? (
                      <CheckCircle2 className="w-3.5 h-3.5" />
                    ) : (
                      <AlertCircle className="w-3.5 h-3.5" />
                    )}
                    {act.verification_message}
                  </div>
                )}
              </div>

              <div className="flex gap-2 shrink-0">
                {act.status === 'pending' && (
                  <button
                    onClick={() => markDone(act.action_id)}
                    className="px-4 py-2 rounded-xl bg-leaf-600 hover:bg-leaf-700 text-white font-bold text-xs tap-target"
                  >
                    Mark Done
                  </button>
                )}
                {(act.status === 'done_verifying' || act.status === 'not_yet') && (
                  <button
                    onClick={() => verifyAction(act.action_id)}
                    className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-stone-950 font-extrabold text-xs flex items-center gap-1 tap-target"
                  >
                    <RefreshCw className="w-3.5 h-3.5" /> Re-check Sensor
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
