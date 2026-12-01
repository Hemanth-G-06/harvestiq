from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.db.store import LocalEmulatorStore, get_store, utc_now_iso
from app.services.decision_engine import evaluate_crate_shelf_life
from app.services.learning_engine import compute_analytics_and_learning
from app.services.market_engine import rank_markets_for_load
from app.services.storage_advisor import get_storage_actions_for_crate


SUGGESTED_QUESTIONS = {
    "en": [
        "Which crate should I sell first?",
        "Which market gives more profit?",
        "How long can tomatoes stay in storage?",
        "Why is this crate high risk?",
        "What should I do now?",
        "How much did I lose?",
    ],
    "kn": [
        "ಯಾವ ಕ್ರೇಟ್ ಮೊದಲು ಮಾರಬೇಕು?",
        "ಯಾವ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಹೆಚ್ಚು ಲಾಭ ಸಿಗುತ್ತದೆ?",
        "ಟೊಮೆಟೊ ಎಷ್ಟು ದಿನ ಸಂಗ್ರಹಿಸಬಹುದು?",
        "ಈ ಕ್ರೇಟ್ ಏಕೆ ಹೆಚ್ಚು ಅಪಾಯದಲ್ಲಿದೆ?",
        "ಈಗ ನಾನು ಏನು ಮಾಡಬೇಕು?",
        "ನನಗೆ ಎಷ್ಟು ನಷ್ಟವಾಗಿದೆ?",
    ],
    "hi": [
        "कौन सा क्रेट पहले बेचना चाहिए?",
        "किस मंडी में ज्यादा मुनाफा मिलेगा?",
        "टमाटर कितने दिन सुरक्षित रह सकते हैं?",
        "यह क्रेट हाई रिस्क क्यों है?",
        "अभी मुझे क्या करना चाहिए?",
        "मुझे कितना नुकसान हुआ?",
    ],
}


def _detect_intent(q: str) -> str:
    text = q.lower()
    if any(k in text for k in ["sell first", "first", "urgent", "priority", "ಮೊದಲು", "ಯಾವ ಕ್ರೇಟ್", "पहले", "कौन सा"]):
        return "sell_first"
    if any(k in text for k in ["market", "profit", "price", "mandi", "mysuru", "bengaluru", "ಮಾರುಕಟ್ಟೆ", "ಲಾಭ", "ಮಂಡಿ", "मंडी", "बाजार", "मुनाफा"]):
        return "best_market"
    if any(k in text for k in ["how long", "days", "stay", "shelf", "storage", "ಎಷ್ಟು ದಿನ", "ಸಂಗ್ರಹ", "कितने दिन", "रख सकते"]):
        return "shelf_life"
    if any(k in text for k in ["why", "risk", "reason", "spoil", "ಏಕೆ", "ಅಪಾಯ", "ಕಾರಣ", "क्यों", "रिस्क", "खराब"]):
        return "why_risk"
    if any(k in text for k in ["what should i do", "action", "prevent", "help", "cooling", "ಏನು ಮಾಡಬೇಕು", "ಪರಿಹಾರ", "क्या करूं", "बचाव"]):
        return "what_to_do"
    if any(k in text for k in ["lose", "loss", "lost", "spoiled", "ನಷ್ಟ", "ಹಾಳಾಗಿದೆ", "नुकसान", "खराब हुए"]):
        return "losses"
    return "unknown"


def answer_farmer_question(
    question: str,
    uid: str,
    language: str = "en",
    crate_id: Optional[str] = None,
    user: Optional[Dict[str, Any]] = None,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    lang = language if language in ("en", "kn", "hi") else "en"
    intent = _detect_intent(question)

    crates = store.list("crates", {"uid": uid, "status": "active"})
    evals = [evaluate_crate_shelf_life(c, user=user, store=store) for c in crates]
    evals.sort(key=lambda e: (e["shelf_life_min_days"], -e["weight_kg"]))

    target_eval = None
    if crate_id:
        target_eval = next((e for e in evals if e["crate_id"] == crate_id), None)
    if not target_eval and evals:
        target_eval = evals[0]

    reply = ""
    grounded: Dict[str, Any] = {"intent": intent, "crate_count": len(evals)}

    if intent == "sell_first":
        if not evals:
            reply = {
                "en": "You have no active tomato crates recorded yet. Add your first crate to get Sell-First rankings.",
                "kn": "ನೀವು ಇನ್ನೂ ಯಾವುದೇ ಸಕ್ರಿಯ ಟೊಮೆಟೊ ಕ್ರೇಟ್ ಸೇರಿಸಿಲ್ಲ. ಮೊದಲು ಕ್ರೇಟ್ ಸೇರಿಸಿ.",
                "hi": "आपके पास अभी कोई सक्रिय टमाटर क्रेट नहीं है। कृपया पहले क्रेट जोड़ें।",
            }[lang]
        else:
            top = evals[0]
            grounded["top_crate"] = top["crate_id"]
            grounded["shelf_life"] = top["shelf_life_label"]
            reason = top["why_summary"]
            reply = {
                "en": f"Sell {top['label']} first ({top['category'].replace('_', ' ')}, {top['shelf_life_label']} left, {top['risk']} risk). Reason: {reason}",
                "kn": f"ಮೊದಲು {top['label']} ಮಾರಾಟ ಮಾಡಿ ({top['shelf_life_label']} ಉಳಿದಿದೆ, {top['risk']} ಅಪಾಯ). ಕಾರಣ: {reason}",
                "hi": f"सबसे पहले {top['label']} बेचें ({top['shelf_life_label']} बचा है, {top['risk']} जोखिम). कारण: {reason}",
            }[lang]

    elif intent == "best_market":
        if not target_eval:
            ranked = rank_markets_for_load(weight_kg=25.0, grade="B", risk="Medium", store=store)
        else:
            ranked = rank_markets_for_load(
                weight_kg=target_eval["weight_kg"],
                grade=target_eval["estimated_grade"],
                risk=target_eval["risk"],
                store=store,
            )
        best = ranked["best_market"]
        grounded["best_market"] = best["market_name"]
        grounded["net_return_total_inr"] = best["net_return_total_inr"]
        grounded["source"] = "SAMPLE"
        warn = f" Note: {ranked['highest_price_warning']}" if ranked["highest_price_not_best_net"] else ""
        reply = {
            "en": f"Best net return (SAMPLE data) is {best['market_name']}: ₹{best['net_return_total_inr']:.0f} total (₹{best['net_return_per_kg']:.2f}/kg after transport & commission).{warn}",
            "kn": f"ಅತ್ಯುತ್ತಮ ನಿವ್ವಳ ಲಾಭ (SAMPLE ದರ) {best['market_name']}: ಒಟ್ಟು ₹{best['net_return_total_inr']:.0f} (ಸಾಗಣೆ ಮತ್ತು ಕಮಿಷನ್ ಕಳೆದು ₹{best['net_return_per_kg']:.2f}/ಕೆಜಿ).",
            "hi": f"सबसे अच्छा शुद्ध मुनाफा (SAMPLE भाव) {best['market_name']} में है: कुल ₹{best['net_return_total_inr']:.0f} (भाड़ा व कमीशन के बाद ₹{best['net_return_per_kg']:.2f}/किग्रा)।",
        }[lang]

    elif intent == "shelf_life":
        if not target_eval:
            reply = {
                "en": "Add a crate first so I can estimate remaining shelf-life from ripeness and temperature.",
                "kn": "ಶೇಖರಣಾ ಅವಧಿ ಲೆಕ್ಕಹಾಕಲು ದಯವಿಟ್ಟು ಮೊದಲು ಕ್ರೇಟ್ ಸೇರಿಸಿ.",
                "hi": "भंडारण अवधि जानने के लिए कृपया पहले एक क्रेट जोड़ें।",
            }[lang]
        else:
            grounded["shelf_life_label"] = target_eval["shelf_life_label"]
            grounded["confidence"] = target_eval["confidence"]
            reply = {
                "en": f"{target_eval['label']} can stay {target_eval['shelf_life_label']} (ESTIMATE, {target_eval['confidence']} confidence). Reason: {target_eval['why_summary']}",
                "kn": f"{target_eval['label']} ಸುಮಾರು {target_eval['shelf_life_min_days']:g} ರಿಂದ {target_eval['shelf_life_max_days']:g} ದಿನಗಳವರೆಗೆ ಇರಬಹುದು (ESTIMATE, {target_eval['confidence']} ವಿಶ್ವಾಸ). ಕಾರಣ: {target_eval['why_summary']}",
                "hi": f"{target_eval['label']} लगभग {target_eval['shelf_life_min_days']:g} से {target_eval['shelf_life_max_days']:g} दिन तक रह सकता है (ESTIMATE). कारण: {target_eval['why_summary']}",
            }[lang]

    elif intent == "why_risk":
        if not target_eval:
            reply = {
                "en": "No active crates found to explain risk.",
                "kn": "ಅಪಾಯವನ್ನು ವಿವರಿಸಲು ಸಕ್ರಿಯ ಕ್ರೇಟ್‌ಗಳಿಲ್ಲ.",
                "hi": "जोखिम समझाने के लिए कोई सक्रिय क्रेट नहीं है।",
            }[lang]
        else:
            factors_txt = "; ".join(target_eval["factors"][:3])
            grounded["factors"] = target_eval["factors"]
            reply = {
                "en": f"{target_eval['label']} is {target_eval['risk']} risk because: {factors_txt}",
                "kn": f"{target_eval['label']} ({target_eval['risk']} ಅಪಾಯ) ಕಾರಣಗಳು: {factors_txt}",
                "hi": f"{target_eval['label']} ({target_eval['risk']} जोखिम) का कारण: {factors_txt}",
            }[lang]

    elif intent == "what_to_do":
        if not target_eval:
            reply = {
                "en": "Keep tomatoes in shade, never wash before storage, and add a crate to see crate-specific actions.",
                "kn": "ಟೊಮೆಟೊಗಳನ್ನು ನೆರಳಿನಲ್ಲಿ ಇಡಿ, ಸಂಗ್ರಹಣೆಗೆ ಮೊದಲು ತೊಳೆಯಬೇಡಿ, ಮತ್ತು ಕ್ರೇಟ್ ಸೇರಿಸಿ.",
                "hi": "टमाटर को छाया में रखें, भंडारण से पहले न धोएं, और क्रेट जोड़ें।",
            }[lang]
        else:
            adv = get_storage_actions_for_crate(target_eval["crate_id"], uid, store=store)
            top_act = adv["actions"][0] if adv.get("actions") else None
            grounded["top_action"] = top_act["title"] if top_act else "Monitor"
            act_text = f"{top_act['title']} — {top_act['instructions']}" if top_act else "Monitor temperature and ventilation."
            reply = {
                "en": f"For {target_eval['label']}: {act_text}",
                "kn": f"{target_eval['label']} ಗೆ ಈಗ ಮಾಡಬೇಕಾದದ್ದು: {act_text}",
                "hi": f"{target_eval['label']} के लिए अभी करें: {act_text}",
            }[lang]

    elif intent == "losses":
        analytics = compute_analytics_and_learning(uid, store=store)
        grounded["total_spoiled_kg"] = analytics["total_spoiled_kg"]
        grounded["total_loss_inr"] = analytics["total_loss_inr"]
        reply = {
            "en": f"Recorded spoilage so far is {analytics['total_spoiled_kg']} kg (estimated loss ₹{analytics['total_loss_inr']:.0f}, {analytics['loss_pct']}% of handled volume).",
            "kn": f"ಇದುವರೆಗೆ ದಾಖಲಾದ ಹಾಳಾದ ಟೊಮೆಟೊ {analytics['total_spoiled_kg']} ಕೆಜಿ (ಅಂದಾಜು ನಷ್ಟ ₹{analytics['total_loss_inr']:.0f}).",
            "hi": f"अब तक दर्ज नुकसान {analytics['total_spoiled_kg']} किग्रा है (अनुमानित नुकसान ₹{analytics['total_loss_inr']:.0f})।",
        }[lang]

    else:
        reply = {
            "en": "I didn't understand that clearly. Try asking one of the suggested questions below.",
            "kn": "ನನಗೆ ಸ್ಪಷ್ಟವಾಗಿ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಪ್ರಶ್ನೆಗಳಲ್ಲಿ ಒಂದನ್ನು ಕೇಳಿ.",
            "hi": "मैं ठीक से समझ नहीं पाया। कृपया नीचे दिए गए सुझावों में से एक पूछें।",
        }[lang]

    log_id = store.new_id("ast")
    store.set(
        "assistant_logs",
        log_id,
        {
            "log_id": log_id,
            "uid": uid,
            "language": lang,
            "question": question,
            "intent": intent,
            "reply": reply,
            "grounded_data": grounded,
            "created_at": utc_now_iso(),
        },
    )

    return {
        "intent": intent,
        "language": lang,
        "reply": reply,
        "grounded_data": grounded,
        "suggested_questions": SUGGESTED_QUESTIONS[lang],
    }
