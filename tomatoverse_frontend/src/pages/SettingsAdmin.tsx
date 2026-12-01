import React, { useEffect, useState } from 'react';
import { Settings as SettingsIcon, Shield, Cpu, Radio, Check } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import type { Language, UserProfile } from '../lib/types';

export const SettingsAdmin: React.FC<{
  user: UserProfile;
  language: Language;
  onChangeLanguage: (l: Language) => void;
  onUserUpdated: (u: UserProfile) => void;
  onRefresh: () => void;
}> = ({ user, language, onChangeLanguage, onUserUpdated, onRefresh }) => {
  const [moistureType, setMoistureType] = useState(user.moisture_sensor_type);
  const [transportRate, setTransportRate] = useState(String(user.transport_rate_override_inr_km || ''));
  const [simEnabled, setSimEnabled] = useState(Boolean(user.simulator_enabled));
  const [devices, setDevices] = useState<any[]>([]);
  const [adminStats, setAdminStats] = useState<any>(null);
  const [rules, setRules] = useState<any>(null);
  const [savedMsg, setSavedMsg] = useState('');

  useEffect(() => {
    apiFetch('/devices').then((r) => setDevices(r.devices || []));
    if (user.role === 'admin') {
      apiFetch('/admin/stats').then(setAdminStats);
      apiFetch('/admin/rules').then((r) => setRules(r.rules));
    }
  }, [user.role]);

  const saveSettings = async () => {
    const updated = await apiFetch<UserProfile>('/me/onboarding', {
      method: 'PATCH',
      body: JSON.stringify({
        language,
        moisture_sensor_type: moistureType,
        moisture_prompt_answered: true,
        transport_rate_override_inr_km: transportRate ? parseFloat(transportRate) : null
      })
    });
    onUserUpdated(updated);
    setSavedMsg('Settings saved!');
    setTimeout(() => setSavedMsg(''), 2500);
    onRefresh();
  };

  const toggleSimulator = async () => {
    const next = !simEnabled;
    await apiFetch(`/simulator/toggle?enabled=${next}`, { method: 'POST' });
    setSimEnabled(next);
    onUserUpdated({ ...user, simulator_enabled: next });
    onRefresh();
  };

  const approveProposal = async (pid: string) => {
    const res = await apiFetch(`/admin/rules/approve/${pid}`, { method: 'POST' });
    setRules(res.rules);
  };

  const proposeCalibration = async () => {
    await apiFetch('/admin/rules/propose-calibration', { method: 'POST' });
    const r = await apiFetch('/admin/rules');
    setRules(r.rules);
  };

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-black text-stone-900 flex items-center gap-2">
            <SettingsIcon className="w-5 h-5 text-tomato-600" /> Farm & Sensor Settings
          </h2>
          {savedMsg && (
            <span className="text-xs font-bold text-leaf-700 flex items-center gap-1">
              <Check className="w-4 h-4" /> {savedMsg}
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div>
            <label className="font-bold text-stone-700 block mb-1">App & Voice Language</label>
            <select
              value={language}
              onChange={(e) => onChangeLanguage(e.target.value as Language)}
              className="w-full p-3 rounded-xl border border-stone-300"
            >
              <option value="en">English (en-IN)</option>
              <option value="kn">ಕನ್ನಡ (kn-IN)</option>
              <option value="hi">हिन्दी (hi-IN)</option>
            </select>
          </div>

          <div>
            <label className="font-bold text-stone-700 block mb-1">Moisture Sensor Type</label>
            <select
              value={moistureType}
              onChange={(e) => setMoistureType(e.target.value as any)}
              className="w-full p-3 rounded-xl border border-stone-300"
            >
              <option value="soil_preharvest">Pre-Harvest Soil Probe (Ignored in shelf-life)</option>
              <option value="none">None Attached</option>
              <option value="crate_surface_humidity">Crate-Surface Humidity Probe</option>
              <option value="unconfigured">Unconfigured (Prompt me)</option>
            </select>
          </div>

          <div>
            <label className="font-bold text-stone-700 block mb-1">Custom Transport Rate (₹/km, optional)</label>
            <input
              type="number"
              value={transportRate}
              onChange={(e) => setTransportRate(e.target.value)}
              placeholder="Default mandi flat/km rates"
              className="w-full p-3 rounded-xl border border-stone-300"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-stone-100">
          <div className="flex items-center gap-3">
            <Radio className="w-5 h-5 text-orange-600" />
            <div>
              <div className="text-sm font-bold text-stone-900 flex items-center gap-2">
                Demo Sensor Simulator <SourceBadge source="SIMULATED" />
              </div>
              <div className="text-xs text-stone-500">
                Switchable off anytime. Generates explicitly tagged SIMULATED readings when no ESP32 is connected.
              </div>
            </div>
          </div>
          <button
            onClick={toggleSimulator}
            className={`px-4 py-2.5 rounded-xl font-extrabold text-xs tap-target ${
              simEnabled ? 'bg-orange-600 text-white' : 'bg-stone-200 text-stone-800'
            }`}
          >
            {simEnabled ? 'Simulator ON (Tap to Stop)' : 'Simulator OFF (Tap to Start)'}
          </button>
        </div>

        <button
          onClick={saveSettings}
          className="px-6 py-3 rounded-xl bg-tomato-600 hover:bg-tomato-700 text-white font-extrabold text-sm tap-target"
        >
          Save Preferences
        </button>
      </div>

      {/* Linked Devices & Calibration */}
      <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm space-y-3">
        <h3 className="font-black text-stone-900 text-base flex items-center gap-2">
          <Cpu className="w-5 h-5 text-leaf-600" /> Registered ESP32 Devices & Offsets
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          {devices.map((d) => (
            <div key={d.device_id} className="p-3.5 rounded-xl border border-stone-200 bg-stone-50 space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-mono font-black text-stone-900">{d.device_id}</span>
                <span className="px-2 py-0.5 rounded-full bg-white border text-[10px] font-bold">{d.status}</span>
              </div>
              <div>Type: {d.sensor_type} · Linked Crate: <b>{d.crate_id || 'Unassigned'}</b></div>
              <div>Offsets: Temp {d.temp_offset}°C · RH {d.humidity_offset}% · Tare {d.weight_tare} kg</div>
            </div>
          ))}
        </div>
      </div>

      {/* Admin Panel (visible only to admin role) */}
      {user.role === 'admin' && (
        <div className="bg-white rounded-2xl border-2 border-purple-300 p-5 shadow-sm space-y-4">
          <h3 className="font-black text-purple-950 text-base flex items-center gap-2">
            <Shield className="w-5 h-5 text-purple-700" /> Admin Panel (Agronomist / Operator)
          </h3>
          {adminStats && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-purple-50">Farmers: <b>{adminStats.total_farmers}</b></div>
              <div className="p-3 rounded-xl bg-purple-50">Total Crates: <b>{adminStats.total_crates}</b></div>
              <div className="p-3 rounded-xl bg-purple-50">Sold: <b>{adminStats.total_sold_kg} kg</b></div>
              <div className="p-3 rounded-xl bg-purple-50">Outcomes: <b>{adminStats.total_outcomes}</b></div>
            </div>
          )}

          <div className="flex items-center justify-between">
            <div className="text-xs font-bold text-stone-700">
              Shelf-Life Rules v{rules?.version} ({rules?.calibration_note})
            </div>
            <button
              onClick={proposeCalibration}
              className="px-3.5 py-2 rounded-xl bg-purple-700 text-white font-bold text-xs"
            >
              Check Learning Calibration Proposals
            </button>
          </div>

          {(rules?.pending_adjustments || []).length > 0 && (
            <div className="space-y-2">
              {rules.pending_adjustments.map((p: any) => (
                <div key={p.proposal_id} className="p-3 rounded-xl bg-amber-50 border border-amber-300 flex items-center justify-between text-xs">
                  <div>
                    <b>{p.ripeness_stage}</b> → suggested multiplier <b>×{p.suggested_multiplier}</b> ({p.reason})
                  </div>
                  <button
                    onClick={() => approveProposal(p.proposal_id)}
                    className="px-3 py-1.5 rounded-lg bg-leaf-600 text-white font-bold"
                  >
                    Approve
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
