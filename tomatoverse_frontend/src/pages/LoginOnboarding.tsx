import React, { useState } from 'react';
import { Phone, Mail, Lock, User, MapPin, ArrowRight, CheckCircle2, Radio, KeyRound } from 'lucide-react';
import { apiFetch, setStoredToken } from '../lib/api';
import { useT } from '../i18n';
import type { Language, UserProfile } from '../lib/types';

export const LoginOnboarding: React.FC<{
  language: Language;
  onChangeLanguage: (l: Language) => void;
  onAuthenticated: (user: UserProfile) => void;
}> = ({ language, onChangeLanguage, onAuthenticated }) => {
  const t = useT(language);
  const [tab, setTab] = useState<'signup' | 'login' | 'phone'>('login');

  // Email + Password (Sign In / Create Account)
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  // Phone + OTP
  const [phone, setPhone] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [otp, setOtp] = useState('');
  const [otpHint, setOtpHint] = useState<string | null>(null);

  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  // 4-step Farmer Profile Onboarding after account creation
  const [onboardingUser, setOnboardingUser] = useState<UserProfile | null>(null);
  const [step, setStep] = useState(1);
  const [name, setName] = useState('');
  const [village, setVillage] = useState('');
  const [district, setDistrict] = useState('Mysuru');
  const [defaultMarket, setDefaultMarket] = useState('mysuru_apmc');

  const handleEmailAuth = async (e: React.FormEvent, isSignup: boolean) => {
    e.preventDefault();
    setError('');
    if (isSignup && !fullName.trim()) {
      setError('Please enter your full name to create an account.');
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch('/auth/email', {
        method: 'POST',
        body: JSON.stringify({
          email: email.trim(),
          password,
          name: isSignup ? fullName.trim() : undefined,
          is_signup: isSignup
        })
      });
      setStoredToken(res.access_token);
      if (!res.user.onboarding_complete) {
        setName(res.user.name || fullName.trim() || '');
        setOnboardingUser(res.user);
      } else {
        onAuthenticated(res.user);
      }
    } catch (e: any) {
      setError(e.message || 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (phone.trim().length < 10) {
      setError('Please enter a valid 10-digit mobile number (e.g. +919845000222).');
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch('/auth/phone/request-otp', {
        method: 'POST',
        body: JSON.stringify({ phone: phone.trim() })
      });
      setOtpSent(true);
      setOtpHint(res.demo_otp_hint || null);
    } catch (e: any) {
      setError(e.message || 'Failed to send OTP');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await apiFetch('/auth/phone/verify-otp', {
        method: 'POST',
        body: JSON.stringify({ phone: phone.trim(), otp: otp.trim() })
      });
      setStoredToken(res.access_token);
      if (!res.user.onboarding_complete) {
        setOnboardingUser(res.user);
      } else {
        onAuthenticated(res.user);
      }
    } catch (e: any) {
      setError(e.message || 'Invalid OTP');
    } finally {
      setLoading(false);
    }
  };

  const finishOnboarding = async () => {
    if (!onboardingUser) return;
    setError('');
    setLoading(true);
    try {
      const updated = await apiFetch<UserProfile>('/me/onboarding', {
        method: 'PATCH',
        body: JSON.stringify({
          language,
          name: name.trim() || onboardingUser.name || 'Farmer',
          village: village.trim() || 'Mysuru',
          district: district.trim() || 'Mysuru',
          default_market_id: defaultMarket,
          onboarding_complete: true
        })
      });
      onAuthenticated(updated);
    } catch (e: any) {
      setError(e.message || 'Could not save profile');
    } finally {
      setLoading(false);
    }
  };

  if (onboardingUser) {
    return (
      <div className="min-h-screen bg-[#F4F9F5] flex items-center justify-center p-4">
        <div className="max-w-md w-full bg-white rounded-2xl shadow-lg border border-[#E5E7EB] p-6 sm:p-8 space-y-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-[#1B9A46]">
              Account Setup · Step {step} of 4
            </span>
            <div className="flex gap-1.5">
              {[1, 2, 3, 4].map((s) => (
                <div key={s} className={`h-2 w-7 rounded-full ${s <= step ? 'bg-[#1B9A46]' : 'bg-gray-200'}`} />
              ))}
            </div>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs font-semibold text-red-700">{error}</div>
          )}

          {step === 1 && (
            <div className="space-y-3">
              <h2 className="text-xl font-bold text-[#14291D]">1. Choose Preferred Language</h2>
              <div className="grid grid-cols-1 gap-2.5">
                {[
                  { id: 'kn', title: 'ಕನ್ನಡ (Kannada)' },
                  { id: 'en', title: 'English (India)' },
                  { id: 'hi', title: 'हिन्दी (Hindi)' }
                ].map((l) => (
                  <button
                    key={l.id}
                    type="button"
                    onClick={() => onChangeLanguage(l.id as Language)}
                    className={`p-3.5 rounded-xl border text-left font-semibold text-sm transition tap-target ${
                      language === l.id
                        ? 'border-[#1B9A46] bg-[#F4F9F5] text-[#14291D]'
                        : 'border-[#E5E7EB] text-[#64748B] hover:bg-gray-50'
                    }`}
                  >
                    {l.title}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={() => setStep(2)}
                className="w-full py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold flex items-center justify-center gap-2 tap-target"
              >
                Continue <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-3">
              <h2 className="text-xl font-bold text-[#14291D]">2. Farmer & Location Details</h2>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Farmer Full Name"
                className="w-full p-3 rounded-xl border border-[#E5E7EB] text-sm focus:outline-none focus:ring-2 focus:ring-[#1B9A46]"
              />
              <input
                value={village}
                onChange={(e) => setVillage(e.target.value)}
                placeholder="Village (e.g. Varuna)"
                className="w-full p-3 rounded-xl border border-[#E5E7EB] text-sm focus:outline-none focus:ring-2 focus:ring-[#1B9A46]"
              />
              <input
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
                placeholder="District (e.g. Mysuru)"
                className="w-full p-3 rounded-xl border border-[#E5E7EB] text-sm focus:outline-none focus:ring-2 focus:ring-[#1B9A46]"
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setStep(1)}
                  className="px-4 py-3 rounded-xl border border-[#E5E7EB] text-sm font-semibold text-[#64748B]"
                >
                  Back
                </button>
                <button
                  type="button"
                  onClick={() => setStep(3)}
                  className="flex-1 py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold tap-target"
                >
                  Continue
                </button>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-3">
              <h2 className="text-xl font-bold text-[#14291D]">3. Default Mandi / Market</h2>
              {[
                { id: 'mysuru_apmc', name: 'Mysuru APMC (Bandipalya)' },
                { id: 'local_mandi', name: 'Local Village Mandi' },
                { id: 'mandya_apmc', name: 'Mandya APMC' },
                { id: 'bengaluru_yeshwanthpur', name: 'Bengaluru Yeshwanthpur' }
              ].map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setDefaultMarket(m.id)}
                  className={`w-full p-3.5 rounded-xl border text-left font-semibold text-sm tap-target ${
                    defaultMarket === m.id
                      ? 'border-[#1B9A46] bg-[#F4F9F5] text-[#14291D]'
                      : 'border-[#E5E7EB] text-[#64748B]'
                  }`}
                >
                  {m.name}
                </button>
              ))}
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setStep(2)}
                  className="px-4 py-3 rounded-xl border border-[#E5E7EB] text-sm font-semibold text-[#64748B]"
                >
                  Back
                </button>
                <button
                  type="button"
                  onClick={() => setStep(4)}
                  className="flex-1 py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold tap-target"
                >
                  Continue
                </button>
              </div>
            </div>
          )}

          {step === 4 && (
            <div className="space-y-4">
              <h2 className="text-xl font-bold text-[#14291D]">4. Ready to Enter Dashboard</h2>
              <p className="text-sm text-[#64748B]">
                Your account is verified. Once inside, add your tomato crates or connect your ESP32 crate sensor node.
              </p>
              <button
                type="button"
                disabled={loading}
                onClick={finishOnboarding}
                className="w-full py-3.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold tap-target"
              >
                {loading ? 'Saving Profile...' : 'Enter TOMATOVERSE Portal'}
              </button>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F4F9F5] flex items-center justify-center p-4 sm:p-6">
      <div className="max-w-5xl w-full grid grid-cols-1 lg:grid-cols-12 bg-white rounded-2xl shadow-xl border border-[#E5E7EB] overflow-hidden">
        {/* Left Portal Brand Column */}
        <div className="lg:col-span-5 bg-[#14291D] text-white p-7 sm:p-9 flex flex-col justify-between gap-6">
          <div className="space-y-5">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-xl bg-white shadow-sm">
                <img src="/tomato-icon.svg" alt="TOMATOVERSE" className="w-9 h-9" />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-tight">{t.appName}</h1>
                <p className="text-xs text-emerald-300 font-medium">{t.tagline}</p>
              </div>
            </div>

            <div className="space-y-2 pt-2">
              <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 text-emerald-300 text-xs font-semibold">
                <span className="w-2 h-2 rounded-full bg-[#1B9A46]" />
                Farmer Portal · Secure Access
              </span>
              <h2 className="text-2xl font-bold leading-snug">
                Smart Tomato Post-Harvest Intelligence
              </h2>
              <p className="text-sm text-gray-300 leading-relaxed">
                Sign in with your registered password or phone OTP, or create a new farmer account to manage crates,
                mandi net profits, rescue buyers, and live ESP32 storage sensors.
              </p>
            </div>

            <div className="space-y-2.5 text-xs text-gray-200 pt-2">
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-[#1B9A46] shrink-0" />
                <span>Sell-First crate ranking with explainable shelf-life</span>
              </div>
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-[#1B9A46] shrink-0" />
                <span>Multi-market net return & shared-truck split-sale plans</span>
              </div>
              <div className="flex items-center gap-2.5">
                <Radio className="w-4 h-4 text-[#1B9A46] shrink-0" />
                <span>Connected ESP32 crate temperature & humidity telemetry</span>
              </div>
            </div>
          </div>

          <div className="text-[11px] text-gray-400 border-t border-white/10 pt-4">
            Account-protected farmer workspace · Data isolated by user ID
          </div>
        </div>

        {/* Right Authentication Form Column */}
        <div className="lg:col-span-7 p-6 sm:p-10 flex flex-col justify-center space-y-6">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-xl font-bold text-[#14291D]">Farmer Sign In / Registration</h3>
              <p className="text-xs text-[#64748B] mt-0.5">Authentication is required before entering the portal.</p>
            </div>
            <select
              aria-label="Language"
              value={language}
              onChange={(e) => onChangeLanguage(e.target.value as Language)}
              className="rounded-xl border border-[#E5E7EB] px-2.5 py-1.5 text-xs font-semibold text-[#14291D] bg-[#F4F9F5]"
            >
              <option value="en">EN</option>
              <option value="kn">ಕನ್ನಡ</option>
              <option value="hi">हिन्दी</option>
            </select>
          </div>

          {/* Auth Method Selector */}
          <div className="grid grid-cols-3 gap-1.5 bg-[#F4F9F5] p-1 rounded-xl border border-[#E5E7EB] text-xs font-semibold">
            <button
              type="button"
              onClick={() => {
                setTab('login');
                setError('');
              }}
              className={`py-2.5 rounded-lg transition ${
                tab === 'login' ? 'bg-white text-[#14291D] shadow-sm border border-[#E5E7EB]' : 'text-[#64748B]'
              }`}
            >
              Password Login
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('phone');
                setError('');
              }}
              className={`py-2.5 rounded-lg transition ${
                tab === 'phone' ? 'bg-white text-[#14291D] shadow-sm border border-[#E5E7EB]' : 'text-[#64748B]'
              }`}
            >
              Phone + OTP
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('signup');
                setError('');
              }}
              className={`py-2.5 rounded-lg transition ${
                tab === 'signup' ? 'bg-white text-[#14291D] shadow-sm border border-[#E5E7EB]' : 'text-[#64748B]'
              }`}
            >
              Create Account
            </button>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs font-semibold text-red-700">
              {error}
            </div>
          )}

          {/* Tab 1: Registered Password Login */}
          {tab === 'login' && (
            <form onSubmit={(e) => handleEmailAuth(e, false)} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-[#14291D] mb-1.5">Registered Email</label>
                <div className="flex items-center gap-2.5 border border-[#E5E7EB] rounded-xl px-3.5 py-2.5 focus-within:ring-2 focus-within:ring-[#1B9A46]">
                  <Mail className="w-4 h-4 text-[#64748B]" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="farmer@example.com"
                    className="flex-1 text-sm focus:outline-none text-[#14291D]"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#14291D] mb-1.5">Password</label>
                <div className="flex items-center gap-2.5 border border-[#E5E7EB] rounded-xl px-3.5 py-2.5 focus-within:ring-2 focus-within:ring-[#1B9A46]">
                  <Lock className="w-4 h-4 text-[#64748B]" />
                  <input
                    type="password"
                    required
                    minLength={4}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    className="flex-1 text-sm focus:outline-none text-[#14291D]"
                  />
                </div>
              </div>
              <button
                disabled={loading}
                type="submit"
                className="w-full py-3.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm shadow-sm transition tap-target"
              >
                {loading ? 'Signing in...' : 'Sign In'}
              </button>
              <p className="text-xs text-center text-[#64748B]">
                New to TOMATOVERSE?{' '}
                <button type="button" onClick={() => setTab('signup')} className="text-[#1B9A46] font-semibold hover:underline">
                  Create a new account
                </button>
              </p>
            </form>
          )}

          {/* Tab 2: Phone + OTP Login */}
          {tab === 'phone' && (
            <form onSubmit={otpSent ? handleVerifyOtp : handleRequestOtp} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-[#14291D] mb-1.5">Mobile Number</label>
                <div className="flex items-center gap-2.5 border border-[#E5E7EB] rounded-xl px-3.5 py-2.5 focus-within:ring-2 focus-within:ring-[#1B9A46]">
                  <Phone className="w-4 h-4 text-[#64748B]" />
                  <input
                    type="tel"
                    required
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+919845000222"
                    className="flex-1 text-sm focus:outline-none text-[#14291D]"
                  />
                </div>
              </div>

              {otpSent && (
                <div className="space-y-2">
                  <label className="block text-xs font-semibold text-[#14291D]">Enter 6-Digit OTP</label>
                  <div className="flex items-center gap-2.5 border border-[#E5E7EB] rounded-xl px-3.5 py-2.5 focus-within:ring-2 focus-within:ring-[#1B9A46]">
                    <KeyRound className="w-4 h-4 text-[#64748B]" />
                    <input
                      type="text"
                      required
                      value={otp}
                      onChange={(e) => setOtp(e.target.value)}
                      placeholder="Enter OTP"
                      className="flex-1 text-sm font-mono focus:outline-none text-[#14291D]"
                    />
                  </div>
                  {otpHint && (
                    <div className="p-2.5 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] text-xs text-[#14291D]">
                      OTP dispatched to <b>{phone}</b>. Local verification code: <b className="font-mono text-[#1B9A46]">{otpHint}</b>
                    </div>
                  )}
                </div>
              )}

              <button
                disabled={loading}
                type="submit"
                className="w-full py-3.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm shadow-sm transition tap-target"
              >
                {loading ? 'Processing...' : otpSent ? 'Verify OTP & Enter Portal' : 'Send OTP to Mobile'}
              </button>

              {otpSent && (
                <button
                  type="button"
                  onClick={() => {
                    setOtpSent(false);
                    setOtp('');
                    setOtpHint(null);
                  }}
                  className="w-full text-xs text-[#64748B] hover:text-[#14291D] font-semibold"
                >
                  Change phone number
                </button>
              )}
            </form>
          )}

          {/* Tab 3: Create New Farmer Account */}
          {tab === 'signup' && (
            <form onSubmit={(e) => handleEmailAuth(e, true)} className="space-y-3.5">
              <div>
                <label className="block text-xs font-semibold text-[#14291D] mb-1">Full Name</label>
                <div className="flex items-center gap-2.5 border border-[#E5E7EB] rounded-xl px-3.5 py-2.5 focus-within:ring-2 focus-within:ring-[#1B9A46]">
                  <User className="w-4 h-4 text-[#64748B]" />
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Mahesh Gowda"
                    className="flex-1 text-sm focus:outline-none text-[#14291D]"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#14291D] mb-1">Email Address</label>
                <div className="flex items-center gap-2.5 border border-[#E5E7EB] rounded-xl px-3.5 py-2.5 focus-within:ring-2 focus-within:ring-[#1B9A46]">
                  <Mail className="w-4 h-4 text-[#64748B]" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="farmer@example.com"
                    className="flex-1 text-sm focus:outline-none text-[#14291D]"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#14291D] mb-1">Create Password (min 4 characters)</label>
                <div className="flex items-center gap-2.5 border border-[#E5E7EB] rounded-xl px-3.5 py-2.5 focus-within:ring-2 focus-within:ring-[#1B9A46]">
                  <Lock className="w-4 h-4 text-[#64748B]" />
                  <input
                    type="password"
                    required
                    minLength={4}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Choose a secure password"
                    className="flex-1 text-sm focus:outline-none text-[#14291D]"
                  />
                </div>
              </div>
              <button
                disabled={loading}
                type="submit"
                className="w-full py-3.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm shadow-sm transition tap-target"
              >
                {loading ? 'Creating Account...' : 'Create Account & Continue'}
              </button>
              <p className="text-[11px] text-center text-[#64748B] flex items-center justify-center gap-1">
                <MapPin className="w-3.5 h-3.5" /> Or use Phone + OTP tab for mobile number registration
              </p>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
