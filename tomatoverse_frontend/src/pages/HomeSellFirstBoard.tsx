import React, { useEffect, useState } from 'react';
import {
  Thermometer,
  Droplets,
  Package,
  Scale,
  HelpCircle,
  QrCode,
  LifeBuoy,
  Wrench,
  Plus,
  Bell,
  Radio,
  AlertTriangle,
  ArrowRight,
  TrendingUp,
  IndianRupee
} from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useT } from '../i18n';
import type { CrateBoardItem, Language, UserProfile } from '../lib/types';
import type { LiveBridgePacket } from '../hooks/useLiveStream';
import { SourceBadge } from '../components/SourceBadge';
import { CategoryBadge, RiskChip } from '../components/RiskChip';
import { CrateQRModal } from '../components/CrateQRModal';

export const HomeSellFirstBoard: React.FC<{
  board: CrateBoardItem[];
  alerts: any[];
  bridgePacket: LiveBridgePacket | null;
  bridgeStatus: any;
  user: UserProfile;
  language: Language;
  onRefresh: () => void;
  onSelectCrate: (crateId: string) => void;
  onOpenRescue: (crateId: string) => void;
  onOpenSensors: () => void;
  onOpenSplitSale: () => void;
  onOpenMarkets: () => void;
}> = ({
  board,
  alerts,
  bridgePacket,
  bridgeStatus,
  user,
  language,
  onRefresh,
  onSelectCrate,
  onOpenRescue,
  onOpenSensors,
  onOpenSplitSale,
  onOpenMarkets
}) => {
  const t = useT(language);
  const [whyOpenId, setWhyOpenId] = useState<string | null>(null);
  const [qrCrate, setQrCrate] = useState<CrateBoardItem | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [splitPreview, setSplitPreview] = useState<any>(null);

  const [newLabel, setNewLabel] = useState('');
  const [newVariety, setNewVariety] = useState('arka_rakshak');
  const [newRipeness, setNewRipeness] = useState('turning');
  const [newWeight, setNewWeight] = useState('25');
  const [newDamage, setNewDamage] = useState('0');
  const [newDevice, setNewDevice] = useState('');

  useEffect(() => {
    if (board.length === 0) {
      setSplitPreview(null);
      return;
    }
    apiFetch('/plan/split-sale', {}, 'split_sale_plan')
      .then(setSplitPreview)
      .catch(() => {});
  }, [board.length]);

  const totalKg = board.reduce((s, c) => s + (c.weight_kg || 0), 0);
  const totalExpectedNet = board.reduce((s, c) => s + (c.best_market?.net_return_total_inr || 0), 0);
  const topCrate = board[0];
  const urgentCount = board.filter((b) => b.category === 'SELL_FIRST').length;
  const liveTemp = bridgePacket?.temperature ?? topCrate?.latest_temperature_c ?? null;
  const liveHum = bridgePacket?.humidity ?? topCrate?.latest_humidity_pct ?? null;
  const unackedAlerts = alerts.filter((a) => !a.acknowledged);

  const handleAddCrate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch('/crates', {
      method: 'POST',
      body: JSON.stringify({
        label: newLabel || `Crate ${board.length + 1}`,
        variety: newVariety,
        ripeness_stage: newRipeness,
        harvest_date: new Date().toISOString().slice(0, 10),
        initial_weight_kg: parseFloat(newWeight) || 25,
        farmer_damage_pct: parseFloat(newDamage) || 0,
        device_id: newDevice || null
      })
    });
    setShowAddModal(false);
    setNewLabel('');
    onRefresh();
  };

  const ackAlert = async (alertId: string) => {
    await apiFetch(`/alerts/${alertId}/ack`, { method: 'POST' });
    onRefresh();
  };

  return (
    <div className="space-y-6">
      {/* 1. Primary Highlight Card (Full-width vibrant #1B9A46) */}
      <section className="rounded-2xl bg-[#1B9A46] text-white p-6 sm:p-7 shadow-md">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div className="space-y-2 max-w-2xl">
            <div className="text-xs font-semibold uppercase tracking-wider text-emerald-100">
              Primary Post-Harvest Priority · {user.village}, {user.district}
            </div>
            <div className="text-2xl sm:text-3xl font-bold tracking-tight leading-snug">
              {topCrate
                ? `Sell "${topCrate.label}" First — ${topCrate.shelf_life_label} remaining`
                : 'Add Your First Tomato Crate to Begin Tracking'}
            </div>
            <p className="text-sm text-emerald-50">
              {topCrate ? (
                <>
                  Projected total net value across {board.length} active crate(s):{' '}
                  <b className="text-white">₹{totalExpectedNet.toFixed(0)}</b> · Recommended market:{' '}
                  <b className="text-white">{topCrate.best_market?.market_name || 'Mysuru APMC'}</b> ({urgentCount} urgent
                  today)
                </>
              ) : (
                'Register your harvest crates to get shelf-life estimates, net mandi comparisons, and storage actions.'
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <button
              onClick={() => setShowAddModal(true)}
              className="px-5 py-3 rounded-xl bg-white text-[#14291D] hover:bg-[#F4F9F5] font-semibold text-sm shadow-sm flex items-center gap-1.5 tap-target transition"
            >
              <Plus className="w-4 h-4 text-[#1B9A46]" /> {t.addCrate}
            </button>
            {topCrate?.rescue_recommended && (
              <button
                onClick={() => onOpenRescue(topCrate.crate_id)}
                className="px-5 py-3 rounded-xl bg-[#14291D] hover:bg-black text-white font-semibold text-sm flex items-center gap-1.5 tap-target transition"
              >
                <LifeBuoy className="w-4 h-4 text-red-400" /> {t.rescueBtn}
              </button>
            )}
          </div>
        </div>
      </section>

      {/* 2. Secondary Metric Cards (2-col mobile/tablet, 4-col desktop) */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Package className="w-4 h-4 text-[#1B9A46]" /> {t.totalCrates}
            </span>
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">{board.length}</div>
          <div className="text-xs text-[#64748B] mt-1">
            {urgentCount} urgent · {board.filter((b) => b.category === 'HOLD').length} safe to hold
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Scale className="w-4 h-4 text-[#1B9A46]" /> {t.totalKg}
            </span>
            <SourceBadge source={topCrate?.weight_source || 'MANUAL'} />
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">{totalKg.toFixed(1)} kg</div>
          <div className="text-xs text-[#64748B] mt-1">Active harvest weight</div>
        </div>

        <button
          onClick={onOpenMarkets}
          className="text-left bg-white rounded-2xl border border-[#E5E7EB] hover:border-[#1B9A46] p-5 shadow-sm flex flex-col justify-between transition"
        >
          <div className="flex items-center justify-between gap-2 w-full">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <IndianRupee className="w-4 h-4 text-[#1B9A46]" /> Est. Net Return
            </span>
            <SourceBadge source="ESTIMATE" />
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">₹{totalExpectedNet.toFixed(0)}</div>
          <div className="text-xs text-[#1B9A46] font-semibold mt-1 flex items-center gap-1">
            Compare markets <ArrowRight className="w-3 h-3" />
          </div>
        </button>

        <button
          onClick={onOpenSensors}
          className="text-left bg-white rounded-2xl border border-[#E5E7EB] hover:border-[#1B9A46] p-5 shadow-sm flex flex-col justify-between transition"
        >
          <div className="flex items-center justify-between gap-2 w-full">
            <span className="text-xs font-semibold text-[#64748B] flex items-center gap-1.5">
              <Radio className="w-4 h-4 text-[#1B9A46]" /> Storage Sensors
            </span>
            <SourceBadge source={bridgePacket ? 'LIVE' : user.simulator_enabled ? 'SIMULATED' : 'SAMPLE'} />
          </div>
          <div className="text-2xl sm:text-3xl font-bold text-[#14291D] mt-2">
            {liveTemp != null ? `${liveTemp}°C` : '--'}
            {liveHum != null && <span className="text-base font-semibold text-[#64748B] ml-2">{liveHum}% RH</span>}
          </div>
          <div className="text-xs text-[#1B9A46] font-semibold mt-1 flex items-center gap-1">
            Open Live Sensors <ArrowRight className="w-3 h-3" />
          </div>
        </button>
      </section>

      {/* 3. Main Content Grid: Ranked Sell-First Board + Right Utility Column */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Ranked Sell-First Crates (8 cols) */}
        <div className="xl:col-span-8 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-lg font-bold text-[#14291D]">Sell-First Crate Queue</h2>
              <p className="text-xs text-[#64748B]">Sorted automatically by urgency, ripeness, and thermal exposure</p>
            </div>
            <SourceBadge source="ESTIMATE" />
          </div>

          {board.length === 0 ? (
            <div className="bg-white rounded-2xl border border-dashed border-[#E5E7EB] p-10 text-center space-y-3">
              <p className="font-semibold text-[#14291D]">No active crates recorded yet.</p>
              <p className="text-xs text-[#64748B]">Add your first harvested tomato crate to compute shelf-life and best mandi return.</p>
              <button
                onClick={() => setShowAddModal(true)}
                className="px-5 py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm tap-target"
              >
                {t.addCrate}
              </button>
            </div>
          ) : (
            <div className="space-y-4">
              {board.map((crate, idx) => {
                const barPct = Math.min(100, Math.max(8, (crate.shelf_life_max_days / 14) * 100));
                const barColor =
                  crate.category === 'SELL_FIRST'
                    ? 'bg-red-600'
                    : crate.category === 'SELL_SOON'
                    ? 'bg-amber-500'
                    : 'bg-[#1B9A46]';

                return (
                  <div
                    key={crate.crate_id}
                    className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm hover:shadow-md transition space-y-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2 text-xs text-[#64748B]">
                          <span className="px-2 py-0.5 rounded-md bg-[#F4F9F5] text-[#14291D] font-bold border border-[#E5E7EB]">
                            Rank #{idx + 1}
                          </span>
                          <span className="font-mono">{crate.crate_id}</span>
                        </div>
                        <h3 className="text-lg font-bold text-[#14291D] mt-1">{crate.label}</h3>
                        <div className="text-xs text-[#64748B] capitalize">
                          {crate.variety.replace('_', ' ')} · Stage: <b className="text-[#14291D]">{crate.ripeness_stage.replace('_', ' ')}</b> · Grade{' '}
                          <b className="text-[#14291D]">{crate.estimated_grade}</b>
                        </div>
                      </div>

                      <div className="flex flex-col items-end gap-1.5">
                        <CategoryBadge
                          category={crate.category}
                          label={
                            crate.category === 'SELL_FIRST'
                              ? t.sellFirst
                              : crate.category === 'SELL_SOON'
                              ? t.sellSoon
                              : t.hold
                          }
                        />
                        <RiskChip risk={crate.risk} />
                      </div>
                    </div>

                    {/* Shelf-life progress bar */}
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-[#64748B] flex items-center gap-1.5">
                          Shelf-life window: <b className="text-[#14291D]">{crate.shelf_life_label}</b>
                          <SourceBadge source="ESTIMATE" />
                        </span>
                        <span className="text-[#64748B]">Confidence: <b className="text-[#14291D]">{crate.confidence}</b></span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-gray-100 overflow-hidden">
                        <div className={`h-full rounded-full ${barColor}`} style={{ width: `${barPct}%` }} />
                      </div>
                    </div>

                    {/* Structured mini stats */}
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-[#F4F9F5] rounded-xl p-3.5 border border-[#E5E7EB] text-xs">
                      <div>
                        <div className="text-[#64748B] flex items-center gap-1">
                          Weight <SourceBadge source={crate.weight_source} />
                        </div>
                        <div className="font-bold text-[#14291D] text-sm mt-0.5">{crate.weight_kg} kg</div>
                        <div className="text-[11px] text-[#64748B]">Shrink {crate.weight_loss_pct}%</div>
                      </div>
                      <div>
                        <div className="text-[#64748B] flex items-center gap-1">
                          Storage <SourceBadge source={crate.telemetry_source} />
                        </div>
                        <div className="font-bold text-[#14291D] text-sm mt-0.5">
                          {crate.latest_temperature_c != null ? `${crate.latest_temperature_c}°C` : '--'}
                          {crate.latest_humidity_pct != null ? ` / ${crate.latest_humidity_pct}%` : ''}
                        </div>
                      </div>
                      <div className="col-span-2">
                        <div className="text-[#64748B] flex items-center gap-1">
                          Best Market Net <SourceBadge source={crate.best_market?.price_source || 'SAMPLE'} />
                        </div>
                        <div className="font-bold text-[#1B9A46] text-sm mt-0.5">
                          ₹{crate.best_market?.net_return_total_inr.toFixed(0) ?? '--'}{' '}
                          <span className="text-[#64748B] font-medium text-xs">({crate.best_market?.market_name})</span>
                        </div>
                      </div>
                    </div>

                    <div className="text-xs text-[#64748B] bg-gray-50 px-3.5 py-2.5 rounded-xl border border-[#E5E7EB]">
                      <b className="text-[#14291D]">Why:</b> {crate.why_summary}
                    </div>

                    {whyOpenId === crate.crate_id && (
                      <div className="bg-[#F4F9F5] border border-[#1B9A46]/30 rounded-xl p-4 text-xs space-y-1.5">
                        <div className="font-bold text-[#14291D]">Decision Engine Factors</div>
                        <ul className="list-disc pl-4 space-y-1 text-[#14291D]">
                          {crate.factors.map((f, i) => (
                            <li key={i}>{f}</li>
                          ))}
                        </ul>
                        <div className="text-[11px] text-[#64748B] pt-1 border-t border-[#E5E7EB]">
                          Rule ref: {crate.rule_source}
                        </div>
                      </div>
                    )}

                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        onClick={() => setWhyOpenId(whyOpenId === crate.crate_id ? null : crate.crate_id)}
                        className="px-3.5 py-2 rounded-xl bg-[#F4F9F5] hover:bg-emerald-50 text-[#14291D] border border-[#E5E7EB] font-semibold text-xs flex items-center gap-1.5 tap-target"
                      >
                        <HelpCircle className="w-3.5 h-3.5 text-[#1B9A46]" /> {t.whyBtn}
                      </button>
                      <button
                        onClick={() => onSelectCrate(crate.crate_id)}
                        className="px-3.5 py-2 rounded-xl bg-white hover:bg-gray-50 text-[#14291D] border border-[#E5E7EB] font-semibold text-xs flex items-center gap-1.5 tap-target"
                      >
                        <Wrench className="w-3.5 h-3.5 text-[#64748B]" /> {t.detailsBtn}
                      </button>
                      <button
                        onClick={() => setQrCrate(crate)}
                        className="px-3.5 py-2 rounded-xl bg-white hover:bg-gray-50 text-[#14291D] border border-[#E5E7EB] font-semibold text-xs flex items-center gap-1.5 tap-target"
                      >
                        <QrCode className="w-3.5 h-3.5 text-[#64748B]" /> QR
                      </button>
                      {crate.rescue_recommended && (
                        <button
                          onClick={() => onOpenRescue(crate.crate_id)}
                          className="ml-auto px-4 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white font-semibold text-xs flex items-center gap-1.5 tap-target"
                        >
                          <LifeBuoy className="w-3.5 h-3.5" /> {t.rescueBtn}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Right Utility Sidebar (4 cols) */}
        <aside className="xl:col-span-4 space-y-4">
          {splitPreview && (
            <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-[#1B9A46] flex items-center gap-1.5">
                  <TrendingUp className="w-4 h-4" /> Split-Sale Optimizer
                </span>
                <SourceBadge source="ESTIMATE" />
              </div>
              <div className="text-base font-bold text-[#14291D] leading-snug">{splitPreview.summary_headline}</div>
              <div className="text-xs text-[#64748B]">
                Optimized Net: <b className="text-[#14291D]">₹{splitPreview.combined_net_return_inr?.toFixed(0)}</b> vs Nearest
                Mandi ₹{splitPreview.baseline_nearest_market_inr?.toFixed(0)}
              </div>
              <button
                onClick={onOpenSplitSale}
                className="w-full py-2.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-xs flex items-center justify-center gap-1.5 tap-target"
              >
                View Split-Sale Plan <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          {/* Active Alerts Card */}
          <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
            <h3 className="font-bold text-[#14291D] text-sm flex items-center gap-1.5">
              <Bell className="w-4 h-4 text-red-600" /> Active Alerts ({unackedAlerts.length})
            </h3>
            {unackedAlerts.length === 0 ? (
              <div className="text-xs text-[#64748B]">No unacknowledged alerts.</div>
            ) : (
              <div className="space-y-2.5">
                {unackedAlerts.slice(0, 4).map((al) => (
                  <div key={al.alert_id} className="p-3 rounded-xl bg-red-50/60 border border-red-200 text-xs space-y-2">
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
                      <span className="font-medium text-[#14291D]">{al.message}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <SourceBadge source={al.source} />
                      <button
                        onClick={() => ackAlert(al.alert_id)}
                        className="px-2.5 py-1 rounded-lg bg-white border border-[#E5E7EB] font-semibold text-[#64748B] hover:text-[#14291D]"
                      >
                        Dismiss
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Connected ESP32 Sensor Feature Shortcut */}
          <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <div className="font-bold text-[#14291D] text-sm flex items-center gap-1.5">
                <Radio className="w-4 h-4 text-[#1B9A46]" /> {t.sensorBridgeTitle}
              </div>
              <SourceBadge source={bridgePacket ? 'LIVE' : 'SAMPLE'} />
            </div>
            <p className="text-xs text-[#64748B]">
              {bridgePacket
                ? `Streaming via ${bridgePacket.transport}`
                : bridgeStatus?.bridge_connected
                ? 'Preserved :5001 bridge ready — awaiting ESP32 packet'
                : 'Hardware offline — open Live Sensors for manual entry or simulator'}
            </p>
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB]">
                <div className="text-[#64748B] flex items-center gap-1"><Thermometer className="w-3.5 h-3.5" /> Temp</div>
                <div className="font-bold text-sm text-[#14291D] mt-0.5">{liveTemp != null ? `${liveTemp}°C` : '--'}</div>
              </div>
              <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB]">
                <div className="text-[#64748B] flex items-center gap-1"><Droplets className="w-3.5 h-3.5" /> RH</div>
                <div className="font-bold text-sm text-[#14291D] mt-0.5">{liveHum != null ? `${liveHum}%` : '--'}</div>
              </div>
            </div>
            <button
              onClick={onOpenSensors}
              className="w-full py-2.5 rounded-xl bg-[#14291D] hover:bg-black text-white font-semibold text-xs flex items-center justify-center gap-1.5 tap-target"
            >
              Open Live Sensors Feature <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </aside>
      </div>

      {qrCrate && (
        <CrateQRModal
          crateId={qrCrate.crate_id}
          label={qrCrate.label}
          variety={qrCrate.variety}
          harvestDate={qrCrate.harvest_date}
          onClose={() => setQrCrate(null)}
        />
      )}

      {showAddModal && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form
            onSubmit={handleAddCrate}
            className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-3.5 border border-[#E5E7EB]"
          >
            <h3 className="text-lg font-bold text-[#14291D]">Add Tomato Crate</h3>
            <input
              required
              value={newLabel}
              onChange={(e) => setNewLabel(e.target.value)}
              placeholder="Crate Label (e.g. Crate E - East Plot)"
              className="w-full p-3 rounded-xl border border-[#E5E7EB] text-sm"
            />
            <div className="grid grid-cols-2 gap-2.5">
              <select
                value={newVariety}
                onChange={(e) => setNewVariety(e.target.value)}
                className="p-3 rounded-xl border border-[#E5E7EB] text-sm"
              >
                <option value="arka_rakshak">Arka Rakshak</option>
                <option value="hybrid_sahoo">Hybrid Sahoo</option>
                <option value="arka_vikas">Arka Vikas</option>
                <option value="naati_local">Naati Local</option>
              </select>
              <select
                value={newRipeness}
                onChange={(e) => setNewRipeness(e.target.value)}
                className="p-3 rounded-xl border border-[#E5E7EB] text-sm"
              >
                <option value="mature_green">Mature Green</option>
                <option value="breaker">Breaker</option>
                <option value="turning">Turning</option>
                <option value="pink">Pink</option>
                <option value="red">Red (Full Ripe)</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="text-xs font-semibold text-[#64748B]">Weight (kg)</label>
                <input
                  type="number"
                  step="0.5"
                  value={newWeight}
                  onChange={(e) => setNewWeight(e.target.value)}
                  className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB] text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-semibold text-[#64748B]">Bruised / Damaged %</label>
                <input
                  type="number"
                  min="0"
                  max="100"
                  value={newDamage}
                  onChange={(e) => setNewDamage(e.target.value)}
                  className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB] text-sm"
                />
              </div>
            </div>
            <input
              value={newDevice}
              onChange={(e) => setNewDevice(e.target.value)}
              placeholder="Optional ESP32 Device ID (e.g. esp32-01)"
              className="w-full p-2.5 rounded-xl border border-[#E5E7EB] text-sm"
            />
            <div className="flex gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="flex-1 py-3 rounded-xl border border-[#E5E7EB] font-semibold text-sm text-[#64748B]"
              >
                Cancel
              </button>
              <button type="submit" className="flex-1 py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm">
                Save Crate
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
