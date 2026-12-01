import React, { useEffect, useState } from 'react';
import { TrendingUp, Users, Plus, AlertTriangle, CheckCircle2, Info, Phone, Lock } from 'lucide-react';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts';
import { apiFetch } from '../lib/api';
import { SourceBadge } from '../components/SourceBadge';
import { WaterfallChart } from '../components/WaterfallChart';
import type { BatchRecord, UserProfile } from '../lib/types';

export const MandiConnectPage: React.FC<{ user: UserProfile }> = ({ user }) => {
  const [marketsData, setMarketsData] = useState<any>(null);
  const [priceHistory, setPriceHistory] = useState<any[]>([]);
  const [buyers, setBuyers] = useState<any[]>([]);
  const [offers, setOffers] = useState<any[]>([]);
  const [farmerOffers, setFarmerOffers] = useState<any[]>([]);
  const [publishPriceMap, setPublishPriceMap] = useState<Record<string, string>>({});
  const [publishQtyMap, setPublishQtyMap] = useState<Record<string, string>>({});
  const [counterDraft, setCounterDraft] = useState<{ offerId: string; price: string; qty: string; note: string } | null>(null);
  const [batches, setBatches] = useState<BatchRecord[]>([]);
  const [calcResult, setCalcResult] = useState<any>(null);
  const [selectedWaterfall, setSelectedWaterfall] = useState<any>(null);

  // Filters
  const [locationFilter, setLocationFilter] = useState('');
  const [marketFilter, setMarketFilter] = useState('');
  const [gradeFilter, setGradeFilter] = useState('');

  // Calculator inputs
  const [calcBatchId, setCalcBatchId] = useState('');
  const [calcQty, setCalcQty] = useState('100');
  const [calcGrade, setCalcGrade] = useState('B');
  const [calcRisk, setCalcRisk] = useState('Medium');

  // Forms
  const [showManualPrice, setShowManualPrice] = useState(false);
  const [mpMarket, setMpMarket] = useState('mysuru_apmc');
  const [mpGrade, setMpGrade] = useState('B');
  const [mpPrice, setMpPrice] = useState('25');

  const [showBuyerForm, setShowBuyerForm] = useState(false);
  const [bName, setBName] = useState('');
  const [bType, setBType] = useState('wholesaler');
  const [bContact, setBContact] = useState('');
  const [bLocation, setBLocation] = useState('Bandipalya, Mysuru');
  const [bDistrict, setBDistrict] = useState('Mysuru');
  const [bDistKm, setBDistKm] = useState('14');
  const [bQty, setBQty] = useState('200');

  const [showOfferForm, setShowOfferForm] = useState(false);
  const [oBuyerId, setOBuyerId] = useState('');
  const [oGrade, setOGrade] = useState('B');
  const [oPrice, setOPrice] = useState('26');
  const [oQty, setOQty] = useState('80');
  const [oTerms, setOTerms] = useState('farm_pickup');

  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const loadAll = async () => {
    try {
      const qs = new URLSearchParams();
      if (locationFilter.trim()) qs.set('location', locationFilter.trim());
      if (marketFilter) qs.set('market_id', marketFilter);
      if (gradeFilter) qs.set('grade', gradeFilter);

      const [mRes, hRes, bRes, oRes, batRes, foRes] = await Promise.all([
        apiFetch(`/mandi-connect/markets?${qs.toString()}`),
        apiFetch(`/mandi-connect/prices/history${marketFilter ? `?market_id=${marketFilter}` : ''}`),
        apiFetch(`/mandi-connect/buyers${locationFilter ? `?location=${encodeURIComponent(locationFilter)}` : ''}`),
        apiFetch(`/mandi-connect/offers`),
        apiFetch(`/harvest-vision/batches`),
        apiFetch(`/mandi-connect/farmer/offers`).catch(() => ({ offers: [] }))
      ]);
      setMarketsData(mRes);
      setPriceHistory(hRes.history || []);
      setBuyers(bRes.buyers || []);
      setOffers(oRes.offers || []);
      setFarmerOffers(foRes.offers || []);
      setBatches(batRes.batches || []);
      if (!oBuyerId && bRes.buyers?.length > 0) setOBuyerId(bRes.buyers[0].buyer_id);
    } catch (e: any) {
      setErr(e.message || 'Could not load market prices and buyers');
    }
  };

  const runNetCalc = async () => {
    try {
      const res = await apiFetch('/mandi-connect/net-return', {
        method: 'POST',
        body: JSON.stringify({
          batch_id: calcBatchId || null,
          quantity_kg: parseFloat(calcQty) || 100,
          grade: calcGrade,
          risk_level: calcRisk
        })
      });
      setCalcResult(res);
      setSelectedWaterfall(res.best_net_option || res.options?.[0] || null);
    } catch (e: any) {
      setErr(e.message || 'Could not calculate your profit');
    }
  };

  useEffect(() => {
    loadAll();
  }, [locationFilter, marketFilter, gradeFilter]);

  useEffect(() => {
    runNetCalc();
  }, [calcBatchId, calcQty, calcGrade, calcRisk, marketsData]);

  const submitManualPrice = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    try {
      await apiFetch('/mandi-connect/prices/manual', {
        method: 'POST',
        body: JSON.stringify({
          market_id: mpMarket,
          grade: mpGrade,
          price_per_kg_inr: parseFloat(mpPrice) || 20
        })
      });
      setMsg('Market price saved.');
      setShowManualPrice(false);
      await loadAll();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const submitBuyer = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    try {
      const res = await apiFetch('/mandi-connect/buyers', {
        method: 'POST',
        body: JSON.stringify({
          name: bName,
          buyer_type: bType,
          contact: bContact,
          location: bLocation,
          district: bDistrict,
          distance_km: parseFloat(bDistKm) || 12,
          accepted_grades: ['A', 'B', 'C'],
          accepted_quantity_kg: parseFloat(bQty) || 200
        })
      });
      setMsg(`Buyer "${res.buyer.name}" added.`);
      setBName('');
      setBContact('');
      setShowBuyerForm(false);
      await loadAll();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const submitOffer = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr('');
    try {
      await apiFetch('/mandi-connect/offers', {
        method: 'POST',
        body: JSON.stringify({
          buyer_id: oBuyerId,
          grade: oGrade,
          price_per_kg_inr: parseFloat(oPrice) || 25,
          quantity_kg: parseFloat(oQty) || 50,
          valid_until: new Date(Date.now() + 86400000 * 2).toISOString().slice(0, 10),
          pickup_terms: oTerms
        })
      });
      setMsg('Buyer offer added.');
      setShowOfferForm(false);
      await loadAll();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const togglePublishBatch = async (b: BatchRecord, publish: boolean) => {
    setErr('');
    try {
      const askPrice = publishPriceMap[b.batch_id]
        ? parseFloat(publishPriceMap[b.batch_id])
        : b.asking_price_per_kg_inr ?? undefined;
      const pubQty = publishQtyMap[b.batch_id]
        ? parseFloat(publishQtyMap[b.batch_id])
        : b.published_quantity_kg || b.remaining_weight_kg;
      await apiFetch(`/harvest-vision/batches/${b.batch_id}/publish`, {
        method: 'POST',
        body: JSON.stringify({
          published: publish,
          published_quantity_kg: pubQty,
          asking_price_per_kg_inr: askPrice
        })
      });
      setMsg(publish ? `Crop batch "${b.batch_name}" is now visible to buyers.` : `Crop batch "${b.batch_name}" is now hidden from buyers.`);
      await loadAll();
    } catch (e: any) {
      setErr(e.message || 'Could not update listing');
    }
  };

  const respondToBuyerOffer = async (
    offerId: string,
    action: 'accept' | 'reject' | 'counter',
    counter?: { price: number; qty: number; note?: string }
  ) => {
    setErr('');
    try {
      await apiFetch(`/mandi-connect/offers/${offerId}/respond`, {
        method: 'POST',
        body: JSON.stringify({
          action,
          ...(action === 'counter' && counter
            ? {
                counter_price_per_kg_inr: counter.price,
                counter_quantity_kg: counter.qty,
                counter_note: counter.note || undefined
              }
            : {})
        })
      });
      setMsg(action === 'accept' ? 'Offer accepted.' : action === 'reject' ? 'Offer declined.' : 'New price sent to buyer.');
      setCounterDraft(null);
      await loadAll();
    } catch (e: any) {
      setErr(e.message || `Could not ${action} offer`);
    }
  };

  // Build chart series from timestamped price history
  const chartRows = priceHistory.map((p) => ({
    date: new Date(p.recorded_at).toLocaleDateString([], { month: 'short', day: 'numeric' }),
    price: p.price_per_kg_inr,
    label: `${p.market_name} (Gr ${p.grade})`
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-[#14291D]">MandiConnect — Market Prices, Buyers & Real Profit</h2>
          <p className="text-xs text-[#64748B]">
            Compare mandi prices and buyer offers. Real Profit = Selling Price minus Transport, Commission, and Quality Cuts.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {user.role !== 'buyer' && (
            <button
              onClick={() => setShowManualPrice((v) => !v)}
              className="px-3.5 py-2.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-xs flex items-center gap-1.5 tap-target"
            >
              <Plus className="w-4 h-4" /> Add Market Price
            </button>
          )}
          <button
            onClick={() => setShowBuyerForm((v) => !v)}
            className="px-3.5 py-2.5 rounded-xl border border-[#E5E7EB] bg-white text-[#14291D] font-semibold text-xs flex items-center gap-1.5 tap-target"
          >
            <Users className="w-4 h-4 text-[#1B9A46]" /> Add a Buyer
          </button>
          {(user.role === 'buyer' || user.role === 'admin') && (
            <button
              onClick={() => setShowOfferForm((v) => !v)}
              className="px-3.5 py-2.5 rounded-xl bg-[#14291D] text-white font-semibold text-xs flex items-center gap-1.5 tap-target"
            >
              <Plus className="w-4 h-4" /> Add Buyer Offer
            </button>
          )}
        </div>
      </div>

      {/* Agmarknet Status Banner */}
      <div className="p-3.5 rounded-xl bg-[#F4F9F5] border border-[#E5E7EB] text-xs text-[#14291D] flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-2">
          <Info className="w-4 h-4 text-[#1B9A46] shrink-0" />
          <b>Gov. Mandi Feed (Agmarknet):</b> {marketsData?.agmarknet?.message || 'Not connected until verified credentials are set.'}
        </span>
        <span className="px-2.5 py-0.5 rounded-full bg-white border border-[#E5E7EB] font-bold uppercase text-[10px]">
          {marketsData?.agmarknet?.status || 'not_connected'}
        </span>
      </div>

      {err && <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs font-semibold text-red-700">{err}</div>}
      {msg && (
        <div className="p-3 rounded-xl bg-[#F4F9F5] border border-[#1B9A46]/40 text-xs font-semibold text-[#14291D] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-[#1B9A46]" /> {msg}
        </div>
      )}

      {/* Manual Price Form */}
      {showManualPrice && (
        <form onSubmit={submitManualPrice} className="bg-white rounded-2xl border border-[#E5E7EB] p-4 shadow-sm grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
          <select value={mpMarket} onChange={(e) => setMpMarket(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB]">
            {(marketsData?.mandis || []).map((m: any) => (
              <option key={m.market_id} value={m.market_id}>{m.name}</option>
            ))}
          </select>
          <select value={mpGrade} onChange={(e) => setMpGrade(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB]">
            <option value="A">Grade A</option>
            <option value="B">Grade B</option>
            <option value="C">Grade C</option>
          </select>
          <input type="number" step="0.5" value={mpPrice} onChange={(e) => setMpPrice(e.target.value)} placeholder="₹/kg" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
          <button type="submit" className="py-2.5 rounded-xl bg-[#1B9A46] text-white font-semibold">
            Save Market Price
          </button>
        </form>
      )}

      {/* Register Buyer Form */}
      {showBuyerForm && (
        <form onSubmit={submitBuyer} className="bg-white rounded-2xl border border-[#E5E7EB] p-4 shadow-sm space-y-3 text-xs">
          <h3 className="font-bold text-sm text-[#14291D]">Add Buyer Details</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
            <input required value={bName} onChange={(e) => setBName(e.target.value)} placeholder="Buyer Name" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input required value={bType} onChange={(e) => setBType(e.target.value)} placeholder="Type (hotel/processor/wholesaler)" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input required value={bContact} onChange={(e) => setBContact(e.target.value)} placeholder="Phone (+91...)" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input required value={bLocation} onChange={(e) => setBLocation(e.target.value)} placeholder="Place / Market" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input type="number" value={bDistKm} onChange={(e) => setBDistKm(e.target.value)} placeholder="Distance (km)" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input type="number" value={bQty} onChange={(e) => setBQty(e.target.value)} placeholder="Kg they can buy" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
          </div>
          <button type="submit" className="px-4 py-2.5 rounded-xl bg-[#1B9A46] text-white font-semibold">
            Save Buyer
          </button>
        </form>
      )}

      {/* Submit Offer Form */}
      {showOfferForm && (
        <form onSubmit={submitOffer} className="bg-white rounded-2xl border border-[#E5E7EB] p-4 shadow-sm space-y-3 text-xs">
          <h3 className="font-bold text-sm text-[#14291D]">Add Buyer Offer</h3>
          <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
            <select value={oBuyerId} onChange={(e) => setOBuyerId(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB]">
              {buyers.map((b) => (
                <option key={b.buyer_id} value={b.buyer_id}>{b.name}</option>
              ))}
            </select>
            <select value={oGrade} onChange={(e) => setOGrade(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB]">
              <option value="A">Grade A</option>
              <option value="B">Grade B</option>
              <option value="C">Grade C</option>
            </select>
            <input type="number" step="0.5" value={oPrice} onChange={(e) => setOPrice(e.target.value)} placeholder="Price ₹/kg" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <input type="number" value={oQty} onChange={(e) => setOQty(e.target.value)} placeholder="Weight (kg)" className="p-2.5 rounded-xl border border-[#E5E7EB]" />
            <select value={oTerms} onChange={(e) => setOTerms(e.target.value)} className="p-2.5 rounded-xl border border-[#E5E7EB]">
              <option value="farm_pickup">Buyer Picks Up from Farm (₹0 transport)</option>
              <option value="buyer_hub">Deliver to Buyer Shop</option>
              <option value="mandi_drop">Drop at Mandi</option>
            </select>
          </div>
          <button type="submit" className="px-4 py-2.5 rounded-xl bg-[#14291D] text-white font-semibold">
            Save Offer
          </button>
        </form>
      )}

      {/* Filters + Mandi Price List */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-bold text-base text-[#14291D] flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-[#1B9A46]" /> Nearby Mandis & Today's Prices
          </h3>
          <div className="flex flex-wrap gap-2 text-xs">
            <input
              value={locationFilter}
              onChange={(e) => setLocationFilter(e.target.value)}
              placeholder="Search place (Mysuru, Bengaluru...)"
              className="p-2 rounded-xl border border-[#E5E7EB]"
            />
            <select value={marketFilter} onChange={(e) => setMarketFilter(e.target.value)} className="p-2 rounded-xl border border-[#E5E7EB]">
              <option value="">All Mandis</option>
              {(marketsData?.mandis || []).map((m: any) => (
                <option key={m.market_id} value={m.market_id}>{m.name}</option>
              ))}
            </select>
            <select value={gradeFilter} onChange={(e) => setGradeFilter(e.target.value)} className="p-2 rounded-xl border border-[#E5E7EB]">
              <option value="">All Quality Grades</option>
              <option value="A">Grade A</option>
              <option value="B">Grade B</option>
              <option value="C">Grade C</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {(marketsData?.mandis || []).map((m: any) => {
            const prices = m.prices || {};
            const hasPrices = Object.keys(prices).length > 0;
            return (
              <div key={m.market_id} className="p-4 rounded-xl border border-[#E5E7EB] bg-[#F4F9F5]/50 space-y-2 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-bold text-sm text-[#14291D]">{m.name}</div>
                    <div className="text-[#64748B]">{m.district} · {m.distance_km} km · Fee {m.commission_pct}%</div>
                  </div>
                </div>
                {hasPrices ? (
                  <div className="grid grid-cols-3 gap-1.5 pt-1">
                    {(['A', 'B', 'C'] as const).map((g) => (
                      <div key={g} className="p-2 rounded-lg bg-white border border-[#E5E7EB] text-center">
                        <div className="text-[10px] text-[#64748B]">Gr {g}</div>
                        <div className="font-bold text-sm text-[#14291D]">
                          {prices[g] ? `₹${prices[g].price_per_kg_inr}` : '--'}
                        </div>
                        {prices[g] && <SourceBadge source={prices[g].source} className="mt-0.5 text-[9px] px-1.5 py-0" />}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-2.5 rounded-lg bg-white border border-dashed border-[#E5E7EB] text-[#64748B]">
                    No prices added yet. Tap "Add Market Price" above to enter today's rate.
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Price History Trend Chart */}
        {chartRows.length > 0 && (
          <div className="pt-3 border-t border-[#E5E7EB]">
            <h4 className="font-bold text-sm text-[#14291D] mb-2">Past Price Trend</h4>
            <div className="h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartRows}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} unit="₹" />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="price" stroke="#1B9A46" strokeWidth={2} name="Price (₹/kg)" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>

      {/* Buyer Offers Side-by-Side Comparison */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
        <h3 className="font-bold text-base text-[#14291D]">Buyer Offers (Compare Side by Side)</h3>
        {offers.length === 0 ? (
          <div className="text-xs text-[#64748B] p-4 rounded-xl border border-dashed border-[#E5E7EB] text-center">
            No buyer offers yet. Buyers can send offers when you list your harvest below.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-[#E5E7EB] text-[#64748B]">
                  <th className="py-2 px-3">Buyer</th>
                  <th className="py-2 px-3">Location</th>
                  <th className="py-2 px-3">Grade</th>
                  <th className="py-2 px-3">Offer Price</th>
                  <th className="py-2 px-3">Quantity</th>
                  <th className="py-2 px-3">Terms</th>
                  <th className="py-2 px-3">Valid Until</th>
                  <th className="py-2 px-3">Source</th>
                </tr>
              </thead>
              <tbody>
                {offers.map((o) => (
                  <tr key={o.offer_id} className="border-b border-[#E5E7EB]/60">
                    <td className="py-2.5 px-3 font-bold text-[#14291D]">{o.buyer_name}</td>
                    <td className="py-2.5 px-3 text-[#64748B]">{o.buyer_location} ({o.buyer_distance_km} km)</td>
                    <td className="py-2.5 px-3 font-semibold">Grade {o.grade}</td>
                    <td className="py-2.5 px-3 font-bold text-[#1B9A46]">₹{o.price_per_kg_inr}/kg</td>
                    <td className="py-2.5 px-3">{o.quantity_kg} kg</td>
                    <td className="py-2.5 px-3">{o.pickup_terms.replace('_', ' ')}</td>
                    <td className="py-2.5 px-3">{o.valid_until}</td>
                    <td className="py-2.5 px-3"><SourceBadge source={o.source} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Farmer: Publish Batches for Buyers & Incoming Offers */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-base text-[#14291D]">List Your Harvest for Buyers</h3>
            <span className="text-[11px] font-semibold text-[#64748B]">Direct Buyer Sale</span>
          </div>
          {batches.filter((b) => b.status === 'active' || b.status === 'partial').length === 0 ? (
            <div className="text-xs text-[#64748B] p-4 rounded-xl border border-dashed border-[#E5E7EB]">
              No crop batches ready to list right now.
            </div>
          ) : (
            <div className="space-y-3">
              {batches
                .filter((b) => b.status === 'active' || b.status === 'partial')
                .map((b) => {
                  const isPub = Boolean(b.published);
                  return (
                    <div key={b.batch_id} className="p-3.5 rounded-xl border border-[#E5E7EB] bg-[#F4F9F5]/60 space-y-2 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <div className="font-bold text-[#14291D]">{b.batch_name} (Grade {b.grade})</div>
                          <div className="text-[#64748B]">Weight Left: {b.remaining_weight_kg} kg · {b.variety}</div>
                        </div>
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${isPub ? 'bg-emerald-100 text-emerald-800' : 'bg-stone-200 text-stone-700'}`}>
                          {isPub ? 'Visible to Buyers' : 'Hidden'}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          type="number"
                          step="0.5"
                          placeholder={`Your Price ₹/kg (${b.asking_price_per_kg_inr ?? 'optional'})`}
                          value={publishPriceMap[b.batch_id] ?? (b.asking_price_per_kg_inr ? String(b.asking_price_per_kg_inr) : '')}
                          onChange={(e) => setPublishPriceMap((p) => ({ ...p, [b.batch_id]: e.target.value }))}
                          className="p-2 rounded-lg border border-[#E5E7EB] bg-white"
                        />
                        <input
                          type="number"
                          step="1"
                          placeholder={`Weight kg (${b.remaining_weight_kg})`}
                          value={publishQtyMap[b.batch_id] ?? (b.published_quantity_kg ? String(b.published_quantity_kg) : String(b.remaining_weight_kg))}
                          onChange={(e) => setPublishQtyMap((p) => ({ ...p, [b.batch_id]: e.target.value }))}
                          className="p-2 rounded-lg border border-[#E5E7EB] bg-white"
                        />
                      </div>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => void togglePublishBatch(b, true)}
                          className="flex-1 py-2 rounded-lg bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold"
                        >
                          {isPub ? 'Update Price / Weight' : 'Show to Buyers'}
                        </button>
                        {isPub && (
                          <button
                            type="button"
                            onClick={() => void togglePublishBatch(b, false)}
                            className="px-3 py-2 rounded-lg border border-stone-300 text-stone-700 font-semibold hover:bg-stone-100"
                          >
                            Hide
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
            </div>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-base text-[#14291D]">Offers from Buyers</h3>
            <span className="text-[11px] font-semibold text-[#1B9A46]">{farmerOffers.length} total</span>
          </div>
          {farmerOffers.length === 0 ? (
            <div className="text-xs text-[#64748B] p-4 rounded-xl border border-dashed border-[#E5E7EB]">
              No buyer offers yet. List a crop batch on the left to get offers from buyers.
            </div>
          ) : (
            <div className="space-y-3">
              {farmerOffers.map((fo) => (
                <div key={fo.offer_id} className="p-3.5 rounded-xl border border-[#E5E7EB] space-y-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <div className="font-bold text-[#14291D]">
                        {fo.buyer_name} ({fo.buyer_district || fo.buyer_location})
                      </div>
                      <div className="text-[#64748B]">
                        {fo.batch_name || fo.variety} · ₹{fo.price_per_kg_inr}/kg × {fo.quantity_kg} kg
                      </div>
                    </div>
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                      fo.status === 'accepted' ? 'bg-emerald-100 text-emerald-800'
                        : fo.status === 'rejected' || fo.status === 'cancelled' ? 'bg-red-100 text-red-700'
                        : 'bg-amber-100 text-amber-800'
                    }`}>
                      {fo.status}
                    </span>
                  </div>
                  {fo.status === 'accepted' ? (
                    <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-2.5 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 text-emerald-950">
                        <Phone className="w-3.5 h-3.5 text-[#1B9A46] shrink-0" />
                        <div>
                          <div className="text-[11px] font-semibold text-emerald-800">Buyer&apos;s Phone Number</div>
                          <div className="font-bold text-xs text-[#14291D]">
                            {fo.buyer_contact ? fo.buyer_contact : 'Phone number not provided by buyer'}
                          </div>
                        </div>
                      </div>
                      {fo.buyer_contact && (
                        <a
                          href={`tel:${String(fo.buyer_contact).replace(/[^\d+]/g, '')}`}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#1B9A46] hover:bg-[#158038] text-white font-semibold text-xs"
                        >
                          <Phone className="w-3.5 h-3.5" /> Call
                        </a>
                      )}
                    </div>
                  ) : (fo.status === 'pending' || fo.status === 'open' || fo.status === 'countered') ? (
                    <div className="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-1.5 text-[11px] text-amber-900 flex items-center gap-1.5">
                      <Lock className="w-3 h-3 shrink-0" />
                      <span>Buyer&apos;s phone number is shown only after you accept this offer.</span>
                    </div>
                  ) : null}
                  {(fo.status === 'pending' || fo.status === 'open') && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => void respondToBuyerOffer(fo.offer_id, 'accept')}
                        className="px-3 py-1.5 rounded-lg bg-[#1B9A46] text-white font-semibold"
                      >
                        Accept
                      </button>
                      <button
                        type="button"
                        onClick={() => void respondToBuyerOffer(fo.offer_id, 'reject')}
                        className="px-3 py-1.5 rounded-lg bg-red-600 text-white font-semibold"
                      >
                        Decline
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setCounterDraft({
                            offerId: fo.offer_id,
                            price: String(fo.price_per_kg_inr),
                            qty: String(fo.quantity_kg),
                            note: ''
                          })
                        }
                        className="px-3 py-1.5 rounded-lg border border-[#14291D] text-[#14291D] font-semibold"
                      >
                        Give New Price
                      </button>
                    </div>
                  )}
                  {counterDraft && counterDraft.offerId === fo.offer_id && (
                    <div className="p-2.5 rounded-lg bg-[#F4F9F5] border border-emerald-200 space-y-2">
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          type="number"
                          step="0.5"
                          value={counterDraft.price}
                          onChange={(e) => setCounterDraft((d) => d && { ...d, price: e.target.value })}
                          placeholder="Your price ₹/kg"
                          className="p-1.5 rounded border bg-white"
                        />
                        <input
                          type="number"
                          step="1"
                          value={counterDraft.qty}
                          onChange={(e) => setCounterDraft((d) => d && { ...d, qty: e.target.value })}
                          placeholder="Weight kg"
                          className="p-1.5 rounded border bg-white"
                        />
                      </div>
                      <input
                        type="text"
                        value={counterDraft.note}
                        onChange={(e) => setCounterDraft((d) => d && { ...d, note: e.target.value })}
                        placeholder="Message for buyer (optional)"
                        className="w-full p-1.5 rounded border bg-white"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            if (!counterDraft) return;
                            void respondToBuyerOffer(fo.offer_id, 'counter', {
                              price: parseFloat(counterDraft.price) || fo.price_per_kg_inr,
                              qty: parseFloat(counterDraft.qty) || fo.quantity_kg,
                              note: counterDraft.note
                            });
                          }}
                          className="px-3 py-1 rounded bg-[#14291D] text-white font-semibold"
                        >
                          Send New Price
                        </button>
                        <button
                          type="button"
                          onClick={() => setCounterDraft(null)}
                          className="px-2 py-1 text-gray-500"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Net-Return Calculator */}
      <div className="bg-white rounded-2xl border border-[#E5E7EB] p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-bold text-base text-[#14291D]">Check Your Real Profit</h3>
            <p className="text-xs text-[#64748B]">See how much money you take home after transport, mandi fee, and quality cuts.</p>
          </div>
          <SourceBadge source="ESTIMATE" />
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div>
            <label className="font-semibold text-[#14291D]">Crop Batch (Optional)</label>
            <select value={calcBatchId} onChange={(e) => setCalcBatchId(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB]">
              <option value="">Enter Weight Myself</option>
              {batches.map((b) => (
                <option key={b.batch_id} value={b.batch_id}>{b.batch_name} ({b.remaining_weight_kg} kg)</option>
              ))}
            </select>
          </div>
          <div>
            <label className="font-semibold text-[#14291D]">Weight (kg)</label>
            <input type="number" disabled={Boolean(calcBatchId)} value={calcQty} onChange={(e) => setCalcQty(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB] disabled:bg-stone-100" />
          </div>
          <div>
            <label className="font-semibold text-[#14291D]">Quality Grade</label>
            <select disabled={Boolean(calcBatchId)} value={calcGrade} onChange={(e) => setCalcGrade(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB] disabled:bg-stone-100">
              <option value="A">Grade A</option>
              <option value="B">Grade B</option>
              <option value="C">Grade C</option>
            </select>
          </div>
          <div>
            <label className="font-semibold text-[#14291D]">Spoilage Risk</label>
            <select disabled={Boolean(calcBatchId)} value={calcRisk} onChange={(e) => setCalcRisk(e.target.value)} className="mt-1 w-full p-2.5 rounded-xl border border-[#E5E7EB] disabled:bg-stone-100">
              <option value="Low">Low</option>
              <option value="Medium">Medium</option>
              <option value="High">High</option>
            </select>
          </div>
        </div>

        {calcResult?.highest_price_not_best_net && calcResult?.highest_price_warning && (
          <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-300 text-xs font-semibold text-amber-950 flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
            <span>{calcResult.highest_price_warning}</span>
          </div>
        )}

        {selectedWaterfall && <WaterfallChart market={selectedWaterfall} />}

        {(calcResult?.options || []).length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
            {calcResult.options.map((opt: any) => (
              <button
                key={opt.target_id}
                onClick={() => setSelectedWaterfall(opt)}
                className={`p-3 rounded-xl border text-left flex items-center justify-between transition ${
                  selectedWaterfall?.target_id === opt.target_id
                    ? 'border-[#1B9A46] bg-[#F4F9F5]'
                    : 'border-[#E5E7EB] hover:bg-stone-50'
                }`}
              >
                <div>
                  <div className="font-bold text-[#14291D]">{opt.name}</div>
                  <div className="text-[#64748B]">
                    Sale Price ₹{opt.selling_price_per_kg}/kg · Transport ₹{opt.transport_cost_inr} · Fee ₹{opt.commission_inr}
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-extrabold text-sm text-[#1B9A46]">₹{opt.net_return_total_inr}</div>
                  <div className="text-[11px] text-[#64748B]">₹{opt.net_return_per_kg}/kg profit</div>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
