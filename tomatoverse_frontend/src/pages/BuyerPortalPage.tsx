import React, { useEffect, useState } from 'react';
import {
  Search,
  MapPin,
  Lock,
  Phone,
  Truck,
  Bell,
  Store,
  ShoppingBag,
  X,
  CheckCircle2,
  SlidersHorizontal,
  UserCog
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import type { BuyerBatchListing, BuyerOfferRecord, Language, UserProfile } from '../lib/types';

interface NotificationItem {
  notification_id: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

interface Props {
  user: UserProfile;
  language: Language;
  onUserUpdated: (u: UserProfile) => void;
  showProfileModal: boolean;
  onCloseProfileModal: () => void;
}

const FALLBACK_STATES = [
  'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh', 'Goa',
  'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jharkhand', 'Karnataka', 'Kerala',
  'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya', 'Mizoram', 'Nagaland',
  'Odisha', 'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana', 'Tripura',
  'Uttar Pradesh', 'Uttarakhand', 'West Bengal', 'Delhi', 'Jammu and Kashmir', 'Puducherry'
];

export default function BuyerPortalPage({
  user,
  language,
  onUserUpdated,
  showProfileModal,
  onCloseProfileModal
}: Props) {
  const { t } = useTranslation();

  // Filters
  const [search, setSearch] = useState('');
  const [filterDistrict, setFilterDistrict] = useState('');
  const [filterState, setFilterState] = useState('');
  const [minQty, setMinQty] = useState('');
  const [maxQty, setMaxQty] = useState('');
  const [grade, setGrade] = useState('');
  const [sortBy, setSortBy] = useState<'nearest' | 'price' | 'freshness'>('nearest');

  // Data
  const [batches, setBatches] = useState<BuyerBatchListing[]>([]);
  const [offers, setOffers] = useState<BuyerOfferRecord[]>([]);
  const [mandis, setMandis] = useState<any[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  // Offer Modal
  const [selectedBatch, setSelectedBatch] = useState<BuyerBatchListing | null>(null);
  const [offerPrice, setOfferPrice] = useState('');
  const [offerQty, setOfferQty] = useState('');
  const [offerTerms, setOfferTerms] = useState<'farm_pickup' | 'delivery'>('farm_pickup');
  const [offerValidUntil, setOfferValidUntil] = useState(() => {
    const d = new Date(Date.now() + 2 * 86400000);
    return d.toISOString().slice(0, 10);
  });
  const [offerNote, setOfferNote] = useState('');
  const [offerError, setOfferError] = useState<string | null>(null);
  const [submittingOffer, setSubmittingOffer] = useState(false);

  // Buyer Profile Edit State
  const [indianStates, setIndianStates] = useState<string[]>(FALLBACK_STATES);
  const [profName, setProfName] = useState(user.name);
  const [profDistrict, setProfDistrict] = useState(user.district || '');
  const [profState, setProfState] = useState(user.state || 'Karnataka');
  const [profBusy, setProfBusy] = useState(false);
  const [profMsg, setProfMsg] = useState<string | null>(null);
  const [profErr, setProfErr] = useState<string | null>(null);

  // Change password
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmNewPw, setConfirmNewPw] = useState('');

  // Change mobile OTP
  const [newMobile, setNewMobile] = useState('');
  const [mobileOtp, setMobileOtp] = useState('');
  const [mobileOtpSent, setMobileOtpSent] = useState(false);
  const [mobileDevBanner, setMobileDevBanner] = useState<string | null>(null);

  useEffect(() => {
    setProfName(user.name);
    setProfDistrict(user.district || '');
    setProfState(user.state || 'Karnataka');
  }, [user]);

  useEffect(() => {
    apiFetch<{ states: string[] }>('/auth/states')
      .then((res) => {
        if (Array.isArray(res.states) && res.states.length) setIndianStates(res.states);
      })
      .catch(() => {});
  }, []);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams();
      if (search.trim()) qs.set('q', search.trim());
      if (filterDistrict.trim()) qs.set('district', filterDistrict.trim());
      if (filterState.trim()) qs.set('state', filterState.trim());
      if (minQty.trim()) qs.set('min_qty', minQty.trim());
      if (maxQty.trim()) qs.set('max_qty', maxQty.trim());
      if (grade) qs.set('grade', grade);
      qs.set('sort', sortBy);

      const [bRes, oRes, mRes, nRes] = await Promise.all([
        apiFetch<{ batches: BuyerBatchListing[] }>(`/mandi-connect/buyer/batches?${qs.toString()}`),
        apiFetch<{ offers: BuyerOfferRecord[] }>('/mandi-connect/buyer/offers'),
        apiFetch<{ mandis?: any[]; agmarknet?: any; latest_prices?: any[] }>('/mandi-connect/markets'),
        apiFetch<{ notifications: NotificationItem[] }>('/notifications')
      ]);
      const mandiRows = Array.isArray(mRes?.mandis) ? mRes.mandis : [];
      const agmarknetRows = Array.isArray(mRes?.agmarknet)
        ? mRes.agmarknet
        : Array.isArray(mRes?.agmarknet?.prices)
        ? mRes.agmarknet.prices
        : Array.isArray(mRes?.agmarknet?.records)
        ? mRes.agmarknet.records
        : [];
      setBatches(Array.isArray(bRes?.batches) ? bRes.batches : []);
      setOffers(Array.isArray(oRes?.offers) ? oRes.offers : []);
      setMandis([...mandiRows, ...agmarknetRows]);
      setNotifications(Array.isArray(nRes?.notifications) ? nRes.notifications : []);
    } catch (err: any) {
      setError(err?.message || 'Could not load produce listings and market prices');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, [sortBy, grade]);

  const gradeLabel = (g: string) => {
    if (g === 'A') return t('gradeA');
    if (g === 'B') return t('gradeB');
    return t('gradeC');
  };

  const ripenessLabel = (r: string) => {
    const key = `ripeness_${(r || 'turning').toLowerCase()}`;
    return t(key, { defaultValue: r });
  };

  const offerStatusLabel = (s: string) => t(`status_${s}`, { defaultValue: s });

  const deliveryStatusLabel = (s: string) => {
    const clean = `del_${(s || 'Requested').replace(/\s+/g, '_')}`;
    return t(clean, { defaultValue: s });
  };

  const openOfferModal = (batch: BuyerBatchListing) => {
    setSelectedBatch(batch);
    setOfferPrice(batch.asking_price_per_kg_inr ? String(batch.asking_price_per_kg_inr) : '');
    setOfferQty(String(Math.min(batch.available_quantity_kg, 200)));
    setOfferTerms('farm_pickup');
    setOfferNote('');
    setOfferError(null);
  };

  const handleSubmitOffer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedBatch) return;
    setOfferError(null);
    const price = Number(offerPrice);
    const qty = Number(offerQty);
    if (!Number.isFinite(price) || price <= 0) {
      setOfferError(t('errOfferPrice'));
      return;
    }
    if (!Number.isFinite(qty) || qty <= 0 || qty > selectedBatch.available_quantity_kg) {
      setOfferError(t('errOfferQty'));
      return;
    }
    setSubmittingOffer(true);
    try {
      await apiFetch('/mandi-connect/buyer/offers', {
        method: 'POST',
        body: JSON.stringify({
          batch_id: selectedBatch.batch_id,
          price_per_kg_inr: price,
          quantity_kg: qty,
          valid_until: offerValidUntil,
          pickup_terms: offerTerms,
          note: offerNote.trim() || undefined
        })
      });
      setSelectedBatch(null);
      setBanner(`${t('makeOfferBtn')} — ${selectedBatch.batch_name}`);
      await loadAll();
    } catch (err: any) {
      setOfferError(err?.message || 'Could not send your offer');
    } finally {
      setSubmittingOffer(false);
    }
  };

  const handleCancelOffer = async (offerId: string) => {
    try {
      await apiFetch(`/mandi-connect/buyer/offers/${offerId}/cancel`, { method: 'POST' });
      await loadAll();
    } catch (err: any) {
      setError(err?.message || 'Could not cancel your offer');
    }
  };

  const handleMarkRead = async (id: string) => {
    try {
      await apiFetch(`/notifications/${id}/read`, { method: 'POST' });
      setNotifications((prev) => prev.map((n) => (n.notification_id === id ? { ...n, is_read: true } : n)));
    } catch {}
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setProfErr(null);
    setProfMsg(null);
    setProfBusy(true);
    try {
      const res = await apiFetch<{ user: UserProfile }>('/settings/profile', {
        method: 'PATCH',
        body: JSON.stringify({
          name: profName.trim(),
          district: profDistrict.trim(),
          state: profState,
          language,
          preferred_language: language
        })
      });
      onUserUpdated(res.user);
      setProfMsg('Your details are saved.');
    } catch (err: any) {
      setProfErr(err?.message || 'Could not save your details');
    } finally {
      setProfBusy(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setProfErr(null);
    setProfMsg(null);
    if (newPw !== confirmNewPw) {
      setProfErr(t('errPasswordMatch'));
      return;
    }
    setProfBusy(true);
    try {
      const res = await apiFetch<{ message: string }>('/settings/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: curPw,
          new_password: newPw,
          confirm_password: confirmNewPw
        })
      });
      setCurPw('');
      setNewPw('');
      setConfirmNewPw('');
      setProfMsg(res.message);
    } catch (err: any) {
      setProfErr(err?.message || 'Could not change password');
    } finally {
      setProfBusy(false);
    }
  };

  const handleRequestMobileOtp = async () => {
    setProfErr(null);
    setProfMsg(null);
    try {
      const res = await apiFetch<{ banner?: string; dev_otp?: string; message?: string }>(
        '/settings/change-mobile/request-otp',
        {
          method: 'POST',
          body: JSON.stringify({ new_mobile_number: newMobile })
        }
      );
      setMobileOtpSent(true);
      setMobileDevBanner(
        res.banner ? `${res.banner}${res.dev_otp ? ` (OTP: ${res.dev_otp})` : ''}` : null
      );
      setProfMsg(res.message || 'Code sent');
    } catch (err: any) {
      setProfErr(err?.message || 'Could not send code (OTP)');
    }
  };

  const handleVerifyMobileOtp = async () => {
    setProfErr(null);
    setProfMsg(null);
    try {
      const res = await apiFetch<{ user: UserProfile }>('/settings/change-mobile/verify', {
        method: 'POST',
        body: JSON.stringify({ new_mobile_number: newMobile, otp: mobileOtp })
      });
      onUserUpdated(res.user);
      setMobileOtpSent(false);
      setNewMobile('');
      setMobileOtp('');
      setMobileDevBanner(null);
      setProfMsg('Mobile number changed!');
    } catch (err: any) {
      setProfErr(err?.message || 'That code did not match');
    }
  };

  const unreadNotifications = notifications.filter((n) => !n.is_read);

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-white border border-[#E5E7EB] rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-[#14291D] flex items-center gap-2">
            <ShoppingBag className="w-5 h-5 text-[#1B9A46]" />
            <span>{t('buyerPortalTitle')}</span>
          </h1>
          <p className="text-sm text-gray-600 mt-0.5">{t('buyerPortalSubtitle')}</p>
        </div>
        <div className="flex items-center gap-2 text-xs text-gray-600">
          <MapPin className="w-4 h-4 text-[#1B9A46]" />
          <span className="font-semibold text-[#14291D]">
            {user.district}, {user.state}
          </span>
        </div>
      </div>

      {banner && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-sm text-emerald-900 flex items-center justify-between">
          <span className="flex items-center gap-2 font-medium">
            <CheckCircle2 className="w-4 h-4 text-[#1B9A46]" />
            {banner}
          </span>
          <button type="button" onClick={() => setBanner(null)} className="text-emerald-700">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Notifications Strip */}
      {unreadNotifications.length > 0 && (
        <div className="bg-white border border-[#E5E7EB] rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#14291D]">
            <Bell className="w-4 h-4 text-[#1B9A46]" />
            <span>
              {t('notificationsTitle')} ({unreadNotifications.length})
            </span>
          </div>
          <div className="space-y-2">
            {unreadNotifications.slice(0, 4).map((n) => (
              <div
                key={n.notification_id}
                className="flex items-start justify-between gap-3 rounded-xl bg-emerald-50/70 border border-emerald-100 p-3 text-xs"
              >
                <div>
                  <div className="font-bold text-[#14291D]">{n.title}</div>
                  <div className="text-gray-700 mt-0.5">{n.message}</div>
                </div>
                <button
                  type="button"
                  onClick={() => handleMarkRead(n.notification_id)}
                  className="shrink-0 text-[11px] font-semibold text-[#1B9A46] hover:underline"
                >
                  {t('markRead')}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Search & Filters */}
      <div className="bg-white border border-[#E5E7EB] rounded-2xl p-4 space-y-3">
        <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-gray-500">
          <SlidersHorizontal className="w-3.5 h-3.5 text-[#1B9A46]" />
          <span>{t('availableBatchesTitle')}</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t('searchPlaceholder')}
              className="w-full rounded-xl border border-gray-300 pl-9 pr-3 py-2 text-xs focus:border-[#1B9A46] focus:outline-none"
            />
          </div>
          <input
            type="text"
            value={filterDistrict}
            onChange={(e) => setFilterDistrict(e.target.value)}
            placeholder={t('filterDistrict')}
            className="rounded-xl border border-gray-300 px-3 py-2 text-xs focus:border-[#1B9A46] focus:outline-none"
          />
          <input
            type="text"
            value={filterState}
            onChange={(e) => setFilterState(e.target.value)}
            placeholder={t('filterState')}
            className="rounded-xl border border-gray-300 px-3 py-2 text-xs focus:border-[#1B9A46] focus:outline-none"
          />
          <select
            value={grade}
            onChange={(e) => setGrade(e.target.value)}
            className="rounded-xl border border-gray-300 px-3 py-2 text-xs bg-white focus:border-[#1B9A46] focus:outline-none"
          >
            <option value="">{t('filterGrade')}</option>
            <option value="A">{t('gradeA')}</option>
            <option value="B">{t('gradeB')}</option>
            <option value="C">{t('gradeC')}</option>
          </select>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as any)}
            className="rounded-xl border border-gray-300 px-3 py-2 text-xs bg-white focus:border-[#1B9A46] focus:outline-none"
          >
            <option value="nearest">{t('sortNearest')}</option>
            <option value="price">{t('sortPrice')}</option>
            <option value="freshness">{t('sortFreshness')}</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <input
            type="number"
            min="0"
            value={minQty}
            onChange={(e) => setMinQty(e.target.value)}
            placeholder={t('filterMinQty')}
            className="w-28 rounded-xl border border-gray-300 px-3 py-1.5 text-xs focus:border-[#1B9A46] focus:outline-none"
          />
          <input
            type="number"
            min="0"
            value={maxQty}
            onChange={(e) => setMaxQty(e.target.value)}
            placeholder={t('filterMaxQty')}
            className="w-28 rounded-xl border border-gray-300 px-3 py-1.5 text-xs focus:border-[#1B9A46] focus:outline-none"
          />
          <button
            type="button"
            onClick={() => void loadAll()}
            className="rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white text-xs font-semibold px-4 py-1.5"
          >
            <Search className="w-3.5 h-3.5 inline mr-1" />
            {t('availableBatchesTitle')}
          </button>
        </div>
      </div>

      {/* Published Batches Grid */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-48 rounded-2xl bg-white border border-[#E5E7EB] animate-pulse" />
          ))}
        </div>
      ) : batches.length === 0 ? (
        <div className="bg-white border border-[#E5E7EB] rounded-2xl p-8 text-center text-sm text-gray-500">
          {t('noBatchesEmpty')}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {batches.map((b) => (
            <div
              key={b.batch_id}
              className="bg-white border border-[#E5E7EB] rounded-2xl p-5 flex flex-col justify-between gap-4 hover:shadow-sm transition"
            >
              <div className="space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-bold text-base text-[#14291D]">{b.batch_name}</div>
                    <div className="text-xs text-gray-500">
                      {b.variety} • {ripenessLabel(b.ripeness_stage)}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-emerald-50 text-[#14291D] border border-emerald-200">
                      {gradeLabel(b.grade)}
                    </span>
                    <SourceBadge source={b.source as any} />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2 rounded-xl bg-[#F4F9F5] p-3 text-xs">
                  <div>
                    <div className="text-gray-500">{t('availableQty')}</div>
                    <div className="font-bold text-[#14291D]">{b.available_quantity_kg} kg</div>
                  </div>
                  <div>
                    <div className="text-gray-500">{t('askingPrice')}</div>
                    <div className="font-bold text-[#1B9A46]">
                      {b.asking_price_per_kg_inr ? `₹${b.asking_price_per_kg_inr}/kg` : '—'}
                    </div>
                  </div>
                </div>

                <div className="text-xs text-gray-600 space-y-1">
                  <div>
                    <span className="font-semibold">{t('harvestDateLabel')}:</span> {b.harvest_date}
                  </div>
                  <div>
                    <span className="font-semibold">{t('sellerLocation')}:</span> {b.seller_district},{' '}
                    {b.seller_state}
                  </div>
                </div>

                {b.contact_locked ? (
                  <div className="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-2 text-[11px] text-amber-900 flex items-center gap-1.5">
                    <Lock className="w-3.5 h-3.5 shrink-0" />
                    <span>{t('contactLockedMsg')}</span>
                  </div>
                ) : (
                  <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-2.5 py-2 text-xs text-emerald-900 flex items-center gap-1.5">
                    <Phone className="w-3.5 h-3.5 shrink-0 text-[#1B9A46]" />
                    <span>
                      {b.seller_name} — {b.seller_phone}
                    </span>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => openOfferModal(b)}
                className="w-full rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold py-2 text-xs transition"
              >
                {t('makeOfferBtn')}
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Current Market Prices Strip */}
      <div className="bg-white border border-[#E5E7EB] rounded-2xl p-5 space-y-3">
        <div className="flex items-center gap-2 font-bold text-sm text-[#14291D]">
          <Store className="w-4 h-4 text-[#1B9A46]" />
          <span>{t('marketPricesTitle')}</span>
        </div>
        {mandis.length === 0 ? (
          <div className="text-xs text-gray-500">{t('noPricesEmpty')}</div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {mandis.slice(0, 8).map((m, idx) => {
              const pricesObj = m?.prices && typeof m.prices === 'object' ? m.prices : {};
              const gradeEntries = (['A', 'B', 'C'] as const)
                .map((g) => ({ grade: g, info: pricesObj[g] }))
                .filter((item) => item.info && item.info.price_per_kg_inr != null);
              const firstGrade = gradeEntries[0];
              const fallbackPrice = m?.modal_price_per_kg ?? m?.grade_a_price_inr ?? m?.price_per_kg_inr ?? null;
              const badgeSource =
                firstGrade?.info?.source || m?.price_source || m?.source || 'SAMPLE';
              return (
                <div
                  key={m?.market_id || m?.record_id || idx}
                  className="rounded-xl border border-[#E5E7EB] bg-[#F4F9F5] p-3 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-[#14291D] truncate">
                      {m?.name || m?.market_name || 'Market'}
                    </span>
                    <SourceBadge source={badgeSource as any} />
                  </div>
                  <div className="text-gray-600">
                    {m?.district || m?.location || ''}
                    {m?.distance_km != null ? ` · ${m.distance_km} km` : ''}
                  </div>
                  {gradeEntries.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5 pt-0.5">
                      {gradeEntries.map(({ grade: gr, info }) => (
                        <span
                          key={gr}
                          className="px-2 py-0.5 rounded-lg bg-white border border-[#E5E7EB] font-bold text-[#1B9A46]"
                        >
                          {gradeLabel(gr)}: ₹{info.price_per_kg_inr}/kg
                        </span>
                      ))}
                    </div>
                  ) : fallbackPrice != null ? (
                    <div className="font-bold text-[#1B9A46]">₹{fallbackPrice}/kg</div>
                  ) : (
                    <div className="text-[11px] text-gray-500">{t('noPricesEmpty')}</div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* My Offers & Delivery Status */}
      <div className="bg-white border border-[#E5E7EB] rounded-2xl p-5 space-y-3">
        <div className="flex items-center gap-2 font-bold text-sm text-[#14291D]">
          <Truck className="w-4 h-4 text-[#1B9A46]" />
          <span>{t('myOffersTitle')}</span>
        </div>
        {offers.length === 0 ? (
          <div className="text-xs text-gray-500">{t('noOffersEmpty')}</div>
        ) : (
          <div className="space-y-3">
            {offers.map((o) => (
              <div
                key={o.offer_id}
                className="rounded-xl border border-[#E5E7EB] p-4 flex flex-wrap items-center justify-between gap-4 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold text-sm text-[#14291D]">
                      {o.batch_name || o.variety}
                    </span>
                    <span className="px-2 py-0.5 rounded-full font-bold bg-gray-100 text-gray-800">
                      {gradeLabel(o.grade)}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full font-bold ${
                        o.status === 'accepted'
                          ? 'bg-emerald-100 text-emerald-800'
                          : o.status === 'rejected' || o.status === 'cancelled'
                          ? 'bg-red-100 text-red-700'
                          : 'bg-amber-100 text-amber-800'
                      }`}
                    >
                      {offerStatusLabel(o.status)}
                    </span>
                  </div>
                  <div className="text-gray-700">
                    ₹{o.price_per_kg_inr}/kg × {o.quantity_kg} kg ({o.seller_district}, {o.seller_state})
                  </div>
                  {o.status === 'countered' && o.counter_price_per_kg_inr && (
                    <div className="text-amber-800 font-semibold">
                      {t('counterOfferLabel')}: ₹{o.counter_price_per_kg_inr}/kg ×{' '}
                      {o.counter_quantity_kg ?? o.quantity_kg} kg {o.counter_note ? `— ${o.counter_note}` : ''}
                    </div>
                  )}
                  {o.delivery && (
                    <div className="text-emerald-800 font-semibold flex items-center gap-1.5">
                      <Truck className="w-3.5 h-3.5" />
                      <span>
                        {t('deliveryStatusLabel')}: {deliveryStatusLabel(o.delivery.status)}
                      </span>
                    </div>
                  )}
                  {o.contact_locked ? (
                    <div className="text-amber-700 flex items-center gap-1">
                      <Lock className="w-3 h-3" />
                      <span>{t('contactLockedMsg')}</span>
                    </div>
                  ) : (
                    <div className="text-[#14291D] font-semibold flex items-center gap-1.5">
                      <Phone className="w-3.5 h-3.5 text-[#1B9A46]" />
                      <span>
                        {t('sellerContactLabel')}: {o.seller_name} — {o.seller_phone}
                      </span>
                    </div>
                  )}
                </div>

                {(o.status === 'pending' || o.status === 'open' || o.status === 'countered') && (
                  <button
                    type="button"
                    onClick={() => void handleCancelOffer(o.offer_id)}
                    className="rounded-lg border border-red-200 px-3 py-1.5 text-red-700 font-semibold hover:bg-red-50"
                  >
                    {t('cancelOfferBtn')}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Submit Offer Modal */}
      {selectedBatch && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-white rounded-2xl border border-[#E5E7EB] shadow-xl p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div className="font-bold text-base text-[#14291D]">
                {t('makeOfferBtn')} — {selectedBatch.batch_name}
              </div>
              <button
                type="button"
                onClick={() => setSelectedBatch(null)}
                className="text-gray-400 hover:text-gray-700"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {offerError && (
              <div className="rounded-xl bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">
                {offerError}
              </div>
            )}

            <form onSubmit={handleSubmitOffer} className="space-y-3">
              <div>
                <label className="block text-xs font-semibold text-gray-700 mb-1">
                  {t('offerPriceLabel')}
                </label>
                <input
                  type="number"
                  step="0.5"
                  min="1"
                  value={offerPrice}
                  onChange={(e) => setOfferPrice(e.target.value)}
                  className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:border-[#1B9A46] focus:outline-none"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-gray-700 mb-1">
                  {t('offerQtyLabel')} (max {selectedBatch.available_quantity_kg} kg)
                </label>
                <input
                  type="number"
                  step="1"
                  min="1"
                  max={selectedBatch.available_quantity_kg}
                  value={offerQty}
                  onChange={(e) => setOfferQty(e.target.value)}
                  className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:border-[#1B9A46] focus:outline-none"
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-gray-700 mb-1">
                    {t('offerTermsLabel')}
                  </label>
                  <select
                    value={offerTerms}
                    onChange={(e) => setOfferTerms(e.target.value as any)}
                    className="w-full rounded-xl border border-gray-300 px-3 py-2 text-xs bg-white focus:border-[#1B9A46] focus:outline-none"
                  >
                    <option value="farm_pickup">{t('pickupFarm')}</option>
                    <option value="delivery">{t('deliveryHub')}</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-gray-700 mb-1">
                    {t('offerValidLabel')}
                  </label>
                  <input
                    type="date"
                    value={offerValidUntil}
                    onChange={(e) => setOfferValidUntil(e.target.value)}
                    className="w-full rounded-xl border border-gray-300 px-3 py-2 text-xs focus:border-[#1B9A46] focus:outline-none"
                    required
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-gray-700 mb-1">
                  {t('offerNoteLabel')}
                </label>
                <textarea
                  rows={2}
                  value={offerNote}
                  onChange={(e) => setOfferNote(e.target.value)}
                  placeholder={t('offerNotePlaceholder')}
                  className="w-full rounded-xl border border-gray-300 px-3 py-2 text-xs focus:border-[#1B9A46] focus:outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={submittingOffer}
                className="w-full rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold py-2.5 text-sm"
              >
                {t('makeOfferBtn')}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Buyer Profile Modal */}
      {showProfileModal && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4 overflow-y-auto">
          <div className="w-full max-w-lg bg-white rounded-2xl border border-[#E5E7EB] shadow-xl p-6 space-y-5 my-8">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 font-bold text-base text-[#14291D]">
                <UserCog className="w-5 h-5 text-[#1B9A46]" />
                <span>{t('profile')}</span>
              </div>
              <button
                type="button"
                onClick={onCloseProfileModal}
                className="text-gray-400 hover:text-gray-700"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {profErr && (
              <div className="rounded-xl bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">
                {profErr}
              </div>
            )}
            {profMsg && (
              <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-800">
                {profMsg}
              </div>
            )}

            <form onSubmit={handleSaveProfile} className="space-y-3 border-b border-gray-100 pb-4">
              <div>
                <label className="block text-xs font-semibold text-gray-700 mb-1">{t('fullNameLabel')}</label>
                <input
                  type="text"
                  value={profName}
                  onChange={(e) => setProfName(e.target.value)}
                  className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:border-[#1B9A46] focus:outline-none"
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-gray-700 mb-1">{t('districtLabel')}</label>
                  <input
                    type="text"
                    value={profDistrict}
                    onChange={(e) => setProfDistrict(e.target.value)}
                    className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:border-[#1B9A46] focus:outline-none"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-gray-700 mb-1">{t('stateLabel')}</label>
                  <select
                    value={profState}
                    onChange={(e) => setProfState(e.target.value)}
                    className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm bg-white focus:border-[#1B9A46] focus:outline-none"
                  >
                    {indianStates.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <button
                type="submit"
                disabled={profBusy}
                className="rounded-xl bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold px-4 py-2 text-xs"
              >
                {t('saveProfileBtn')}
              </button>
            </form>

            {/* Change Password */}
            <form onSubmit={handleChangePassword} className="space-y-2.5 border-b border-gray-100 pb-4">
              <div className="font-bold text-xs text-[#14291D]">{t('changePasswordBtn')}</div>
              <input
                type="password"
                value={curPw}
                onChange={(e) => setCurPw(e.target.value)}
                placeholder={t('currentPasswordLabel')}
                className="w-full rounded-xl border border-gray-300 px-3 py-2 text-xs"
                required
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="password"
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  placeholder={t('newPasswordLabel')}
                  className="w-full rounded-xl border border-gray-300 px-3 py-2 text-xs"
                  required
                />
                <input
                  type="password"
                  value={confirmNewPw}
                  onChange={(e) => setConfirmNewPw(e.target.value)}
                  placeholder={t('confirmPasswordLabel')}
                  className="w-full rounded-xl border border-gray-300 px-3 py-2 text-xs"
                  required
                />
              </div>
              <button
                type="submit"
                disabled={profBusy}
                className="rounded-xl border border-[#14291D] text-[#14291D] font-semibold px-4 py-1.5 text-xs hover:bg-gray-50"
              >
                {t('changePasswordBtn')}
              </button>
            </form>

            {/* OTP Mobile Change */}
            <div className="space-y-2.5">
              <div className="font-bold text-xs text-[#14291D]">
                {t('mobileLabel')}: <span className="font-mono">{user.mobile_number || user.phone}</span>
              </div>
              {mobileDevBanner && (
                <div className="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-1.5 text-[11px] text-amber-900">
                  {mobileDevBanner}
                </div>
              )}
              <div className="flex gap-2">
                <input
                  type="tel"
                  value={newMobile}
                  onChange={(e) => setNewMobile(e.target.value)}
                  placeholder={t('mobilePlaceholder')}
                  className="flex-1 rounded-xl border border-gray-300 px-3 py-2 text-xs"
                />
                <button
                  type="button"
                  onClick={() => void handleRequestMobileOtp()}
                  className="rounded-xl bg-[#14291D] text-white px-3 py-2 text-xs font-semibold"
                >
                  {t('sendOtpBtn')}
                </button>
              </div>
              {mobileOtpSent && (
                <div className="flex gap-2">
                  <input
                    type="text"
                    maxLength={6}
                    value={mobileOtp}
                    onChange={(e) => setMobileOtp(e.target.value)}
                    placeholder={t('otpLabel')}
                    className="flex-1 rounded-xl border border-gray-300 px-3 py-2 text-xs font-mono"
                  />
                  <button
                    type="button"
                    onClick={() => void handleVerifyMobileOtp()}
                    className="rounded-xl bg-[#1B9A46] text-white px-3 py-2 text-xs font-semibold"
                  >
                    {t('verifyOtpBtn')}
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
