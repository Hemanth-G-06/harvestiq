import React, { useEffect, useState } from 'react';
import {
  Thermometer,
  Droplets,
  Sun,
  Sprout,
  Radio,
  Cpu,
  Wifi,
  WifiOff,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  SlidersHorizontal
} from 'lucide-react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer
} from 'recharts';
import { apiFetch } from '../lib/api';
import { useT } from '../i18n';
import type { CrateBoardItem, Language, UserProfile } from '../lib/types';
import type { LiveBridgePacket } from '../hooks/useLiveStream';
import { SourceBadge } from '../components/SourceBadge';

interface TrendPoint {
  time: string;
  temp: number | null;
  humidity: number | null;
  light: number | null;
}

export const LiveSensorsPage: React.FC<{
  board: CrateBoardItem[];
  bridgePacket: LiveBridgePacket | null;
  bridgeStatus: any;
  user: UserProfile;
  language: Language;
  onRefresh: () => void;
  onOpenSettings: () => void;
}> = ({ board, bridgePacket, bridgeStatus, user, language, onRefresh, onOpenSettings }) => {
  const t = useT(language);
  const [devices, setDevices] = useState<any[]>([]);
  const [selectedCrateId, setSelectedCrateId] = useState(board[0]?.crate_id || '');
  const [trend, setTrend] = useState<TrendPoint[]>([]);
  const [manualTemp, setManualTemp] = useState('26.5');
  const [manualHum, setManualHum] = useState('84');
  const [manualWeight, setManualWeight] = useState('24.5');
  const [manualSaved, setManualSaved] = useState(false);

  useEffect(() => {
    apiFetch('/devices')
      .then((res) => setDevices(res.devices || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedCrateId) return;
    apiFetch(`/crates/${selectedCrateId}/readings?limit=20`)
      .then((res) => {
        const pts: TrendPoint[] = (res.readings || [])
          .filter((r: any) => r.is_valid !== false)
          .map((r: any) => ({
            time: new Date(r.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
            temp: r.temperature_c,
            humidity: r.humidity_pct,
            light: r.light_pct
          }));
        setTrend(pts);
      })
      .catch(() => {});
  }, [selectedCrateId]);

  useEffect(() => {
    if (!bridgePacket) return;
    setTrend((prev) => [
      ...prev.slice(-19),
      {
        time: new Date(bridgePacket.timestamp).toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit'
        }),
        temp: bridgePacket.temperature,
        humidity: bridgePacket.humidity,
        light: bridgePacket.ldrPct
      }
    ]);
  }, [bridgePacket]);

  const activeCrate = board.find((b) => b.crate_id === selectedCrateId) || board[0];
  const liveTemp = bridgePacket?.temperature ?? activeCrate?.latest_temperature_c ?? null;
  const liveHum = bridgePacket?.humidity ?? activeCrate?.latest_humidity_pct ?? null;
  const liveLight = bridgePacket?.ldrPct ?? null;
  const liveSoil = bridgePacket?.soilPct ?? null;

  const readingSource = bridgePacket
    ? 'LIVE'
    : user.simulator_enabled
    ? 'SIMULATED'
    : activeCrate?.telemetry_source || 'SAMPLE';

  const submitManual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCrateId) return;
    await apiFetch('/readings/manual', {
      method: 'POST',
      body: JSON.stringify({
        crate_id: selectedCrateId,
        temperature_c: parseFloat(manualTemp),
        humidity_pct: parseFloat(manualHum),
        weight_kg: parseFloat(manualWeight)
      })
    });
    setManualSaved(true);
    setTimeout(() => setManualSaved(false), 2500);
    onRefresh();
  };

  return (
    <div className="space-y-6">
      {/* Separate Sensor Feature Header */}
      <div className="rounded-2xl bg-[#1B9A46] text-white p-6 shadow-md">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/15 text-xs font-semibold text-white">
              {bridgePacket ? <Wifi className="w-3.5 h-3.5 animate-pulse" /> : <WifiOff className="w-3.5 h-3.5 text-emerald-100" />}
              {t.sensorBridgeTitle}
            </div>
            <h2 className="text-2xl font-bold tracking-tight">Live Crate & Storage Sensor Monitor</h2>
            <p className="text-xs text-emerald-50 max-w-2xl">
              Connected seamlessly to the preserved ESP32 MQTT/WebSocket bridge (:5001) and TomatoVerse Crate Node
              (/ingest/reading). When hardware is offline, readings clearly show SAMPLE, SIMULATED, or MANUAL badges.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <SourceBadge source={readingSource} className="text-xs px-3 py-1" />
            <button
              onClick={onRefresh}
              className="px-4 py-2.5 rounded-xl bg-white/15 hover:bg-white/25 text-white font-semibold text-xs flex items-center gap-1.5 tap-target"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Refresh
            </button>
            <button
              onClick={onOpenSettings}
              className="px-4 py-2.5 rounded-xl bg-[#14291D] hover:bg-black text-white font-semibold text-xs flex items-center gap-1.5 tap-target"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" /> Calibration & Simulator
            </button>
          </div>
        </div>

        <div className="mt-4 pt-3 border-t border-white/15 flex flex-wrap items-center gap-4 text-xs text-emerald-50">
          <span>
            Bridge Endpoint: <b className="text-white">{bridgeStatus?.existing_bridge_url || 'http://localhost:5001'}</b>
          </span>
          <span>
            Bridge Status:{' '}
            <b className="text-white">
              {bridgeStatus?.bridge_connected ? 'Connected' : 'Standby / Offline'}
            </b>
          </span>
          {bridgePacket && (
            <span>
              Transport: <b className="text-white">{bridgePacket.transport}</b> · Packet at{' '}
              {new Date(bridgePacket.timestamp).toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>

      {/* 4 Sensor Telemetry Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Temperature */}
        <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-extrabold text-stone-600 uppercase">
              <div className="p-2 rounded-xl bg-orange-100 text-orange-700">
                <Thermometer className="w-4 h-4" />
              </div>
              Crate Temp
            </div>
            <SourceBadge source={readingSource} />
          </div>
          <div className="my-3">
            <div className="text-3xl font-black text-stone-900">
              {liveTemp != null ? `${liveTemp}°C` : '--'}
            </div>
            <div className="text-xs text-stone-500 mt-1">Optimal tomato band: 13–21°C</div>
          </div>
          <div className="h-2 rounded-full bg-stone-100 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all ${
                (liveTemp ?? 25) >= 30 ? 'bg-red-600' : (liveTemp ?? 25) >= 24 ? 'bg-amber-500' : 'bg-leaf-600'
              }`}
              style={{ width: `${Math.min(100, Math.max(10, ((liveTemp ?? 20) / 45) * 100))}%` }}
            />
          </div>
        </div>

        {/* Humidity */}
        <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-extrabold text-stone-600 uppercase">
              <div className="p-2 rounded-xl bg-sky-100 text-sky-700">
                <Droplets className="w-4 h-4" />
              </div>
              Storage Humidity
            </div>
            <SourceBadge source={readingSource} />
          </div>
          <div className="my-3">
            <div className="text-3xl font-black text-stone-900">
              {liveHum != null ? `${liveHum}%` : '--'}
            </div>
            <div className="text-xs text-stone-500 mt-1">Target band: 85–92% RH</div>
          </div>
          <div className="h-2 rounded-full bg-stone-100 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all ${
                (liveHum ?? 85) > 95 ? 'bg-red-600' : (liveHum ?? 85) < 75 ? 'bg-amber-500' : 'bg-sky-600'
              }`}
              style={{ width: `${Math.min(100, Math.max(5, liveHum ?? 0))}%` }}
            />
          </div>
        </div>

        {/* Sunlight / LDR */}
        <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-extrabold text-stone-600 uppercase">
              <div className="p-2 rounded-xl bg-amber-100 text-amber-700">
                <Sun className="w-4 h-4" />
              </div>
              Light Exposure
            </div>
            <SourceBadge source={liveLight != null ? 'LIVE' : 'SAMPLE'} />
          </div>
          <div className="my-3">
            <div className="text-3xl font-black text-stone-900">
              {liveLight != null ? `${liveLight}%` : '22%'}
            </div>
            <div className="text-xs text-stone-500 mt-1">
              {(liveLight ?? 22) >= 70 ? 'Direct sun warning — move to shade!' : 'Shaded storage safe'}
            </div>
          </div>
          <div className="h-2 rounded-full bg-stone-100 overflow-hidden">
            <div
              className={`h-full rounded-full ${(liveLight ?? 22) >= 70 ? 'bg-red-600' : 'bg-amber-400'}`}
              style={{ width: `${Math.min(100, Math.max(8, liveLight ?? 22))}%` }}
            />
          </div>
        </div>

        {/* Isolated Pre-Harvest Moisture Sensor Card */}
        <div className="bg-amber-50/70 rounded-2xl border-2 border-amber-300 p-5 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between gap-1">
            <div className="flex items-center gap-1.5 text-[11px] font-extrabold text-amber-950 uppercase">
              <Sprout className="w-4 h-4 text-amber-700 shrink-0" />
              Pre-Harvest Moisture
            </div>
            <SourceBadge source={liveSoil != null ? 'LIVE' : 'SAMPLE'} />
          </div>
          <div className="my-3">
            <div className="text-3xl font-black text-stone-900">
              {liveSoil != null ? `${liveSoil}%` : '40%'}
            </div>
            <div className="text-[11px] font-bold text-amber-900 mt-1 flex items-center gap-1">
              {user.moisture_sensor_type === 'crate_surface_humidity' ? (
                <><CheckCircle2 className="w-3.5 h-3.5 text-leaf-700" /> Crate-surface mode active</>
              ) : (
                <><AlertTriangle className="w-3.5 h-3.5 text-amber-700" /> Isolated (not in shelf-life)</>
              )}
            </div>
          </div>
          <button
            onClick={onOpenSettings}
            className="text-xs font-extrabold text-amber-900 underline text-left"
          >
            Sensor type: {user.moisture_sensor_type.replace('_', ' ')} →
          </button>
        </div>
      </div>

      {/* Live Chart + Manual Fallback + Devices */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white rounded-2xl border border-stone-200 p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-black text-stone-900 text-base">Live Exposure Telemetry Stream</h3>
              <p className="text-xs text-stone-500">Temperature & relative humidity across selected crate</p>
            </div>
            <select
              value={selectedCrateId}
              onChange={(e) => setSelectedCrateId(e.target.value)}
              className="p-2 rounded-xl border border-stone-300 text-xs font-bold bg-stone-50"
            >
              {board.map((c) => (
                <option key={c.crate_id} value={c.crate_id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <div className="h-64 w-full">
            {trend.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-stone-500">
                Waiting for sensor readings on this crate...
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trend}>
                  <defs>
                    <linearGradient id="tempGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#e03e2d" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#e03e2d" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="humGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#0284c7" stopOpacity={0.25} />
                      <stop offset="95%" stopColor="#0284c7" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                  <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Area type="monotone" dataKey="temp" stroke="#e03e2d" fill="url(#tempGrad)" strokeWidth={2.5} name="Temp (°C)" />
                  <Area type="monotone" dataKey="humidity" stroke="#0284c7" fill="url(#humGrad)" strokeWidth={2} name="Humidity (%)" />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Manual Sensor Entry Fallback */}
        <form onSubmit={submitManual} className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-black text-stone-900 text-base">Manual Sensor Fallback</h3>
            <SourceBadge source="MANUAL" />
          </div>
          <p className="text-xs text-stone-500">
            No ESP32 connected to a crate? Enter thermometer/scale values manually.
          </p>
          <div>
            <label className="text-xs font-bold text-stone-700">Target Crate</label>
            <select
              value={selectedCrateId}
              onChange={(e) => setSelectedCrateId(e.target.value)}
              className="mt-1 w-full p-2.5 rounded-xl border border-stone-300 text-sm"
            >
              {board.map((c) => (
                <option key={c.crate_id} value={c.crate_id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-[11px] font-bold text-stone-600">Temp °C</label>
              <input type="number" step="0.1" value={manualTemp} onChange={(e) => setManualTemp(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border text-sm" />
            </div>
            <div>
              <label className="text-[11px] font-bold text-stone-600">RH %</label>
              <input type="number" step="0.5" value={manualHum} onChange={(e) => setManualHum(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border text-sm" />
            </div>
            <div>
              <label className="text-[11px] font-bold text-stone-600">Weight kg</label>
              <input type="number" step="0.1" value={manualWeight} onChange={(e) => setManualWeight(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border text-sm" />
            </div>
          </div>
          <button type="submit" className="w-full py-3 rounded-xl bg-sky-600 hover:bg-sky-700 text-white font-extrabold text-sm tap-target">
            Save Manual Reading
          </button>
          {manualSaved && (
            <div className="text-xs font-bold text-leaf-700 flex items-center gap-1">
              <CheckCircle2 className="w-4 h-4" /> Manual reading recorded & shelf-life updated!
            </div>
          )}
        </form>
      </div>

      {/* Connected Hardware Nodes */}
      <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm">
        <h3 className="font-black text-stone-900 text-base flex items-center gap-2 mb-3">
          <Cpu className="w-5 h-5 text-leaf-600" /> Registered ESP32 Hardware Nodes
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          {devices.map((d) => (
            <div key={d.device_id} className="p-3.5 rounded-xl border border-stone-200 bg-stone-50 flex items-start justify-between gap-2">
              <div className="space-y-1">
                <div className="font-mono font-black text-stone-900 text-sm">{d.device_id}</div>
                <div className="text-stone-600">{d.sensor_type}</div>
                <div>Linked Crate: <b>{d.crate_id || 'Unassigned'}</b></div>
              </div>
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-white border border-stone-300 font-bold text-[10px] uppercase">
                <Radio className="w-3 h-3 text-leaf-600" /> {d.status}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
