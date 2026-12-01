import React, { useEffect, useState } from 'react';
import { Settings as SettingsIcon, Shield, Cpu, Check, Radio, Trash2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { LANGUAGE_LABELS } from '../i18n';
import { SourceBadge } from '../components/SourceBadge';
import type { Language, UserProfile } from '../lib/types';

export const SettingsPage: React.FC<{
  user: UserProfile;
  language: Language;
  onChangeLanguage: (l: Language) => void;
  onUserUpdated: (u: UserProfile) => void;
  onRefresh: () => void;
}> = ({ user, language, onChangeLanguage, onUserUpdated, onRefresh }) => {
  const [moistureType, setMoistureType] = useState(user.moisture_sensor_type);
  const [transportRate, setTransportRate] = useState(String(user.transport_rate_override_inr_km || ''));
  const [profName, setProfName] = useState(user.name || '');
  const [profDistrict, setProfDistrict] = useState(user.district || '');
  const [profState, setProfState] = useState(user.state || 'Karnataka');
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [newMobile, setNewMobile] = useState('');
  const [mobileOtp, setMobileOtp] = useState('');
  const [mobileOtpBanner, setMobileOtpBanner] = useState('');
  const [mobileOtpSent, setMobileOtpSent] = useState(false);
  const [devices, setDevices] = useState<any[]>([]);
  const [testMode, setTestMode] = useState(false);
  const [rules, setRules] = useState<any>(null);
  const [newDevId, setNewDevId] = useState('');
  const [newDevToken, setNewDevToken] = useState('');
  const [savedMsg, setSavedMsg] = useState('');
  const [errMsg, setErrMsg] = useState('');

  // Editable assumptions
  const [rateKm, setRateKm] = useState('18');
  const [loadingCharge, setLoadingCharge] = useState('100');
  const [urgencyW, setUrgencyW] = useState('0.45');
  const [netW, setNetW] = useState('0.40');

  const loadSettingsData = async () => {
    try {
      const [fgRes, tmRes, rulRes] = await Promise.all([
        apiFetch('/fresh-guard/overview'),
        apiFetch('/settings/test-mode'),
        apiFetch('/settings/rules')
      ]);
      setDevices(fgRes.devices || []);
      setTestMode(Boolean(tmRes.enabled));
      setRules(rulRes.platform_rules || null);
      if (rulRes.platform_rules) {
        const sl = rulRes.platform_rules.smart_logistics?.assumptions || {};
        const opt = rulRes.platform_rules.harvest_optimizer?.weights || {};
        if (sl.default_rate_per_km_inr != null) setRateKm(String(sl.default_rate_per_km_inr));
        if (sl.default_loading_charge_inr != null) setLoadingCharge(String(sl.default_loading_charge_inr));
        if (opt.urgency_weight != null) setUrgencyW(String(opt.urgency_weight));
        if (opt.net_return_weight != null) setNetW(String(opt.net_return_weight));
      }
    } catch {
      // offline safe
    }
  };

  useEffect(() => {
    loadSettingsData();
  }, [user.role]);

  const savePreferences = async () => {
    setErrMsg('');
    try {
      const res = await apiFetch<{ user: UserProfile }>('/settings/profile', {
        method: 'PATCH',
        body: JSON.stringify({
          name: profName.trim() || user.name,
          district: profDistrict.trim() || user.district,
          state: profState.trim() || user.state,
          language,
          preferred_language: language,
          moisture_sensor_type: moistureType,
          moisture_prompt_answered: true,
          transport_rate_override_inr_km: transportRate ? parseFloat(transportRate) : null
        })
      });
      onUserUpdated(res.user);
      setSavedMsg('Your settings are saved!');
      setTimeout(() => setSavedMsg(''), 2500);
      onRefresh();
    } catch (e: any) {
      setErrMsg(e.message || 'Could not save your settings');
    }
  };

  const toggleTestMode = async (enable: boolean) => {
    setErrMsg('');
    try {
      const res = await apiFetch('/settings/test-mode?enabled=' + String(enable), { method: 'POST' });
      setTestMode(Boolean(res.enabled));
      setSavedMsg(res.message);
      onRefresh();
    } catch (e: any) {
      setErrMsg(e.message || 'Could not toggle Test Mode');
    }
  };

  const saveAdminRules = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rules) return;
    const updatedPlat = {
      ...rules,
      harvest_optimizer: {
        ...(rules.harvest_optimizer || {}),
        weights: {
          ...(rules.harvest_optimizer?.weights || {}),
          urgency_weight: parseFloat(urgencyW) || 0.45,
          net_return_weight: parseFloat(netW) || 0.4,
          demand_fit_weight: Math.max(0, Number((1 - (parseFloat(urgencyW) || 0.45) - (parseFloat(netW) || 0.4)).toFixed(2)))
        }
      },
      smart_logistics: {
        ...(rules.smart_logistics || {}),
        assumptions: {
          ...(rules.smart_logistics?.assumptions || {}),
          default_rate_per_km_inr: parseFloat(rateKm) || 18,
          default_loading_charge_inr: parseFloat(loadingCharge) || 100
        }
      }
    };
    await apiFetch('/settings/rules', {
      method: 'PUT',
      body: JSON.stringify({ platform_rules: updatedPlat })
    });
    setSavedMsg('Platform rules & logistics assumptions updated!');
    setTimeout(() => setSavedMsg(''), 2500);
    await loadSettingsData();
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrMsg('');
    try {
      const res = await apiFetch<{ message: string }>('/settings/change-password', {
        method: 'POST',
        body: JSON.stringify({ current_password: curPw, new_password: newPw, confirm_password: confirmPw })
      });
      setCurPw('');
      setNewPw('');
      setConfirmPw('');
      setSavedMsg(res.message || 'Password changed!');
    } catch (e: any) {
      setErrMsg(e.message || 'Could not change password');
    }
  };

  const handleRequestMobileOtp = async () => {
    setErrMsg('');
    try {
      const res = await apiFetch<{ banner?: string; dev_otp?: string; message?: string }>(
        '/settings/change-mobile/request-otp',
        { method: 'POST', body: JSON.stringify({ new_mobile_number: newMobile }) }
      );
      setMobileOtpSent(true);
      setMobileOtpBanner(res.banner ? `${res.banner}${res.dev_otp ? ` (OTP: ${res.dev_otp})` : ''}` : '');
      setSavedMsg(res.message || 'Code (OTP) sent.');
    } catch (e: any) {
      setErrMsg(e.message || 'Could not send code (OTP)');
    }
  };

  const handleVerifyMobileOtp = async () => {
    setErrMsg('');
    try {
      const res = await apiFetch<{ user: UserProfile }>('/settings/change-mobile/verify', {
        method: 'POST',
        body: JSON.stringify({ new_mobile_number: newMobile, otp: mobileOtp })
      });
      onUserUpdated(res.user);
      setNewMobile('');
      setMobileOtp('');
      setMobileOtpSent(false);
      setMobileOtpBanner('');
      setSavedMsg('Mobile number changed!');
    } catch (e: any) {
      setErrMsg(e.message || 'That code did not match');
    }
  };

  const registerNewDevice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newDevId.trim()) return;
    const res = await apiFetch('/fresh-guard/devices', {
      method: 'POST',
      body: JSON.stringify({ device_id: newDevId.trim(), sensor_type: 'DHT22+HX711' })
    });
    setNewDevToken(res.device_token_once);
    setNewDevId('');
    await loadSettingsData();
  };

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-[#14291D] flex items-center gap-2">
            <SettingsIcon className="w-5 h-5 text-[#1B9A46]" /> Your Profile, Sensor & Account Settings
          </h2>
          {savedMsg && (
            <span className="text-xs font-bold text-[#1B9A46] flex items-center gap-1">
              <Check className="w-4 h-4" /> {savedMsg}
            </span>
          )}
        </div>

        {errMsg && <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-semibold">{errMsg}</div>}

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div>
            <label className="font-semibold text-[#14291D] block mb-1">Your Full Name</label>
            <input
              type="text"
              value={profName}
              onChange={(e) => setProfName(e.target.value)}
              className="w-full p-3 rounded-xl border border-[#E5E7EB]"
            />
          </div>
          <div>
            <label className="font-semibold text-[#14291D] block mb-1">District</label>
            <input
              type="text"
              value={profDistrict}
              onChange={(e) => setProfDistrict(e.target.value)}
              className="w-full p-3 rounded-xl border border-[#E5E7EB]"
            />
          </div>
          <div>
            <label className="font-semibold text-[#14291D] block mb-1">State</label>
            <input
              type="text"
              value={profState}
              onChange={(e) => setProfState(e.target.value)}
              className="w-full p-3 rounded-xl border border-[#E5E7EB]"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div>
            <label className="font-semibold text-[#14291D] block mb-1">App & Voice Language</label>
            <select
              value={language}
              onChange={(e) => onChangeLanguage(e.target.value as Language)}
              className="w-full p-3 rounded-xl border border-[#E5E7EB]"
            >
              {(Object.keys(LANGUAGE_LABELS) as Language[]).map((code) => (
                <option key={code} value={code}>
                  {LANGUAGE_LABELS[code]} ({code})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="font-semibold text-[#14291D] block mb-1">Moisture Sensor Type</label>
            <select
              value={moistureType}
              onChange={(e) => setMoistureType(e.target.value as any)}
              className="w-full p-3 rounded-xl border border-[#E5E7EB]"
            >
              <option value="soil_preharvest">Soil Sensor (Isolated: pre-harvest, never in freshness)</option>
              <option value="none">None Attached</option>
              <option value="crate_surface_humidity">Crate-Surface Humidity Probe</option>
              <option value="unconfigured">Unconfigured (Prompt me)</option>
            </select>
          </div>

          <div>
            <label className="font-semibold text-[#14291D] block mb-1">Your Transport Cost (₹ per km, optional)</label>
            <input
              type="number"
              value={transportRate}
              onChange={(e) => setTransportRate(e.target.value)}
              placeholder="Leave blank to use standard rate"
              className="w-full p-3 rounded-xl border border-[#E5E7EB]"
            />
          </div>
        </div>

        <button
          onClick={savePreferences}
          className="px-6 py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm tap-target"
        >
          Save Settings
        </button>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-4 border-t border-[#E5E7EB] text-xs">
          <form onSubmit={handleChangePassword} className="space-y-2 p-4 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB]">
            <div className="font-bold text-sm text-[#14291D]">Change Password</div>
            <input type="password" value={curPw} onChange={(e) => setCurPw(e.target.value)} placeholder="Current password" className="w-full p-2.5 rounded-lg border border-[#E5E7EB] bg-white" required />
            <input type="password" value={newPw} onChange={(e) => setNewPw(e.target.value)} placeholder="New password (at least 8 characters)" className="w-full p-2.5 rounded-lg border border-[#E5E7EB] bg-white" required />
            <input type="password" value={confirmPw} onChange={(e) => setConfirmPw(e.target.value)} placeholder="Type new password again" className="w-full p-2.5 rounded-lg border border-[#E5E7EB] bg-white" required />
            <button type="submit" className="px-4 py-2 rounded-lg bg-[#14291D] text-white font-semibold">Save New Password</button>
          </form>

          <div className="space-y-2 p-4 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB]">
            <div className="font-bold text-sm text-[#14291D]">
              Change Mobile Number ({user.mobile_number || user.phone || 'Not set'})
            </div>
            {mobileOtpBanner && (
              <div className="p-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-900">{mobileOtpBanner}</div>
            )}
            <div className="flex gap-2">
              <input type="tel" value={newMobile} onChange={(e) => setNewMobile(e.target.value)} placeholder="New 10-digit mobile number" className="flex-1 p-2.5 rounded-lg border border-[#E5E7EB] bg-white" />
              <button type="button" onClick={() => void handleRequestMobileOtp()} className="px-3 py-2 rounded-lg bg-[#14291D] text-white font-semibold">Send Code</button>
            </div>
            {mobileOtpSent && (
              <div className="flex gap-2">
                <input type="text" maxLength={6} value={mobileOtp} onChange={(e) => setMobileOtp(e.target.value)} placeholder="6-digit code (OTP)" className="flex-1 p-2.5 rounded-lg border border-[#E5E7EB] bg-white font-mono" />
                <button type="button" onClick={() => void handleVerifyMobileOtp()} className="px-3 py-2 rounded-lg bg-[#1B9A46] text-white font-semibold">Check Code</button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ESP32 Devices */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-bold text-[#14291D] text-base flex items-center gap-2">
            <Cpu className="w-5 h-5 text-[#1B9A46]" /> Registered ESP32 Devices (Read-Only Sensor Bridge)
          </h3>
          {user.role !== 'buyer' && (
            <form onSubmit={registerNewDevice} className="flex gap-2 text-xs">
              <input
                value={newDevId}
                onChange={(e) => setNewDevId(e.target.value)}
                placeholder="New device ID (e.g. esp32-shed-2)"
                className="p-2 rounded-xl border border-[#E5E7EB]"
              />
              <button type="submit" className="px-3.5 py-2 rounded-xl bg-[#14291D] text-white font-semibold">
                Register Device
              </button>
            </form>
          )}
        </div>

        {newDevToken && (
          <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#1B9A46]/40 text-xs">
            One-time <code>X-Device-Token</code>: <b className="font-mono text-[#14291D]">{newDevToken}</b>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          {devices.map((d) => (
            <div key={d.device_id} className="p-3.5 rounded-xl border border-[#E5E7EB] bg-[#F4F9F5]/60 space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-mono font-bold text-[#14291D]">{d.device_id}</span>
                <span className="px-2 py-0.5 rounded-full bg-white border border-[#E5E7EB] text-[10px] font-bold">
                  {d.status}
                </span>
              </div>
              <div className="text-[#64748B]">
                Type: {d.sensor_type} · Linked Batch: <b className="text-[#14291D]">{d.batch_id || 'Unassigned'}</b>
              </div>
              <div className="text-[#64748B]">
                Last seen: {d.last_seen ? new Date(d.last_seen).toLocaleString() : 'Never'}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Admin Panel: TEST MODE & Editable Rules */}
      {user.role === 'admin' && (
        <div className="bg-white rounded-2xl border-2 border-[#1B9A46]/40 p-5 shadow-sm space-y-5">
          <h3 className="font-bold text-[#14291D] text-base flex items-center gap-2">
            <Shield className="w-5 h-5 text-[#1B9A46]" /> Admin Controls — TEST MODE & Editable Rules
          </h3>

          <div className="p-4 rounded-xl bg-amber-50 border border-amber-300 flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-1">
              <div className="text-sm font-bold text-[#14291D] flex items-center gap-2">
                <Radio className="w-4 h-4 text-orange-600" /> Admin TEST MODE (Demo Without Hardware)
                <SourceBadge source={testMode ? 'SIMULATED' : 'SAMPLE'} />
              </div>
              <p className="text-xs text-[#64748B]">
                Seeds SAMPLE batches, mandi prices, buyers, offers, vehicles, and a SIMULATED sensor feed written to a separate table (never into real sensor tables). One click removes all SAMPLE/SIMULATED data.
              </p>
            </div>
            <div className="flex gap-2">
              {!testMode ? (
                <button
                  onClick={() => toggleTestMode(true)}
                  className="px-4 py-2.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-xs tap-target"
                >
                  Enable TEST MODE & Seed Demo
                </button>
              ) : (
                <button
                  onClick={() => toggleTestMode(false)}
                  className="px-4 py-2.5 rounded-xl bg-red-600 hover:bg-red-700 text-white font-semibold text-xs flex items-center gap-1.5 tap-target"
                >
                  <Trash2 className="w-4 h-4" /> Disable & Purge All SAMPLE Data
                </button>
              )}
            </div>
          </div>

          <form onSubmit={saveAdminRules} className="space-y-3 text-xs">
            <div className="font-bold text-sm text-[#14291D]">
              Editable Rules Config ({rules?.source || 'TO BE VERIFIED against ICAR/NHB guidance'})
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <label className="font-semibold text-[#64748B]">Optimizer Urgency Weight</label>
                <input type="number" step="0.05" min="0" max="1" value={urgencyW} onChange={(e) => setUrgencyW(e.target.value)} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
              </div>
              <div>
                <label className="font-semibold text-[#64748B]">Optimizer Net-Return Weight</label>
                <input type="number" step="0.05" min="0" max="1" value={netW} onChange={(e) => setNetW(e.target.value)} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
              </div>
              <div>
                <label className="font-semibold text-[#64748B]">Logistics Rate (₹/km)</label>
                <input type="number" step="0.5" value={rateKm} onChange={(e) => setRateKm(e.target.value)} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
              </div>
              <div>
                <label className="font-semibold text-[#64748B]">Loading Charge (₹)</label>
                <input type="number" step="10" value={loadingCharge} onChange={(e) => setLoadingCharge(e.target.value)} className="mt-1 w-full p-2 rounded-xl border border-[#E5E7EB]" />
              </div>
            </div>
            <button type="submit" className="px-4 py-2.5 rounded-xl bg-[#14291D] text-white font-semibold">
              Save Editable Rules
            </button>
          </form>
        </div>
      )}
    </div>
  );
};
