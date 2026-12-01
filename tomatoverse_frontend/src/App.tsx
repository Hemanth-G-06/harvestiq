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
  Globe,
  ShoppingBag,
  UserCog
} from 'lucide-react';
import {
  apiFetch,
  clearAllClientSessionData,
  getStoredLanguage,
  setStoredLanguage,
  setStoredToken,
  setUnauthorizedHandler
} from './lib/api';
import { IS_RTL, LANGUAGE_LABELS, applyLanguageDirection, useT } from './i18n';
import type { Language, UserProfile } from './lib/types';
import { useLiveStream } from './hooks/useLiveStream';
import LoginOnboarding from './pages/LoginOnboarding';
import BuyerPortalPage from './pages/BuyerPortalPage';
import { DashboardPage, type NavTab } from './pages/DashboardPage';
import { HarvestVisionPage } from './pages/HarvestVisionPage';
import { FreshGuardPage } from './pages/FreshGuardPage';
import { MandiConnectPage } from './pages/MandiConnectPage';
import { HarvestOptimizerPage } from './pages/HarvestOptimizerPage';
import { SmartLogisticsPage } from './pages/SmartLogisticsPage';
import { SettingsPage } from './pages/SettingsPage';
import { MoistureTypeModal } from './components/MoistureTypeModal';
import FloatingVoiceAssistant from './components/FloatingVoiceAssistant';

const SUPPORTED_LANGS: Language[] = ['en', 'kn', 'hi', 'te', 'ta', 'ml', 'mr', 'ur'];
const FARMER_TABS: NavTab[] = [
  'dashboard',
  'harvestvision',
  'freshguard',
  'mandiconnect',
  'harvestoptimizer',
  'smartlogistics',
  'settings'
];

function isSupportedLang(v: any): v is Language {
  return SUPPORTED_LANGS.includes(v);
}

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [language, setLanguage] = useState<Language>(() => {
    const saved = getStoredLanguage();
    return isSupportedLang(saved) ? saved : 'en';
  });
  const [tab, setTab] = useState<NavTab>('dashboard');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [buyerProfileOpen, setBuyerProfileOpen] = useState(false);
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const [lastRefreshed, setLastRefreshed] = useState<string>(new Date().toLocaleTimeString());

  const t = useT(language);

  useEffect(() => {
    applyLanguageDirection(language);
    setStoredLanguage(language);
  }, [language]);

  const triggerRefresh = useCallback(() => {
    setRefreshTick((n) => n + 1);
    setLastRefreshed(new Date().toLocaleTimeString());
  }, []);

  const isFarmerSession = Boolean(user && !user.needs_mobile_setup && user.role !== 'buyer');
  const { existingBridgePacket, offlineMode } = useLiveStream(triggerRefresh, isFarmerSession);

  // Sync URL tab on initial load + back/forward navigation
  const syncPathForUser = useCallback((currentUser: UserProfile | null, currentTab: NavTab) => {
    if (typeof window === 'undefined') return;
    if (!currentUser || currentUser.needs_mobile_setup) {
      if (window.location.pathname !== '/login') {
        window.history.replaceState(null, '', '/login');
      }
      return;
    }
    if (currentUser.role === 'buyer') {
      if (window.location.pathname !== '/buyer/mandiconnect') {
        window.history.replaceState(null, '', '/buyer/mandiconnect');
      }
      return;
    }
    const targetPath = `/farmer/${currentTab}`;
    if (!window.location.pathname.startsWith('/farmer/') && !window.location.search.includes('batch=')) {
      window.history.replaceState(null, '', targetPath);
    }
  }, []);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const qrBatch = params.get('batch');
    if (qrBatch) {
      setSelectedBatchId(qrBatch);
      setTab('harvestvision');
      return;
    }
    const m = window.location.pathname.match(/^\/farmer\/([a-z]+)$/);
    if (m && FARMER_TABS.includes(m[1] as NavTab)) {
      setTab(m[1] as NavTab);
    }
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearAllClientSessionData();
      setUser(null);
      setDrawerOpen(false);
      window.history.replaceState(null, '', '/login');
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    apiFetch<UserProfile>('/me')
      .then((u) => {
        setUser(u);
        const uLang = u.preferred_language || u.language;
        if (isSupportedLang(uLang)) {
          setLanguage(uLang);
        }
      })
      .catch(() => {
        clearAllClientSessionData();
        setUser(null);
      })
      .finally(() => setAuthChecked(true));
  }, []);

  useEffect(() => {
    if (!authChecked) return;
    syncPathForUser(user, tab);
  }, [authChecked, user, tab, syncPathForUser]);

  const handleLanguageChange = async (next: Language) => {
    setLanguage(next);
    setStoredLanguage(next);
    applyLanguageDirection(next);
    if (user && !user.needs_mobile_setup) {
      try {
        const res = await apiFetch<{ user: UserProfile }>('/settings/profile', {
          method: 'PATCH',
          body: JSON.stringify({ language: next, preferred_language: next })
        });
        if (res.user) setUser(res.user);
      } catch {
        // local switch still active if offline
      }
    }
  };

  const logout = async () => {
    try {
      await apiFetch('/auth/logout', { method: 'POST' });
    } catch {
      // clear locally regardless
    }
    clearAllClientSessionData();
    setUser(null);
    setDrawerOpen(false);
    setBuyerProfileOpen(false);
    window.history.replaceState(null, '', '/login');
  };

  if (!authChecked) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F4F9F5] text-[#14291D] font-bold">
        Opening HARVESTIQ...
      </div>
    );
  }

  // Mandatory auth gate + one-time legacy mobile setup gate
  if (!user || user.needs_mobile_setup) {
    return (
      <LoginOnboarding
        language={language}
        onLanguageChange={handleLanguageChange}
        onAuthenticated={(token, u) => {
          setStoredToken(token);
          setUser(u);
          const uLang = u.preferred_language || u.language;
          if (isSupportedLang(uLang)) setLanguage(uLang);
        }}
        legacySetupUser={user?.needs_mobile_setup ? user : null}
        onLegacySetupComplete={(updated) => setUser(updated)}
        onLogout={user ? () => void logout() : undefined}
      />
    );
  }

  // STRICT ROLE GATE: BUYER PORTAL (ONLY MandiConnect + Profile + Notifications + Logout + Voice Assistant)
  if (user.role === 'buyer') {
    return (
      <div dir={IS_RTL[language] ? 'rtl' : 'ltr'} className="min-h-screen bg-[#F4F9F5] text-[#14291D] flex flex-col">
        <header className="sticky top-0 z-30 bg-white border-b border-[#E5E7EB]">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <img src="/tomato-icon.svg" alt="HARVESTIQ" className="w-9 h-9" />
              <div>
                <div className="font-extrabold text-base sm:text-lg text-[#14291D] leading-none">{t.appName}</div>
                <div className="text-[11px] font-medium text-[#64748B] mt-0.5 hidden sm:block">
                  {t.roleBuyerTitle} — {t.mandiConnect}
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <div className="flex items-center gap-1.5 border border-[#E5E7EB] rounded-xl px-2.5 py-1.5 bg-[#F4F9F5]">
                <Globe className="w-3.5 h-3.5 text-[#1B9A46]" />
                <select
                  aria-label="Language switcher"
                  value={language}
                  onChange={(e) => void handleLanguageChange(e.target.value as Language)}
                  className="text-xs font-semibold text-[#14291D] bg-transparent focus:outline-none"
                >
                  {SUPPORTED_LANGS.map((code) => (
                    <option key={code} value={code}>
                      {LANGUAGE_LABELS[code]}
                    </option>
                  ))}
                </select>
              </div>

              <button
                type="button"
                onClick={() => setBuyerProfileOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-[#E5E7EB] bg-white hover:bg-[#F4F9F5] text-xs font-semibold text-[#14291D]"
              >
                <UserCog className="w-4 h-4 text-[#1B9A46]" />
                <span className="hidden sm:inline">{t.profile}</span>
              </button>

              <button
                type="button"
                onClick={() => void logout()}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-red-200 bg-white hover:bg-red-50 text-red-700 text-xs font-semibold"
              >
                <LogOut className="w-4 h-4" />
                <span className="hidden sm:inline">{t.logout}</span>
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6 pb-24">
          <div className="mb-4 inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-[#E5E7EB] text-xs font-semibold text-[#14291D]">
            <ShoppingBag className="w-3.5 h-3.5 text-[#1B9A46]" />
            <span>
              {user.name} ({t.roleBuyerTitle})
            </span>
          </div>
          <BuyerPortalPage
            user={user}
            language={language}
            onUserUpdated={setUser}
            showProfileModal={buyerProfileOpen}
            onCloseProfileModal={() => setBuyerProfileOpen(false)}
          />
        </main>

        <FloatingVoiceAssistant language={language} userRole="buyer" />
      </div>
    );
  }

  // FARMER / ADMIN DASHBOARD (5 Modules Preserved)
  const navItems: Array<{ id: NavTab; label: string; desc: string; icon: React.ReactNode }> = [
    { id: 'dashboard', label: 'Farm Home', desc: 'Quick look at your crops, storage & sales', icon: <LayoutGrid className="w-5 h-5" /> },
    { id: 'harvestvision', label: 'HarvestVision', desc: 'Add crop batches, check quality & QR tags', icon: <Camera className="w-5 h-5" /> },
    { id: 'freshguard', label: 'FreshGuard', desc: 'Storage heat, alerts & days left fresh', icon: <Radio className="w-5 h-5" /> },
    { id: 'mandiconnect', label: 'MandiConnect', desc: 'Market prices, buyers, offers & profit', icon: <TrendingUp className="w-5 h-5" /> },
    { id: 'harvestoptimizer', label: 'HarvestOptimizer', desc: 'Which crop batch to sell first & where', icon: <Sparkles className="w-5 h-5" /> },
    { id: 'smartlogistics', label: 'SmartLogistics', desc: 'Book transport, share trips & record sales', icon: <Truck className="w-5 h-5" /> },
    { id: 'settings', label: 'Account & Settings', desc: 'Your profile, language & farm settings', icon: <SettingsIcon className="w-5 h-5" /> }
  ];

  const moduleMeta: Record<NavTab, { title: string; subtitle: string; crumb: string }> = {
    dashboard: {
      title: 'Your Farm Overview',
      subtitle: 'See all 5 tools in one place: HarvestVision crop batches, FreshGuard storage, MandiConnect buyers & prices, HarvestOptimizer selling advice, and SmartLogistics transport.',
      crumb: 'Farm Home'
    },
    harvestvision: {
      title: 'HarvestVision — Add Harvest, Check Quality & QR Tags',
      subtitle: 'Add your harvested crop batches, check ripeness and quality from a photo, and print QR tags.',
      crumb: 'HarvestVision'
    },
    freshguard: {
      title: 'FreshGuard — Storage Health & Days Left Fresh',
      subtitle: 'Watch storage temperature and moisture, get early spoilage warnings, and see how many days your produce may stay fresh.',
      crumb: 'FreshGuard'
    },
    mandiconnect: {
      title: 'MandiConnect — Market Prices, Buyers & Real Profit',
      subtitle: 'Compare mandi prices, list your harvest for buyers, reply to offers, and see your real profit after transport and fees.',
      crumb: 'MandiConnect'
    },
    harvestoptimizer: {
      title: 'HarvestOptimizer — Best Plan to Sell Your Harvest',
      subtitle: 'Clear advice on which crop batch to sell first, where to sell it, and how to split big batches for better profit.',
      crumb: 'HarvestOptimizer'
    },
    smartlogistics: {
      title: 'SmartLogistics — Book Transport, Share Trips & Sales',
      subtitle: 'Book a vehicle, share a trip with nearby farmers, track deliveries, and record completed sales.',
      crumb: 'SmartLogistics'
    },
    settings: {
      title: 'Account & Farm Settings',
      subtitle: 'Update your name, district, password, mobile number, and language.',
      crumb: 'Settings'
    }
  };

  const activeMeta = moduleMeta[tab];

  const selectTab = (next: NavTab) => {
    setTab(next);
    setDrawerOpen(false);
    window.history.replaceState(null, '', `/farmer/${next}`);
  };

  const openBatchInHarvestVision = (batchId: string) => {
    setSelectedBatchId(batchId);
    selectTab('harvestvision');
  };

  return (
    <div dir={IS_RTL[language] ? 'rtl' : 'ltr'} className="min-h-screen bg-white text-[#14291D] flex flex-col">
      {/* 1. Top Navigation Bar (Header) */}
      <header className="sticky top-0 z-30 bg-white border-b border-[#E5E7EB] no-print">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
          <button onClick={() => selectTab('dashboard')} className="flex items-center gap-2.5 text-left">
            <img src="/tomato-icon.svg" alt="HARVESTIQ" className="w-9 h-9" />
            <div>
              <div className="font-bold text-base sm:text-lg text-[#14291D] leading-none">{t.appName}</div>
              <div className="text-[11px] font-medium text-[#64748B] mt-0.5 hidden sm:block">
                {t.tagline}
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
                <img src="/tomato-icon.svg" alt="HARVESTIQ" className="w-7 h-7" />
                <div>
                  <div className="font-bold text-sm text-[#14291D]">Menu</div>
                  <div className="text-[11px] text-[#64748B]">
                    {user.district}, {user.state} ({user.role})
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
                  onChange={(e) => void handleLanguageChange(e.target.value as Language)}
                  className="rounded-xl border border-[#E5E7EB] px-2.5 py-1.5 text-xs font-semibold bg-white text-[#14291D]"
                >
                  {SUPPORTED_LANGS.map((code) => (
                    <option key={code} value={code}>
                      {LANGUAGE_LABELS[code]}
                    </option>
                  ))}
                </select>
              </div>

              <button
                onClick={() => void logout()}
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
                : `Up to Date · Last checked ${lastRefreshed}`}
            </span>
          </div>

          <div className="space-y-1">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#14291D]">{activeMeta.title}</h1>
            <p className="text-sm text-[#64748B] max-w-3xl">{activeMeta.subtitle}</p>
            <p className="text-xs text-[#64748B] pt-0.5">
              Account: <span className="font-semibold text-[#14291D]">{user.name}</span> ({user.role}) · Place:{' '}
              {user.district}, {user.state}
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
              onChangeLanguage={(l) => void handleLanguageChange(l)}
              onUserUpdated={setUser}
              onRefresh={triggerRefresh}
            />
          )}
        </div>
      </main>

      <MoistureTypeModal user={user} language={language} onUpdated={setUser} />
      <FloatingVoiceAssistant
        language={language}
        userRole={user.role}
        onBatchFocus={openBatchInHarvestVision}
      />
    </div>
  );
}

export default App;
