from __future__ import annotations

import json
from typing import Any, Dict, Optional

from app.db.database import Database, get_db, new_id, utc_now_iso
from app.modules.dashboard.service import get_dashboard_summary
from app.modules.mandi_connect.service import calculate_net_return_comparison

SUGGESTED_QUESTIONS = {
    "en": [
        "Which batch should I sell first?",
        "Which market gives the best net return?",
        "What is the storage sensor status?",
        "Any pending deliveries or recent sales?",
    ],
    "kn": [
        "ಯಾವ ಬ್ಯಾಚ್ ಮೊದಲು ಮಾರಬೇಕು?",
        "ಯಾವ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಹೆಚ್ಚು ನಿವ್ವಳ ಲಾಭ ಸಿಗುತ್ತದೆ?",
        "ಶೇಖರಣಾ ಸೆನ್ಸರ್ ಸ್ಥಿತಿ ಏನು?",
        "ಬಾಕಿ ಇರುವ ಸಾಗಣೆ ಮತ್ತು ಮಾರಾಟ ವಿವರ ಏನು?",
    ],
    "hi": [
        "कौन सा बैच पहले बेचना चाहिए?",
        "किस मंडी में सबसे ज्यादा शुद्ध मुनाफा मिलेगा?",
        "स्टोरेज सेंसर की स्थिति क्या है?",
        "पेंडिंग डिलीवरी और हाल की बिक्री क्या है?",
    ],
}


def _detect_intent(q: str) -> str:
    text = q.lower()
    if any(k in text for k in ["sell first", "first", "batch", "urgent", "priority", "ಮೊದಲು", "ಬ್ಯಾಚ್", "पहले", "बैच"]):
        return "sell_first"
    if any(k in text for k in ["market", "profit", "price", "mandi", "buyer", "offer", "ಮಾರುಕಟ್ಟೆ", "ಲಾಭ", "ಮಂಡಿ", "मंडी", "मुनाफा"]):
        return "best_market"
    if any(k in text for k in ["sensor", "temp", "humidity", "fresh", "risk", "storage", "ಸೆನ್ಸರ್", "ಶೇಖರಣೆ", "सेंसर", "तापमान"]):
        return "sensor_status"
    if any(k in text for k in ["delivery", "logistics", "transport", "sale", "sold", "ಸಾಗಣೆ", "ಮಾರಾಟ", "डिलीवरी", "बिक्री"]):
        return "logistics_sales"
    return "general"


def answer_farmer_question(
    question: str,
    user: Dict[str, Any],
    language: str = "en",
    batch_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    lang = language if language in ("en", "kn", "hi") else "en"
    intent = _detect_intent(question)
    dash = get_dashboard_summary(user=user, db=db)

    top_rec = dash.get("top_recommendation")
    sensor = dash.get("sensor_summary", {})
    grounded: Dict[str, Any] = {
        "intent": intent,
        "active_batches": dash["active_batches_count"],
        "remaining_kg": dash["remaining_kg_total"],
    }

    if intent == "sell_first":
        if not top_rec:
            reply = {
                "en": "You have no active batches yet. Register a batch in HarvestVision to get Sell-First priorities.",
                "kn": "ನೀವು ಇನ್ನೂ ಸಕ್ರಿಯ ಬ್ಯಾಚ್‌ಗಳನ್ನು ನೋಂದಾಯಿಸಿಲ್ಲ. ದಯವಿಟ್ಟು HarvestVision ನಲ್ಲಿ ಬ್ಯಾಚ್ ಸೇರಿಸಿ.",
                "hi": "आपके पास अभी कोई सक्रिय बैच नहीं है। कृपया HarvestVision में बैच दर्ज करें।",
            }[lang]
        else:
            grounded["batch_id"] = top_rec["batch_id"]
            grounded["category"] = top_rec["category"]
            reply = {
                "en": f"Sell {top_rec['batch_name']} ({top_rec['batch_id']}) first — {top_rec['category']}, {top_rec['days_left_range_label']} left, best option {top_rec['best_market_or_buyer']} (~₹{top_rec['expected_net_inr']:.0f} net).",
                "kn": f"ಮೊದಲು {top_rec['batch_name']} ({top_rec['batch_id']}) ಮಾರಾಟ ಮಾಡಿ — {top_rec['days_left_range_label']} ಉಳಿದಿದೆ, ಉತ್ತಮ ಮಾರುಕಟ್ಟೆ {top_rec['best_market_or_buyer']} (~₹{top_rec['expected_net_inr']:.0f}).",
                "hi": f"सबसे पहले {top_rec['batch_name']} ({top_rec['batch_id']}) बेचें — {top_rec['days_left_range_label']} शेष, सर्वोत्तम विकल्प {top_rec['best_market_or_buyer']} (~₹{top_rec['expected_net_inr']:.0f} शुद्ध)।",
            }[lang]

    elif intent == "best_market":
        comp = calculate_net_return_comparison(quantity_kg=100.0, grade="B", risk_level="Medium", db=db)
        best = comp.get("best_net_option")
        if not best:
            reply = {
                "en": "No market prices or buyer offers are entered yet. Add prices in MandiConnect or enable Admin Test Mode.",
                "kn": "ಮಾರುಕಟ್ಟೆ ದರಗಳು ಇನ್ನೂ ಲಭ್ಯವಿಲ್ಲ. MandiConnect ನಲ್ಲಿ ದರ ಸೇರಿಸಿ.",
                "hi": "अभी मंडी भाव उपलब्ध नहीं हैं। कृपया MandiConnect में भाव दर्ज करें।",
            }[lang]
        else:
            grounded["best_target"] = best["name"]
            grounded["net_per_kg"] = best["net_return_per_kg"]
            reply = {
                "en": f"Best net return ({best['price_source']}): {best['name']} at ₹{best['net_return_per_kg']}/kg net (₹{best['net_return_total_inr']:.0f} for 100 kg after transport & commission).",
                "kn": f"ಅತ್ಯುತ್ತಮ ನಿವ್ವಳ ಲಾಭ ({best['price_source']}): {best['name']} ನಲ್ಲಿ ₹{best['net_return_per_kg']}/ಕೆಜಿ (100 ಕೆಜಿಗೆ ₹{best['net_return_total_inr']:.0f}).",
                "hi": f"सर्वोत्तम शुद्ध मुनाफा ({best['price_source']}): {best['name']} में ₹{best['net_return_per_kg']}/किग्रा (100 किग्रा पर ₹{best['net_return_total_inr']:.0f})।",
            }[lang]

    elif intent == "sensor_status":
        grounded["sensor"] = sensor
        if sensor.get("temperature_c") is not None:
            reply = {
                "en": f"FreshGuard ({sensor['source']}): {sensor['temperature_c']}°C, {sensor['humidity_pct']}% RH. Status: {sensor['status_message']}. Open alerts: {dash['open_alerts_count']}.",
                "kn": f"FreshGuard ({sensor['source']}): {sensor['temperature_c']}°C, {sensor['humidity_pct']}% ತೇವಾಂಶ. ಎಚ್ಚರಿಕೆಗಳು: {dash['open_alerts_count']}.",
                "hi": f"FreshGuard ({sensor['source']}): {sensor['temperature_c']}°C, {sensor['humidity_pct']}% नमी। अलर्ट: {dash['open_alerts_count']}।",
            }[lang]
        else:
            reply = {
                "en": f"Sensor is currently offline ({sensor['status_message']}). Open alerts: {dash['open_alerts_count']}.",
                "kn": f"ಸೆನ್ಸರ್ ಪ್ರಸ್ತುತ ಆಫ್‌ಲೈನ್ ಆಗಿದೆ ({sensor['status_message']}).",
                "hi": f"सेंसर अभी ऑफ़लाइन है ({sensor['status_message']})।",
            }[lang]

    elif intent == "logistics_sales":
        reply = {
            "en": f"You have {dash['pending_deliveries_count']} pending delivery request(s), {dash['recent_sales_count']} completed sale(s), and {dash['remaining_kg_total']} kg remaining across {dash['active_batches_count']} active batch(es).",
            "kn": f"{dash['pending_deliveries_count']} ಬಾಕಿ ಸಾಗಣೆ ವಿನಂತಿಗಳು, {dash['recent_sales_count']} ಪೂರ್ಣಗೊಂಡ ಮಾರಾಟಗಳು, ಮತ್ತು {dash['remaining_kg_total']} ಕೆಜಿ ದಾಸ್ತಾನು ಉಳಿದಿದೆ.",
            "hi": f"आपके पास {dash['pending_deliveries_count']} पेंडिंग डिलीवरी, {dash['recent_sales_count']} पूर्ण बिक्री, और {dash['remaining_kg_total']} किग्रा स्टॉक शेष है।",
        }[lang]

    else:
        reply = {
            "en": f"Dashboard summary: {dash['active_batches_count']} active batches ({dash['remaining_kg_total']} kg), {dash['open_alerts_count']} open alerts. Ask one of the suggested questions below.",
            "kn": f"ಡ್ಯಾಶ್‌ಬೋರ್ಡ್: {dash['active_batches_count']} ಸಕ್ರಿಯ ಬ್ಯಾಚ್ ({dash['remaining_kg_total']} ಕೆಜಿ). ಕೆಳಗಿನ ಪ್ರಶ್ನೆಗಳಲ್ಲಿ ಒಂದನ್ನು ಕೇಳಿ.",
            "hi": f"डैशबोर्ड: {dash['active_batches_count']} सक्रिय बैच ({dash['remaining_kg_total']} किग्रा)। नीचे दिए गए सुझावों में से पूछें।",
        }[lang]

    db.execute(
        """
        INSERT INTO assistant_logs (log_id, uid, language, question, intent, reply, grounded_data_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (new_id("ast"), user["uid"], lang, question, intent, reply, json.dumps(grounded), utc_now_iso()),
    )

    return {
        "success": True,
        "intent": intent,
        "language": lang,
        "reply": reply,
        "grounded_data": grounded,
        "suggested_questions": SUGGESTED_QUESTIONS[lang],
    }
