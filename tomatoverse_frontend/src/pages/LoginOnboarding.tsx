import React, { useEffect, useState } from 'react';
import {
  Eye,
  EyeOff,
  Sprout,
  ShoppingBag,
  Languages,
  ArrowLeft,
  ShieldCheck,
  KeyRound,
  AlertCircle
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { apiFetch, setStoredToken } from '../lib/api';
import { LANGUAGE_LABELS } from '../i18n';
import type { Language, UserProfile } from '../lib/types';

interface Props {
  language: Language;
  onLanguageChange: (lang: Language) => void;
  onAuthenticated: (token: string, user: UserProfile) => void;
  legacySetupUser?: UserProfile | null;
  onLegacySetupComplete?: (user: UserProfile) => void;
  onLogout?: () => void;
}

const FALLBACK_INDIAN_STATES = [
  'Andhra Pradesh',
  'Arunachal Pradesh',
  'Assam',
  'Bihar',
  'Chhattisgarh',
  'Goa',
  'Gujarat',
  'Haryana',
  'Himachal Pradesh',
  'Jharkhand',
  'Karnataka',
  'Kerala',
  'Madhya Pradesh',
  'Maharashtra',
  'Manipur',
  'Meghalaya',
  'Mizoram',
  'Nagaland',
  'Odisha',
  'Punjab',
  'Rajasthan',
  'Sikkim',
  'Tamil Nadu',
  'Telangana',
  'Tripura',
  'Uttar Pradesh',
  'Uttarakhand',
  'West Bengal',
  'Andaman and Nicobar Islands',
  'Chandigarh',
  'Dadra and Nagar Haveli and Daman and Diu',
  'Delhi',
  'Jammu and Kashmir',
  'Ladakh',
  'Lakshadweep',
  'Puducherry'
];

function normalizeMobileClient(raw: string): string | null {
  const cleaned = raw.replace(/[\s\-()]/g, '');
  let digits = cleaned;
  if (digits.startsWith('+91')) digits = digits.slice(3);
  else if (digits.startsWith('91') && digits.length === 12) digits = digits.slice(2);
  else if (digits.startsWith('0') && digits.length === 11) digits = digits.slice(1);
  if (!/^\d{10}$/.test(digits)) return null;
  return digits;
}

function validatePasswordClient(pw: string): boolean {
  if (pw.length < 8) return false;
  if (/^\d+$/.test(pw)) return false;
  if (!/[A-Za-z]/.test(pw)) return false;
  return true;
}

export default function LoginOnboarding({
  language,
  onLanguageChange,
  onAuthenticated,
  legacySetupUser,
  onLegacySetupComplete,
  onLogout
}: Props) {
  const { t } = useTranslation();
  const [role, setRole] = useState<'farmer' | 'buyer'>('farmer');
  const [mode, setMode] = useState<'login' | 'register' | 'forgot'>('login');

  // States list
  const [indianStates, setIndianStates] = useState<string[]>(FALLBACK_INDIAN_STATES);

  // Login fields
  const [loginMobile, setLoginMobile] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [showLoginPw, setShowLoginPw] = useState(false);

  // Registration fields
  const [fullName, setFullName] = useState('');
  const [regMobile, setRegMobile] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regConfirmPassword, setRegConfirmPassword] = useState('');
  const [showRegPw, setShowRegPw] = useState(false);
  const [showRegConfirmPw, setShowRegConfirmPw] = useState(false);
  const [district, setDistrict] = useState('');
  const [stateName, setStateName] = useState('Karnataka');

  // Forgot password fields
  const [forgotStep, setForgotStep] = useState<'request' | 'verify' | 'reset'>('request');
  const [forgotMobile, setForgotMobile] = useState('');
  const [forgotOtp, setForgotOtp] = useState('');
  const [forgotNewPw, setForgotNewPw] = useState('');
  const [forgotConfirmPw, setForgotConfirmPw] = useState('');
  const [showForgotPw, setShowForgotPw] = useState(false);
  const [smsBanner, setSmsBanner] = useState<string | null>(null);
  const [devOtpHint, setDevOtpHint] = useState<string | null>(null);

  // Legacy setup fields
  const [legacyMobile, setLegacyMobile] = useState('');
  const [legacyPassword, setLegacyPassword] = useState('');
  const [legacyConfirmPassword, setLegacyConfirmPassword] = useState('');
  const [showLegacyPw, setShowLegacyPw] = useState(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<{ states: string[] }>('/auth/states')
      .then((res) => {
        if (Array.isArray(res.states) && res.states.length > 0) {
          setIndianStates(res.states);
        }
      })
      .catch(() => {});
  }, []);

  const roleLabel = role === 'farmer' ? t('roleFarmerTitle') : t('roleBuyerTitle');

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    const mobile = normalizeMobileClient(loginMobile);
    if (!mobile) {
      setError(t('errInvalidMobile'));
      return;
    }
    if (!loginPassword) {
      setError(t('errRequiredFields'));
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch<{ access_token: string; user: UserProfile }>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({
          mobile_number: mobile,
          password: loginPassword,
          role
        })
      });
      setStoredToken(res.access_token);
      onAuthenticated(res.access_token, res.user);
    } catch (err: any) {
      setError(err?.message || 'Could not sign in. Please check your mobile number and password.');
    } finally {
      setBusy(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    const mobile = normalizeMobileClient(regMobile);
    if (!fullName.trim() || !district.trim() || !stateName.trim()) {
      setError(t('errRequiredFields'));
      return;
    }
    if (!mobile) {
      setError(t('errInvalidMobile'));
      return;
    }
    if (!validatePasswordClient(regPassword)) {
      setError(t('errPasswordStrength'));
      return;
    }
    if (regPassword !== regConfirmPassword) {
      setError(t('errPasswordMatch'));
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch<{ access_token: string; user: UserProfile }>('/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          full_name: fullName.trim(),
          mobile_number: mobile,
          password: regPassword,
          confirm_password: regConfirmPassword,
          district: district.trim(),
          state: stateName,
          role,
          preferred_language: language
        })
      });
      setStoredToken(res.access_token);
      onAuthenticated(res.access_token, res.user);
    } catch (err: any) {
      setError(err?.message || 'Could not create your account. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const handleForgotRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    const mobile = normalizeMobileClient(forgotMobile);
    if (!mobile) {
      setError(t('errInvalidMobile'));
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch<{
        sent: boolean;
        banner?: string | null;
        dev_otp?: string | null;
        message: string;
      }>('/auth/forgot-password/request', {
        method: 'POST',
        body: JSON.stringify({ mobile_number: mobile })
      });
      setSmsBanner(res.banner || null);
      setDevOtpHint(res.dev_otp || null);
      setSuccessMsg(res.message);
      setForgotStep('verify');
    } catch (err: any) {
      setError(err?.message || 'Could not send code (OTP). Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const handleForgotVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    const mobile = normalizeMobileClient(forgotMobile);
    if (!mobile || !/^\d{6}$/.test(forgotOtp.trim())) {
      setError('Please enter the 6-digit code (OTP).');
      return;
    }
    setBusy(true);
    try {
      await apiFetch('/auth/forgot-password/verify', {
        method: 'POST',
        body: JSON.stringify({ mobile_number: mobile, otp: forgotOtp.trim() })
      });
      setForgotStep('reset');
      setSuccessMsg('Code checked! Now choose your new password.');
    } catch (err: any) {
      setError(err?.message || 'That code did not match. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const handleForgotReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const mobile = normalizeMobileClient(forgotMobile);
    if (!mobile) {
      setError(t('errInvalidMobile'));
      return;
    }
    if (!validatePasswordClient(forgotNewPw)) {
      setError(t('errPasswordStrength'));
      return;
    }
    if (forgotNewPw !== forgotConfirmPw) {
      setError(t('errPasswordMatch'));
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch<{ message: string }>('/auth/forgot-password/reset', {
        method: 'POST',
        body: JSON.stringify({
          mobile_number: mobile,
          otp: forgotOtp.trim(),
          new_password: forgotNewPw,
          confirm_password: forgotConfirmPw
        })
      });
      setSuccessMsg(res.message || 'Password changed! Please sign in now.');
      setMode('login');
      setForgotStep('request');
      setLoginMobile(mobile);
      setForgotOtp('');
      setForgotNewPw('');
      setForgotConfirmPw('');
      setDevOtpHint(null);
      setSmsBanner(null);
    } catch (err: any) {
      setError(err?.message || 'Could not reset password. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const handleLegacySetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const mobile = normalizeMobileClient(legacyMobile);
    if (!mobile) {
      setError(t('errInvalidMobile'));
      return;
    }
    if (!validatePasswordClient(legacyPassword)) {
      setError(t('errPasswordStrength'));
      return;
    }
    if (legacyPassword !== legacyConfirmPassword) {
      setError(t('errPasswordMatch'));
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch<{ user: UserProfile }>('/auth/complete-legacy-setup', {
        method: 'POST',
        body: JSON.stringify({
          mobile_number: mobile,
          password: legacyPassword,
          confirm_password: legacyConfirmPassword
        })
      });
      onLegacySetupComplete?.(res.user);
    } catch (err: any) {
      setError(err?.message || 'Could not save mobile number. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  if (legacySetupUser) {
    return (
      <div className="min-h-screen bg-[#F4F9F5] flex items-center justify-center p-4">
        <div className="w-full max-w-md bg-white border border-[#E5E7EB] rounded-2xl shadow-xl p-6 sm:p-8 space-y-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-10 h-10 rounded-xl bg-[#14291D] text-white flex items-center justify-center">
                <Sprout className="w-5 h-5 text-[#4ADE80]" />
              </div>
              <span className="font-bold text-lg tracking-tight text-[#14291D]">{t('appName')}</span>
            </div>
            {onLogout && (
              <button
                type="button"
                onClick={onLogout}
                className="text-xs font-semibold text-gray-500 hover:text-gray-800"
              >
                {t('logout')}
              </button>
            )}
          </div>

          <div className="rounded-xl bg-amber-50 border border-amber-200 p-3.5 flex items-start gap-2.5">
            <ShieldCheck className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" />
            <div className="text-xs text-amber-900 space-y-1">
              <div className="font-bold">Finish Setting Up Your Account</div>
              <div>
                Welcome, <span className="font-semibold">{legacySetupUser.name}</span>. Add your 10-digit mobile number and set a password to protect your account.
              </div>
            </div>
          </div>

          {error && (
            <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-xs text-red-700 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleLegacySetup} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('mobileLabel')}</label>
              <input
                type="tel"
                inputMode="numeric"
                value={legacyMobile}
                onChange={(e) => setLegacyMobile(e.target.value)}
                placeholder={t('mobilePlaceholder')}
                className="w-full rounded-xl border border-gray-300 px-3.5 py-2.5 text-sm focus:border-[#1B9A46] focus:outline-none"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('passwordLabel')}</label>
              <div className="relative">
                <input
                  type={showLegacyPw ? 'text' : 'password'}
                  value={legacyPassword}
                  onChange={(e) => setLegacyPassword(e.target.value)}
                  placeholder={t('passwordPlaceholder')}
                  className="w-full rounded-xl border border-gray-300 px-3.5 py-2.5 pr-10 text-sm focus:border-[#1B9A46] focus:outline-none"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowLegacyPw((v) => !v)}
                  className="absolute inset-y-0 right-3 flex items-center text-gray-500"
                  aria-label="Toggle password visibility"
                >
                  {showLegacyPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('confirmPasswordLabel')}</label>
              <input
                type={showLegacyPw ? 'text' : 'password'}
                value={legacyConfirmPassword}
                onChange={(e) => setLegacyConfirmPassword(e.target.value)}
                placeholder={t('confirmPasswordPlaceholder')}
                className="w-full rounded-xl border border-gray-300 px-3.5 py-2.5 text-sm focus:border-[#1B9A46] focus:outline-none"
                required
              />
            </div>

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold py-2.5 text-sm transition disabled:opacity-50"
            >
              {busy ? t('creatingAccount') : t('save')}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F4F9F5] flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white border border-[#E5E7EB] rounded-2xl shadow-xl p-6 sm:p-8 space-y-5">
        {/* Top Branding + Language Switcher */}
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-10 h-10 rounded-xl bg-[#14291D] text-white flex items-center justify-center shadow-sm">
              <Sprout className="w-5 h-5 text-[#4ADE80]" />
            </div>
            <span className="font-extrabold text-xl tracking-tight text-[#14291D]">{t('appName')}</span>
          </div>

          <div className="flex items-center gap-1.5 border border-[#E5E7EB] rounded-lg px-2 py-1 bg-[#F4F9F5]">
            <Languages className="w-3.5 h-3.5 text-[#14291D]" />
            <select
              aria-label="Language"
              value={language}
              onChange={(e) => onLanguageChange(e.target.value as Language)}
              className="text-xs font-semibold text-[#14291D] bg-transparent focus:outline-none cursor-pointer"
            >
              {(Object.keys(LANGUAGE_LABELS) as Language[]).map((code) => (
                <option key={code} value={code}>
                  {LANGUAGE_LABELS[code]}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Role Selector (Two Large Role Cards) */}
        {mode !== 'forgot' && (
          <div className="space-y-2.5">
            <div className="text-xs font-bold uppercase tracking-wider text-gray-500">
              {t('selectRoleTitle')}
            </div>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => {
                  setRole('farmer');
                  setError(null);
                }}
                className={`rounded-xl border-2 p-3.5 text-left transition flex flex-col gap-1.5 ${
                  role === 'farmer'
                    ? 'border-[#1B9A46] bg-emerald-50 text-[#14291D] shadow-sm'
                    : 'border-[#E5E7EB] bg-white text-gray-600 hover:border-gray-300'
                }`}
              >
                <div className="flex items-center justify-between">
                  <Sprout className={`w-5 h-5 ${role === 'farmer' ? 'text-[#1B9A46]' : 'text-gray-400'}`} />
                  {role === 'farmer' && (
                    <span className="w-2.5 h-2.5 rounded-full bg-[#1B9A46]" />
                  )}
                </div>
                <div className="font-bold text-sm">{t('roleFarmerTitle')}</div>
                <div className="text-[11px] opacity-80">{t('roleFarmerSub')}</div>
              </button>

              <button
                type="button"
                onClick={() => {
                  setRole('buyer');
                  setError(null);
                }}
                className={`rounded-xl border-2 p-3.5 text-left transition flex flex-col gap-1.5 ${
                  role === 'buyer'
                    ? 'border-[#1B9A46] bg-emerald-50 text-[#14291D] shadow-sm'
                    : 'border-[#E5E7EB] bg-white text-gray-600 hover:border-gray-300'
                }`}
              >
                <div className="flex items-center justify-between">
                  <ShoppingBag className={`w-5 h-5 ${role === 'buyer' ? 'text-[#1B9A46]' : 'text-gray-400'}`} />
                  {role === 'buyer' && (
                    <span className="w-2.5 h-2.5 rounded-full bg-[#1B9A46]" />
                  )}
                </div>
                <div className="font-bold text-sm">{t('roleBuyerTitle')}</div>
                <div className="text-[11px] opacity-80">{t('roleBuyerSub')}</div>
              </button>
            </div>

            <div className="rounded-lg bg-[#14291D] text-white px-3 py-2 text-xs font-semibold flex items-center justify-between">
              <span>
                {mode === 'login' ? t('loggingInAs') : t('registeringAs')}: {roleLabel}
              </span>
              <span className="text-[#4ADE80] uppercase text-[10px] tracking-wider">{role}</span>
            </div>
          </div>
        )}

        {/* Mode Tabs: Login / Create Account */}
        {mode !== 'forgot' && (
          <div className="grid grid-cols-2 rounded-xl bg-gray-100 p-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setError(null);
              }}
              className={`rounded-lg py-2 transition ${
                mode === 'login' ? 'bg-white text-[#14291D] shadow-sm' : 'text-gray-600'
              }`}
            >
              {t('loginTab')}
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setError(null);
              }}
              className={`rounded-lg py-2 transition ${
                mode === 'register' ? 'bg-white text-[#14291D] shadow-sm' : 'text-gray-600'
              }`}
            >
              {t('createAccountTab')}
            </button>
          </div>
        )}

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-xs text-red-700 flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {successMsg && (
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3.5 py-2.5 text-xs text-emerald-800">
            {successMsg}
          </div>
        )}

        {/* LOGIN FORM */}
        {mode === 'login' && (
          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('mobileLabel')}</label>
              <input
                type="tel"
                inputMode="numeric"
                value={loginMobile}
                onChange={(e) => setLoginMobile(e.target.value)}
                placeholder={t('mobilePlaceholder')}
                className="w-full rounded-xl border border-gray-300 px-3.5 py-2.5 text-sm focus:border-[#1B9A46] focus:outline-none"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('passwordLabel')}</label>
              <div className="relative">
                <input
                  type={showLoginPw ? 'text' : 'password'}
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  placeholder={t('passwordPlaceholder')}
                  className="w-full rounded-xl border border-gray-300 px-3.5 py-2.5 pr-10 text-sm focus:border-[#1B9A46] focus:outline-none"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowLoginPw((v) => !v)}
                  className="absolute inset-y-0 right-3 flex items-center text-gray-500 hover:text-gray-700"
                  aria-label="Toggle password visibility"
                >
                  {showLoginPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold py-2.5 text-sm transition disabled:opacity-50"
            >
              {busy ? t('signingIn') : `${t('loginBtn')} (${roleLabel})`}
            </button>

            <div className="flex items-center justify-between pt-1 text-xs">
              <button
                type="button"
                onClick={() => {
                  setMode('forgot');
                  setForgotStep('request');
                  setForgotMobile(loginMobile);
                  setError(null);
                  setSuccessMsg(null);
                }}
                className="font-semibold text-[#1B9A46] hover:underline"
              >
                {t('forgotPasswordLink')}
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setError(null);
                }}
                className="font-semibold text-gray-600 hover:text-[#14291D]"
              >
                {t('createAccountTab')}
              </button>
            </div>
          </form>
        )}

        {/* CREATE ACCOUNT FORM */}
        {mode === 'register' && (
          <form onSubmit={handleRegister} className="space-y-3.5">
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('fullNameLabel')}</label>
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder={t('fullNamePlaceholder')}
                className="w-full rounded-xl border border-gray-300 px-3.5 py-2 text-sm focus:border-[#1B9A46] focus:outline-none"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('mobileLabel')}</label>
              <input
                type="tel"
                inputMode="numeric"
                value={regMobile}
                onChange={(e) => setRegMobile(e.target.value)}
                placeholder={t('mobilePlaceholder')}
                className="w-full rounded-xl border border-gray-300 px-3.5 py-2 text-sm focus:border-[#1B9A46] focus:outline-none"
                required
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-gray-700 mb-1">{t('districtLabel')}</label>
                <input
                  type="text"
                  value={district}
                  onChange={(e) => setDistrict(e.target.value)}
                  placeholder={t('districtPlaceholder')}
                  className="w-full rounded-xl border border-gray-300 px-3.5 py-2 text-sm focus:border-[#1B9A46] focus:outline-none"
                  required
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-gray-700 mb-1">{t('stateLabel')}</label>
                <select
                  value={stateName}
                  onChange={(e) => setStateName(e.target.value)}
                  className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm bg-white focus:border-[#1B9A46] focus:outline-none"
                  required
                >
                  {indianStates.map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('accountRoleLabel')}</label>
              <div className="w-full rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs font-bold text-[#14291D]">
                {role === 'farmer'
                  ? `${t('roleFarmerTitle')} (${t('roleFarmerSub')})`
                  : `${t('roleBuyerTitle')} (${t('roleBuyerSub')})`}
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('passwordLabel')}</label>
              <div className="relative">
                <input
                  type={showRegPw ? 'text' : 'password'}
                  value={regPassword}
                  onChange={(e) => setRegPassword(e.target.value)}
                  placeholder={t('passwordPlaceholder')}
                  className="w-full rounded-xl border border-gray-300 px-3.5 py-2 pr-10 text-sm focus:border-[#1B9A46] focus:outline-none"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowRegPw((v) => !v)}
                  className="absolute inset-y-0 right-3 flex items-center text-gray-500"
                  aria-label="Toggle password visibility"
                >
                  {showRegPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">{t('confirmPasswordLabel')}</label>
              <div className="relative">
                <input
                  type={showRegConfirmPw ? 'text' : 'password'}
                  value={regConfirmPassword}
                  onChange={(e) => setRegConfirmPassword(e.target.value)}
                  placeholder={t('confirmPasswordPlaceholder')}
                  className="w-full rounded-xl border border-gray-300 px-3.5 py-2 pr-10 text-sm focus:border-[#1B9A46] focus:outline-none"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowRegConfirmPw((v) => !v)}
                  className="absolute inset-y-0 right-3 flex items-center text-gray-500"
                  aria-label="Toggle confirm password visibility"
                >
                  {showRegConfirmPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold py-2.5 text-sm transition disabled:opacity-50"
            >
              {busy ? t('creatingAccount') : t('createAccountBtn')}
            </button>
          </form>
        )}

        {/* FORGOT PASSWORD OTP FLOW */}
        {mode === 'forgot' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 font-bold text-sm text-[#14291D]">
                <KeyRound className="w-4 h-4 text-[#1B9A46]" />
                <span>{t('forgotTitle')}</span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError(null);
                  setSuccessMsg(null);
                }}
                className="text-xs font-semibold text-gray-500 hover:text-[#14291D] inline-flex items-center gap-1"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                {t('backToLogin')}
              </button>
            </div>

            {smsBanner && (
              <div className="rounded-xl bg-amber-50 border border-amber-300 p-3 text-xs text-amber-900 space-y-1">
                <div className="font-bold">{smsBanner}</div>
                {devOtpHint && (
                  <div>
                    Dev OTP: <span className="font-mono font-bold text-sm">{devOtpHint}</span>
                  </div>
                )}
              </div>
            )}

            {forgotStep === 'request' && (
              <form onSubmit={handleForgotRequest} className="space-y-3">
                <div>
                  <label className="block text-xs font-semibold text-gray-700 mb-1">{t('mobileLabel')}</label>
                  <input
                    type="tel"
                    inputMode="numeric"
                    value={forgotMobile}
                    onChange={(e) => setForgotMobile(e.target.value)}
                    placeholder={t('mobilePlaceholder')}
                    className="w-full rounded-xl border border-gray-300 px-3.5 py-2.5 text-sm focus:border-[#1B9A46] focus:outline-none"
                    required
                  />
                </div>
                <button
                  type="submit"
                  disabled={busy}
                  className="w-full rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold py-2.5 text-sm"
                >
                  {t('sendOtpBtn')}
                </button>
              </form>
            )}

            {forgotStep === 'verify' && (
              <form onSubmit={handleForgotVerify} className="space-y-3">
                <div>
                  <label className="block text-xs font-semibold text-gray-700 mb-1">{t('otpLabel')}</label>
                  <input
                    type="text"
                    inputMode="numeric"
                    maxLength={6}
                    value={forgotOtp}
                    onChange={(e) => setForgotOtp(e.target.value)}
                    placeholder="123456"
                    className="w-full rounded-xl border border-gray-300 px-3.5 py-2.5 text-sm font-mono tracking-widest focus:border-[#1B9A46] focus:outline-none"
                    required
                  />
                </div>
                <button
                  type="submit"
                  disabled={busy}
                  className="w-full rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold py-2.5 text-sm"
                >
                  {t('verifyOtpBtn')}
                </button>
              </form>
            )}

            {forgotStep === 'reset' && (
              <form onSubmit={handleForgotReset} className="space-y-3">
                <div>
                  <label className="block text-xs font-semibold text-gray-700 mb-1">{t('newPasswordLabel')}</label>
                  <div className="relative">
                    <input
                      type={showForgotPw ? 'text' : 'password'}
                      value={forgotNewPw}
                      onChange={(e) => setForgotNewPw(e.target.value)}
                      placeholder={t('passwordPlaceholder')}
                      className="w-full rounded-xl border border-gray-300 px-3.5 py-2.5 pr-10 text-sm focus:border-[#1B9A46] focus:outline-none"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowForgotPw((v) => !v)}
                      className="absolute inset-y-0 right-3 flex items-center text-gray-500"
                    >
                      {showForgotPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-gray-700 mb-1">{t('confirmPasswordLabel')}</label>
                  <input
                    type={showForgotPw ? 'text' : 'password'}
                    value={forgotConfirmPw}
                    onChange={(e) => setForgotConfirmPw(e.target.value)}
                    placeholder={t('confirmPasswordPlaceholder')}
                    className="w-full rounded-xl border border-gray-300 px-3.5 py-2.5 text-sm focus:border-[#1B9A46] focus:outline-none"
                    required
                  />
                </div>
                <button
                  type="submit"
                  disabled={busy}
                  className="w-full rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold py-2.5 text-sm"
                >
                  {t('resetPasswordBtn')}
                </button>
              </form>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
