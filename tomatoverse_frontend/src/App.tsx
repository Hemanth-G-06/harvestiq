import React, { useCallback, useEffect, useState } from 'react';
import {
  LayoutGrid,
  Radio,
  TrendingUp,
  GitFork,
  LifeBuoy,
  Archive,
  BarChart3,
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
import type { CrateBoardItem, Language, UserProfile } from './lib/types';
import { useLiveStream } from './hooks/useLiveStream';
import { LoginOnboarding } from './pages/LoginOnboarding';
import { HomeSellFirstBoard } from './pages/HomeSellFirstBoard';
import { LiveSensorsPage } from './pages/LiveSensorsPage';
import { CrateDetail } from './pages/CrateDetail';
import { MarketsCalculator } from './pages/MarketsCalculator';
import { SplitSalePlan } from './pages/SplitSalePlan';
import { RescueMode } from './pages/RescueMode';
import { InventoryLosses } from './pages/InventoryLosses';
import { AnalyticsLearning } from './pages/AnalyticsLearning';
import { SettingsAdmin } from './pages/SettingsAdmin';
import { MoistureTypeModal } from './components/MoistureTypeModal';
import { FloatingVoiceAssistant } from './components/FloatingVoiceAssistant';

type Tab = 'home' | 'sensors' | 'crate' | 'markets' | 'split' | 'rescue' | 'inventory' | 'analytics' | 'settings';

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [language, setLanguage] = useState<Language>('en');
  const [tab, setTab] = useState<Tab>('home');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedCrateId, setSelectedCrateId] = useState<string | null>(null);
  const [rescueCrateId, setRescueCrateId] = useState<string | null>(null);
  const [board, setBoard] = useState<CrateBoardItem[]>([]);
  const [alerts, setAlerts] = useState<any[]>([]);
  const [bridgeStatus, setBridgeStatus] = useState<any>(null);
  const [lastRefreshed, setLastRefreshed] = useState<string>(new Date().toLocaleTimeString());

  const t = useT(language);

  const loadDashboard = useCallback(async () => {
    if (!getStoredToken()) return;
    try {
      const [bRes, aRes, sRes] = await Promise.all([
        apiFetch('/recommendations/sell-first', {}, 'sell_first_board'),
        apiFetch('/alerts', {}, 'alerts_list'),
        apiFetch('/sensor-bridge/status', {}, 'bridge_status')
      ]);
      setBoard(bRes.board || []);
      setAlerts(aRes.alerts || []);
      setBridgeStatus(sRes);
      setLastRefreshed(new Date().toLocaleTimeString());
    } catch {
      // fallback to localStorage cache
    }
  }, []);

  const { existingBridgePacket, offlineMode } = useLiveStream(loadDashboard);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setAuthChecked(true);
      return;
    }
    apiFetch<UserProfile>('/me', {}, 'user_profile')
      .then((u) => {
        // Strictly block demo-account auto-entry if user wants real account gate
        if (u.uid === 'demo-farmer-mysuru' || u.uid === 'admin-tomatoverse') {
          setStoredToken(null);
          setUser(null);
          return;
        }
        setUser(u);
        if (u.language === 'kn' || u.language === 'hi' || u.language === 'en') {
          setLanguage(u.language);
        }
      })
      .catch(() => setStoredToken(null))
      .finally(() => setAuthChecked(true));
  }, []);

  useEffect(() => {
    if (user) loadDashboard();
  }, [user, loadDashboard]);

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
    setBoard([]);
    setDrawerOpen(false);
  };

  if (!authChecked) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F4F9F5] text-[#14291D] font-bold">
        Loading TOMATOVERSE...
      </div>
    );
  }

  // Strict authentication gate: never enter the portal without signing in / registering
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

  const navItems: Array<{ id: Tab; label: string; desc: string; icon: React.ReactNode }> = [
    { id: 'home', label: t.sellFirstBoard, desc: 'Sell-First crate priority & KPIs', icon: <LayoutGrid className="w-5 h-5" /> },
    { id: 'sensors', label: (t as any).liveSensors || 'Live Sensors', desc: 'ESP32 hardware bridge & telemetry', icon: <Radio className="w-5 h-5" /> },
    { id: 'markets', label: t.markets, desc: 'Net profit & waterfall breakdown', icon: <TrendingUp className="w-5 h-5" /> },
    { id: 'split', label: t.splitSale, desc: 'Shared-truck multi-mandi planner', icon: <GitFork className="w-5 h-5" /> },
    { id: 'rescue', label: t.rescue, desc: 'Urgent alternative buyer matching', icon: <LifeBuoy className="w-5 h-5" /> },
    { id: 'inventory', label: t.inventory, desc: 'Batches, sales, losses & CSV', icon: <Archive className="w-5 h-5" /> },
    { id: 'analytics', label: t.analytics, desc: 'Loss insights & outcome learning', icon: <BarChart3 className="w-5 h-5" /> },
    { id: 'settings', label: t.settings, desc: 'Sensors, moisture type & account', icon: <SettingsIcon className="w-5 h-5" /> }
  ];

  const moduleMeta: Record<Tab, { title: string; subtitle: string; crumb: string }> = {
    home: {
      title: 'Post-Harvest Farmer Dashboard',
      subtitle: 'Prioritize which crates to sell first, compare net mandi returns, and monitor storage health.',
      crumb: t.sellFirstBoard
    },
    sensors: {
      title: 'Live Crate & Storage Sensors',
      subtitle: 'Real-time ESP32 temperature, humidity, sunlight exposure, and isolated pre-harvest moisture.',
      crumb: (t as any).liveSensors || 'Live Sensors'
    },
    crate: {
      title: 'Crate Health & Storage Advisor',
      subtitle: 'Detailed exposure timeline, manual entry, and verified smallholder cooling/sorting actions.',
      crumb: 'Crate Detail'
    },
    markets: {
      title: 'Multi-Market Net Profit Calculator',
      subtitle: 'Net return after transport, commission, and quality discount across regional mandis.',
      crumb: t.markets
    },
    split: {
      title: 'Dynamic Split-Sale Plan',
      subtitle: 'Maximize total farm net profit using deadline-aware shared vehicle routing.',
      crumb: t.splitSale
    },
    rescue: {
      title: 'Smart Rescue Mode',
      subtitle: 'Urgent buyer directory and sorting plans to prevent zero-value tomato dumping.',
      crumb: t.rescue
    },
    inventory: {
      title: 'Smart Inventory & Loss Ledger',
      subtitle: 'Track harvested batches, realized sales, spoilage records, and CSV exports.',
      crumb: t.inventory
    },
    analytics: {
      title: 'Analytics & Outcome Learning',
      subtitle: 'Monthly loss patterns, prediction accuracy, and evidence-gated rule calibration.',
      crumb: t.analytics
    },
    settings: {
      title: 'Farm, Sensor & Account Settings',
      subtitle: 'Configure language, moisture sensor type, device calibration offsets, and simulator.',
      crumb: t.settings
    }
  };

  const activeMeta = moduleMeta[tab];

  const selectTab = (next: Tab) => {
    setTab(next);
    setDrawerOpen(false);
  };

  return (
    <div className="min-h-screen bg-white text-[#14291D] flex flex-col">
      {/* 1. Top Navigation Bar (Header) */}
      <header className="sticky top-0 z-30 bg-white border-b border-[#E5E7EB] no-print">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
          {/* Top-Left: Project Logo & Brand Title */}
          <button onClick={() => selectTab('home')} className="flex items-center gap-2.5 text-left">
            <img src="/tomato-icon.svg" alt="TOMATOVERSE" className="w-9 h-9" />
            <div>
              <div className="font-bold text-base sm:text-lg text-[#14291D] leading-none">{t.appName}</div>
              <div className="text-[11px] font-medium text-[#64748B] mt-0.5 hidden sm:block">
                Smart Tomato Post-Harvest Platform
              </div>
            </div>
          </button>

          {/* Top-Right: Solid Green Primary Profile Pill + Hamburger Menu Icon */}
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
            {/* Drawer Header */}
            <div className="px-5 py-4 border-b border-[#E5E7EB] bg-[#F4F9F5] flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <img src="/tomato-icon.svg" alt="TOMATOVERSE" className="w-7 h-7" />
                <div>
                  <div className="font-bold text-sm text-[#14291D]">Navigation</div>
                  <div className="text-[11px] text-[#64748B]">
                    {user.village}, {user.district}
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

            {/* Module List */}
            <nav className="flex-1 overflow-y-auto p-3 space-y-1">
              {navItems.map((item) => {
                const isActive = tab === item.id || (tab === 'crate' && item.id === 'home');
                return (
                  <button
                    key={item.id}
                    onClick={() => selectTab(item.id)}
                    className={`w-full flex items-center gap-3 px-3.5 py-3 rounded-xl text-left transition ${
                      isActive
                        ? 'bg-[#1B9A46] text-white shadow-sm'
                        : 'text-[#14291D] hover:bg-[#F4F9F5]'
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

            {/* Drawer Footer: Language & Logout */}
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

      {/* 2. Hero & Context Header Section (#F4F9F5 light mint tint) */}
      <section className="bg-[#F4F9F5] border-b border-[#E5E7EB]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-7 space-y-3">
          {/* Breadcrumbs */}
          <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs font-medium text-[#64748B]">
            <button onClick={() => selectTab('home')} className="hover:text-[#1B9A46]">
              Home
            </button>
            <ChevronRight className="w-3.5 h-3.5" />
            <button onClick={() => selectTab('home')} className="hover:text-[#1B9A46]">
              Dashboard
            </button>
            <ChevronRight className="w-3.5 h-3.5" />
            <span className="text-[#14291D] font-semibold">{activeMeta.crumb}</span>
          </nav>

          {/* Status Pill Badge with Green Dot */}
          <div>
            <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-[#E5E7EB] text-xs font-semibold text-[#14291D] shadow-sm">
              <span className="w-2 h-2 rounded-full bg-[#1B9A46] animate-pulse" />
              {existingBridgePacket
                ? `ESP32 Sensor Live · Updated ${new Date(existingBridgePacket.timestamp).toLocaleTimeString()}`
                : `Portal Synced · Last updated ${lastRefreshed}`}
            </span>
          </div>

          {/* Heading, Subtitle & Subtle Metadata */}
          <div className="space-y-1">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#14291D]">{activeMeta.title}</h1>
            <p className="text-sm text-[#64748B] max-w-3xl">{activeMeta.subtitle}</p>
            <p className="text-xs text-[#64748B] pt-0.5">
              Account: <span className="font-semibold text-[#14291D]">{user.name}</span> · Location:{' '}
              {user.village}, {user.district} · Active Crates: {board.length}
            </p>
          </div>
        </div>
      </section>

      {/* 3. White Lower Workspace Container */}
      <main className="flex-1 bg-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8 pb-24">
          {tab === 'home' && (
            <HomeSellFirstBoard
              board={board}
              alerts={alerts}
              bridgePacket={existingBridgePacket}
              bridgeStatus={bridgeStatus}
              user={user}
              language={language}
              onRefresh={loadDashboard}
              onSelectCrate={(cid) => {
                setSelectedCrateId(cid);
                setTab('crate');
              }}
              onOpenRescue={(cid) => {
                setRescueCrateId(cid);
                setTab('rescue');
              }}
              onOpenSensors={() => selectTab('sensors')}
              onOpenSplitSale={() => selectTab('split')}
              onOpenMarkets={() => selectTab('markets')}
            />
          )}

          {tab === 'sensors' && (
            <LiveSensorsPage
              board={board}
              bridgePacket={existingBridgePacket}
              bridgeStatus={bridgeStatus}
              user={user}
              language={language}
              onRefresh={loadDashboard}
              onOpenSettings={() => selectTab('settings')}
            />
          )}

          {tab === 'crate' && selectedCrateId && (
            <CrateDetail
              crateId={selectedCrateId}
              onBack={() => selectTab('home')}
              onOpenRescue={(cid) => {
                setRescueCrateId(cid);
                setTab('rescue');
              }}
              onRefreshParent={loadDashboard}
            />
          )}

          {tab === 'markets' && <MarketsCalculator board={board} />}
          {tab === 'split' && <SplitSalePlan />}
          {tab === 'rescue' && <RescueMode board={board} initialCrateId={rescueCrateId} />}
          {tab === 'inventory' && <InventoryLosses board={board} onRefresh={loadDashboard} />}
          {tab === 'analytics' && <AnalyticsLearning board={board} />}
          {tab === 'settings' && (
            <SettingsAdmin
              user={user}
              language={language}
              onChangeLanguage={handleLanguageChange}
              onUserUpdated={setUser}
              onRefresh={loadDashboard}
            />
          )}
        </div>
      </main>

      <MoistureTypeModal user={user} language={language} onUpdated={setUser} />
      <FloatingVoiceAssistant language={language} selectedCrateId={selectedCrateId} />
    </div>
  );
}

export default App;
