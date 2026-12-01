import React, { useCallback, useEffect, useState } from 'react';
import {
  LayoutGrid,
  Camera,
  Radio,
  TrendingUp,
  Sparkles,
  Truck,
  Settings as SettingsIcon,
  LogOut,
  WifiOff,
  Menu,
  X,
  ChevronRight,
  User as UserIcon,
  Globe
} from 'lucide-react';
import { apiFetch, getStoredToken, setStoredToken } from './lib/api';
import { useT } from './i18n';
import type { Language, UserProfile } from './lib/types';
import { useLiveStream } from './hooks/useLiveStream';
import { LoginOnboarding } from './pages/LoginOnboarding';
import { DashboardPage, type NavTab } from './pages/DashboardPage';
import { HarvestVisionPage } from './pages/HarvestVisionPage';
import { FreshGuardPage } from './pages/FreshGuardPage';
import { MandiConnectPage } from './pages/MandiConnectPage';
import { HarvestOptimizerPage } from './pages/HarvestOptimizerPage';
import { SmartLogisticsPage } from './pages/SmartLogisticsPage';
import { SettingsPage } from './pages/SettingsPage';
import { MoistureTypeModal } from './components/MoistureTypeModal';
import { FloatingVoiceAssistant } from './components/FloatingVoiceAssistant';

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [language, setLanguage] = useState<Language>('en');
  const [tab, setTab] = useState<NavTab>('dashboard');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const [lastRefreshed, setLastRefreshed] = useState<string>(new Date().toLocaleTimeString());

  const t = useT(language);

  const triggerRefresh = useCallback(() => {
    setRefreshTick((n) => n + 1);
    setLastRefreshed(new Date().toLocaleTimeString());
  }, []);

  const { existingBridgePacket, offlineMode } = useLiveStream(triggerRefresh);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const qrBatch = params.get('batch');
    if (qrBatch) {
      setSelectedBatchId(qrBatch);
      setTab('harvestvision');
    }
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setAuthChecked(true);
      return;
    }
    apiFetch<UserProfile>('/me', {}, 'user_profile')
      .then((u) => {
        setUser(u);
        if (u.language === 'kn' || u.language === 'hi' || u.language === 'en') {
          setLanguage(u.language);
        }
      })
      .catch(() => setStoredToken(null))
      .finally(() => setAuthChecked(true));
  }, []);

  const handleLanguageChange = async (next: Language) => {
    setLanguage(next);
    if (user) {
      try {
        const updated = await apiFetch<UserProfile>('/me/onboarding', {
          method: 'PATCH',
          body: JSON.stringify({ language: next })
        });
        setUser(updated);
      } catch {
        // offline language switch works locally
      }
    }
  };

  const logout = () => {
    setStoredToken(null);
    setUser(null);
    setDrawerOpen(false);
  };

  if (!authChecked) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F4F9F5] text-[#14291D] font-bold">
        Loading TOMATOVERSE...
      </div>
    );
  }

  if (!user) {
    return (
      <LoginOnboarding
        language={language}
        onChangeLanguage={handleLanguageChange}
        onAuthenticated={(u) => {
          setUser(u);
          if (u.language === 'kn' || u.language === 'hi' || u.language === 'en') {
            setLanguage(u.language);
          }
        }}
      />
    );
  }

  const navItems: Array<{ id: NavTab; label: string; desc: string; icon: React.ReactNode }> = [
    { id: 'dashboard', label: 'Dashboard', desc: '5-module farm overview & KPIs', icon: <LayoutGrid className="w-5 h-5" /> },
    { id: 'harvestvision', label: 'HarvestVision', desc: 'Batch registry, CV quality & QR', icon: <Camera className="w-5 h-5" /> },
    { id: 'freshguard', label: 'FreshGuard', desc: 'Storage sensors, alerts & risk', icon: <Radio className="w-5 h-5" /> },
    { id: 'mandiconnect', label: 'MandiConnect', desc: 'Prices, buyers, offers & net return', icon: <TrendingUp className="w-5 h-5" /> },
    { id: 'harvestoptimizer', label: 'HarvestOptimizer', desc: 'Sell-first ranking & split-sale', icon: <Sparkles className="w-5 h-5" /> },
    { id: 'smartlogistics', label: 'SmartLogistics', desc: 'Transport, shared trips & sales', icon: <Truck className="w-5 h-5" /> },
    { id: 'settings', label: 'Settings', desc: 'Sensors, rules & admin Test Mode', icon: <SettingsIcon className="w-5 h-5" /> }
  ];

  const moduleMeta: Record<NavTab, { title: string; subtitle: string; crumb: string }> = {
    dashboard: {
      title: 'Post-Harvest Intelligence Dashboard',
      subtitle: 'Unified summary of HarvestVision batches, FreshGuard storage, MandiConnect returns, HarvestOptimizer, and SmartLogistics.',
      crumb: 'Dashboard'
    },
    harvestvision: {
      title: 'HarvestVision — Batch Registration, Quality & QR',
      subtitle: 'Register tomato batches (TV-YYYYMMDD-XXXX), run classical HSV computer vision grading, and scan/print QR labels.',
      crumb: 'HarvestVision'
    },
    freshguard: {
      title: 'FreshGuard — Storage Monitoring & Freshness Risk',
      subtitle: 'Read-only ESP32 telemetry consumer, device-to-batch mapping, configurable alerts, and explainable shelf-life risk.',
      crumb: 'FreshGuard'
    },
    mandiconnect: {
      title: 'MandiConnect — Prices, Buyers, Offers & Net Return',
      subtitle: 'Compare Karnataka mandi prices and direct buyer offers after transport, commission, and quality discounts.',
      crumb: 'MandiConnect'
    },
    harvestoptimizer: {
      title: 'HarvestOptimizer — Sell-First & Split-Sale Engine',
      subtitle: 'Transparent rule-based ranking and split-sale suggestions with auditable Why? and calculation breakdowns.',
      crumb: 'HarvestOptimizer'
    },
    smartlogistics: {
      title: 'SmartLogistics — Transport, Shared Deliveries & Sales',
      subtitle: 'Book transport, match shared deliveries, track delivery transitions, and record sales with atomic inventory updates.',
      crumb: 'SmartLogistics'
    },
    settings: {
      title: 'Settings & Admin Controls',
      subtitle: 'Configure language, moisture sensor isolation, editable scoring rules, and Admin TEST MODE.',
      crumb: 'Settings'
    }
  };

  const activeMeta = moduleMeta[tab];

  const selectTab = (next: NavTab) => {
    setTab(next);
    setDrawerOpen(false);
  };

  const openBatchInHarvestVision = (batchId: string) => {
    setSelectedBatchId(batchId);
    setTab('harvestvision');
  };

  return (
    <div className="min-h-screen bg-white text-[#14291D] flex flex-col">
      {/* 1. Top Navigation Bar (Header) */}
      <header className="sticky top-0 z-30 bg-white border-b border-[#E5E7EB] no-print">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
          <button onClick={() => selectTab('dashboard')} className="flex items-center gap-2.5 text-left">
            <img src="/tomato-icon.svg" alt="TOMATOVERSE" className="w-9 h-9" />
            <div>
              <div className="font-bold text-base sm:text-lg text-[#14291D] leading-none">{t.appName}</div>
              <div className="text-[11px] font-medium text-[#64748B] mt-0.5 hidden sm:block">
                Smart Tomato Post-Harvest Platform
              </div>
            </div>
          </button>

          <div className="flex items-center gap-2.5">
            <button
              onClick={() => selectTab('settings')}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#1B9A46] hover:bg-[#158039] text-white text-xs sm:text-sm font-semibold shadow-sm transition tap-target"
            >
              <UserIcon className="w-4 h-4" />
              <span className="max-w-[120px] truncate">{user.name}</span>
            </button>

            <button
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation menu"
              className="p-2.5 rounded-xl border border-[#E5E7EB] bg-white hover:bg-[#F4F9F5] text-[#14291D] transition tap-target"
            >
              <Menu className="w-5 h-5" />
            </button>
          </div>
        </div>

        {offlineMode && (
          <div className="bg-amber-500 text-[#14291D] text-xs font-bold px-4 py-1.5 flex items-center justify-center gap-2">
            <WifiOff className="w-3.5 h-3.5" /> {t.offlineBanner}
          </div>
        )}
      </header>

      {/* Right-Side Slide-Over Navigation Drawer */}
      <div
        className={`fixed inset-0 z-50 transition-opacity duration-300 no-print ${
          drawerOpen ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
        }`}
      >
        <div className="absolute inset-0 bg-black/40 backdrop-blur-[1px]" onClick={() => setDrawerOpen(false)} />

        <aside
          className={`absolute top-0 right-0 h-full w-80 max-w-[88vw] bg-white border-l border-[#E5E7EB] shadow-2xl flex flex-col justify-between transform transition-transform duration-300 ease-out ${
            drawerOpen ? 'translate-x-0' : 'translate-x-full'
          }`}
        >
          <div className="flex flex-col h-full overflow-hidden">
            <div className="px-5 py-4 border-b border-[#E5E7EB] bg-[#F4F9F5] flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <img src="/tomato-icon.svg" alt="TOMATOVERSE" className="w-7 h-7" />
                <div>
                  <div className="font-bold text-sm text-[#14291D]">Navigation</div>
                  <div className="text-[11px] text-[#64748B]">
                    {user.village}, {user.district} ({user.role})
                  </div>
                </div>
              </div>
              <button
                onClick={() => setDrawerOpen(false)}
                aria-label="Close navigation menu"
                className="p-2 rounded-xl bg-white border border-[#E5E7EB] text-[#14291D] hover:bg-gray-50 tap-target"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <nav className="flex-1 overflow-y-auto p-3 space-y-1">
              {navItems.map((item) => {
                const isActive = tab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => selectTab(item.id)}
                    className={`w-full flex items-center gap-3 px-3.5 py-3 rounded-xl text-left transition ${
                      isActive ? 'bg-[#1B9A46] text-white shadow-sm' : 'text-[#14291D] hover:bg-[#F4F9F5]'
                    }`}
                  >
                    <span className={isActive ? 'text-white' : 'text-[#1B9A46]'}>{item.icon}</span>
                    <div className="flex-1 min-w-0">
                      <div className="text-sm font-semibold truncate">{item.label}</div>
                      <div className={`text-[11px] truncate ${isActive ? 'text-emerald-100' : 'text-[#64748B]'}`}>
                        {item.desc}
                      </div>
                    </div>
                  </button>
                );
              })}
            </nav>

            <div className="p-4 border-t border-[#E5E7EB] bg-[#F4F9F5] space-y-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
                  <Globe className="w-4 h-4 text-[#1B9A46]" /> Language
                </span>
                <select
                  aria-label="Language switcher"
                  value={language}
                  onChange={(e) => handleLanguageChange(e.target.value as Language)}
                  className="rounded-xl border border-[#E5E7EB] px-2.5 py-1.5 text-xs font-semibold bg-white text-[#14291D]"
                >
                  <option value="en">English (en-IN)</option>
                  <option value="kn">ಕನ್ನಡ (kn-IN)</option>
                  <option value="hi">हिन्दी (hi-IN)</option>
                </select>
              </div>
              <button
                onClick={logout}
                className="w-full py-2.5 px-3 rounded-xl border border-red-200 bg-white hover:bg-red-50 text-red-700 font-semibold text-xs flex items-center justify-center gap-2 tap-target"
              >
                <LogOut className="w-4 h-4" /> {t.logout}
              </button>
            </div>
          </div>
        </aside>
      </div>

      {/* 2. Hero & Context Header Section */}
      <section className="bg-[#F4F9F5] border-b border-[#E5E7EB] no-print">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-7 space-y-3">
          <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs font-medium text-[#64748B]">
            <button onClick={() => selectTab('dashboard')} className="hover:text-[#1B9A46]">
              Home
            </button>
            <ChevronRight className="w-3.5 h-3.5" />
            <span className="text-[#14291D] font-semibold">{activeMeta.crumb}</span>
          </nav>

          <div>
            <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-[#E5E7EB] text-xs font-semibold text-[#14291D] shadow-sm">
              <span className="w-2 h-2 rounded-full bg-[#1B9A46] animate-pulse" />
              {existingBridgePacket
                ? `ESP32 Sensor Live · Updated ${new Date(existingBridgePacket.timestamp).toLocaleTimeString()}`
                : `Portal Synced · Last updated ${lastRefreshed}`}
            </span>
          </div>

          <div className="space-y-1">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#14291D]">{activeMeta.title}</h1>
            <p className="text-sm text-[#64748B] max-w-3xl">{activeMeta.subtitle}</p>
            <p className="text-xs text-[#64748B] pt-0.5">
              Account: <span className="font-semibold text-[#14291D]">{user.name}</span> ({user.role}) · Location:{' '}
              {user.village}, {user.district}
            </p>
          </div>
        </div>
      </section>

      {/* 3. White Lower Workspace Container */}
      <main className="flex-1 bg-white">
        <div key={refreshTick} className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8 pb-24">
          {tab === 'dashboard' && (
            <DashboardPage
              user={user}
              bridgePacket={existingBridgePacket}
              onNavigate={selectTab}
              onOpenBatch={openBatchInHarvestVision}
            />
          )}
          {tab === 'harvestvision' && (
            <HarvestVisionPage
              user={user}
              initialBatchId={selectedBatchId}
              onSelectBatchId={setSelectedBatchId}
            />
          )}
          {tab === 'freshguard' && (
            <FreshGuardPage
              user={user}
              bridgePacket={existingBridgePacket}
              onOpenSettings={() => selectTab('settings')}
            />
          )}
          {tab === 'mandiconnect' && <MandiConnectPage user={user} />}
          {tab === 'harvestoptimizer' && <HarvestOptimizerPage onOpenBatch={openBatchInHarvestVision} />}
          {tab === 'smartlogistics' && <SmartLogisticsPage user={user} />}
          {tab === 'settings' && (
            <SettingsPage
              user={user}
              language={language}
              onChangeLanguage={handleLanguageChange}
              onUserUpdated={setUser}
              onRefresh={triggerRefresh}
            />
          )}
        </div>
      </main>

      <MoistureTypeModal user={user} language={language} onUpdated={setUser} />
      <FloatingVoiceAssistant language={language} selectedBatchId={selectedBatchId} />
    </div>
  );
}

export default App;
