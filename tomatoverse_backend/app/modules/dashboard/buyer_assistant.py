from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.modules.mandi_connect.service import (
    list_buyer_own_offers,
    list_mandis_and_prices,
    list_published_batches_for_buyer,
)

SUPPORTED_LANGUAGES = ("en", "kn", "hi", "te", "ta", "ml", "mr", "ur")

BUYER_SUGGESTED_QUESTIONS: Dict[str, List[str]] = {
    "en": [
        "Which tomato batches are available near my district?",
        "What is the current price of tomatoes?",
        "Which batch has the best quality?",
        "How much quantity is available?",
        "How can I contact the seller?",
        "What is the status of my purchase offer?",
    ],
    "kn": [
        "ನನ್ನ ಜಿಲ್ಲೆಯ ಹತ್ತಿರ ಯಾವ ಟೊಮೆಟೊ ಬ್ಯಾಚ್‌ಗಳು ಲಭ್ಯವಿವೆ?",
        "ಟೊಮೆಟೊದ ಪ್ರಸ್ತುತ ಬೆಲೆ ಎಷ್ಟು?",
        "ಯಾವ ಬ್ಯಾಚ್ ಅತ್ಯುತ್ತಮ ಗುಣಮಟ್ಟವನ್ನು ಹೊಂದಿದೆ?",
        "ಎಷ್ಟು ಪ್ರಮಾಣದ ಟೊಮೆಟೊ ಲಭ್ಯವಿದೆ?",
        "ಮಾರಾಟಗಾರರನ್ನು ನಾನು ಹೇಗೆ ಸಂಪರ್ಕಿಸಬಹುದು?",
        "ನನ್ನ ಖರೀದಿ ಆಫರ್ ಸ್ಥಿತಿ ಏನು?",
    ],
    "hi": [
        "मेरे जिले के पास कौन से टमाटर बैच उपलब्ध हैं?",
        "टमाटर का वर्तमान भाव क्या है?",
        "किस बैच की गुणवत्ता सबसे अच्छी है?",
        "कितनी मात्रा उपलब्ध है?",
        "मैं विक्रेता से संपर्क कैसे कर सकता हूँ?",
        "मेरे खरीद ऑफर की स्थिति क्या है?",
    ],
    "te": [
        "నా జిల్లా సమీపంలో ఏ టమోటా బ్యాచ్‌లు అందుబాటులో ఉన్నాయి?",
        "టమోటా ప్రస్తుత ధర ఎంత?",
        "ఏ బ్యాచ్ అత్యుత్తమ నాಣ್ಯత కలిగి ఉంది?",
        "ఎంత పరిమాణం అందుబాటులో ఉంది?",
        "నేను విక్రేతను ఎలా సంప్రదించగలను?",
        "నా కొనుగోలు ఆఫర్ స్థితి ఏమిటి?",
    ],
    "ta": [
        "என் மாவட்டத்திற்கு அருகில் எந்த தக்காளி தொகுப்புகள் கிடைக்கின்றன?",
        "தக்காளியின் தற்போதைய விலை என்ன?",
        "எந்த தொகுப்பு சிறந்த தரம் கொண்டது?",
        "எவ்வளவு அளவு கிடைக்கிறது?",
        "விற்பனையாளரை எப்படி தொடர்பு கொள்வது?",
        "எனது கொள்முதல் சலுகையின் நிலை என்ன?",
    ],
    "ml": [
        "എന്റെ ജില്ലയ്ക്ക് സമീപം ഏതൊക്കെ തക്കാളി ബാച്ചുകൾ ലഭ്യമാണ്?",
        "തക്കാളിയുടെ ഇപ്പോഴത്തെ വില എത്രയാണ്?",
        "ഏത് ബാച്ചിനാണ് ഏറ്റവും മികച്ച ഗുണനിലവാരം?",
        "എത്ര അളവ് ലഭ്യമാണ്?",
        "വിൽപ്പനക്കാരനെ എങ്ങനെ ബന്ധപ്പെടാം?",
        "എന്റെ വാങ്ങൽ ഓഫറിന്റെ നില എന്താണ്?",
    ],
    "mr": [
        "माझ्या जिल्ह्याजवळ कोणते टोमॅटो बॅच उपलब्ध आहेत?",
        "टोमॅटोचा सध्याचा भाव काय आहे?",
        "कोणत्या बॅचची गुणवत्ता सर्वोत्तम आहे?",
        "किती प्रमाण उपलब्ध आहे?",
        "मी विक्रेत्याशी संपर्क कसा साधू शकतो?",
        "माझ्या खरेदी ऑफरची स्थिती काय आहे?",
    ],
    "ur": [
        "میرے ضلع کے قریب ٹماٹر کے کون سے بیچ دستیاب ہیں؟",
        "ٹماٹر کی موجودہ قیمت کیا ہے؟",
        "کس بیچ کا معیار سب سے اچھا ہے؟",
        "کتنی مقدار دستیاب ہے؟",
        "میں فروخت کنندہ سے کیسے رابطہ کر سکتا ہوں؟",
        "میری خریداری کی پیشکش کی حیثیت کیا ہے؟",
    ],
}


def _detect_buyer_intent(question: str) -> str:
    q = question.lower().strip()
    if any(
        k in q
        for k in [
            "offer", "status", "pending", "accepted", "rejected", "counter",
            "ಆಫರ್", "ಸ್ಥಿತಿ", "ऑफर", "स्थिति", "ఆఫర్", "స్థితి", "சலுகை", "நிலை",
            "ഓഫർ", "നില", "ऑफरची", "پیشکش", "حیثیت",
        ]
    ):
        return "offer_status"
    if any(
        k in q
        for k in [
            "contact", "phone", "call", "seller", "number", "ಸಂಪರ್ಕ", "ಮಾರಾಟಗಾರ",
            "संपर्क", "विक्रेता", "సంప్రదించ", "విక్రేత", "தொடர்பு", "விற்பனையாளர்",
            "ബന്ധപ്പെട", "വിൽപ്പന", "विक्रेत्याशी", "رابطہ", "فروخت",
        ]
    ):
        return "contact_seller"
    if any(
        k in q
        for k in [
            "quality", "best", "grade", "ಗುಣಮಟ್ಟ", "ಅತ್ಯುತ್ತಮ", "गुणवत्ता", "अच्छी",
            "నాణ్యత", "தரம்", "ഗുണനിലവാരം", "सर्वोत्तम", "معیار", "اچھا",
        ]
    ):
        return "best_quality"
    if any(
        k in q
        for k in [
            "price", "rate", "mandi", "cost", "₹", "ಬೆಲೆ", "ದರ", "भाव", "कीमत",
            "ధర", "விலை", "വില", "किंमत", "قیمت",
        ]
    ):
        return "current_price"
    if any(
        k in q
        for k in [
            "how much", "quantity", "kg", "stock", "volume", "ಪ್ರಮಾಣ", "ಎಷ್ಟು",
            "मात्रा", "कितनी", "పరిమాణం", "ఎంత", "அளவு", "எவ்வளவு",
            "അളവ്", "എത്ര", "किती", "مقدار", "کتنی",
        ]
    ):
        return "available_quantity"
    if any(
        k in q
        for k in [
            "batch", "near", "district", "available", "tomato", "which",
            "ಜಿಲ್ಲೆ", "ಬ್ಯಾಚ್", "ಲಭ್ಯ", "ಹತ್ತಿರ",
            "जिला", "जिले", "बैच", "उपलब्ध", "पास",
            "జిల్లా", "బ్యాచ్", "సమీప", "అందుబాటు",
            "மாவட்ட", "தொகுப்", "கிடைக்", "அருக",
            "ജില്ല", "ബാച്ച", "ലഭ്യ", "സമീപ",
            "जिल्ह", "बॅच", "जवळ", "उपलब्ध",
            "ضلع", "بیچ", "دستیاب", "قریب",
        ]
    ):
        return "batches_near_district"
    return "unknown"


def _extract_entities(question: str, buyer_district: str, all_batches: List[Dict[str, Any]]) -> Dict[str, Any]:
    q_low = question.lower()
    grade_match = re.search(r"\bgrade\s*([abc])\b", q_low)
    grade = grade_match.group(1).upper() if grade_match else None

    qty_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:kg|kilo)", q_low)
    min_qty = float(qty_match.group(1)) if qty_match else None

    district = buyer_district
    known_districts = {str(b.get("seller_district") or "").strip() for b in all_batches if b.get("seller_district")}
    known_districts.update({"Mysuru", "Mandya", "Hassan", "Bengaluru"})
    for d in known_districts:
        if d and d.lower() in q_low:
            district = d
            break

    return {"grade": grade, "min_qty": min_qty, "district": district}


def _render_template(lang: str, key: str, **kw: Any) -> str:
    templates: Dict[str, Dict[str, str]] = {
        "unavailable": {
            "en": "That information is currently unavailable in the database.",
            "kn": "ಈ ಮಾಹಿತಿ ಪ್ರಸ್ತುತ ಡೇಟಾಬೇಸ್‌ನಲ್ಲಿ ಲಭ್ಯವಿಲ್ಲ.",
            "hi": "यह जानकारी वर्तमान में डेटाबेस में उपलब्ध नहीं है।",
            "te": "ఈ సమాచారం ప్రస్తుతం డేటాబేస్‌లో అందుబాటులో లేదు.",
            "ta": "இந்த தகவல் தற்போது தரவுத்தளத்தில் கிடைக்கவில்லை.",
            "ml": "ഈ വിവരം നിലവിൽ ഡാറ്റാബേസിൽ ലഭ്യമല്ല.",
            "mr": "ही माहिती सध्या डेटाबेसमध्ये उपलब्ध नाही.",
            "ur": "یہ معلومات فی الحال ڈیٹا بیس میں دستیاب نہیں ہیں۔",
        },
        "unknown": {
            "en": "I could not understand your question clearly. Please tap one of the suggested questions below.",
            "kn": "ನಿಮ್ಮ ಪ್ರಶ್ನೆ ಸ್ಪಷ್ಟವಾಗಿ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಸೂಚಿಸಿದ ಪ್ರಶ್ನೆಗಳಲ್ಲಿ ಒಂದನ್ನು ಆಯ್ಕೆಮಾಡಿ.",
            "hi": "मैं आपका प्रश्न ठीक से समझ नहीं पाया। कृपया नीचे दिए गए सुझावों में से एक चुनें।",
            "te": "మీ ప్రశ్న నాకు స్పష్టంగా అర్థం కాలేదు. దయచేసి క్రింది సూచించిన ప్రశ్నలలో ఒకదాన్ని ఎంచుకోండి.",
            "ta": "உங்கள் கேள்வி தெளிவாகப் புரியவில்லை. கீழே உள்ள பரிந்துரைக்கப்பட்ட கேள்விகளில் ஒன்றைத் தேர்ந்தெடுக்கவும்.",
            "ml": "നിങ്ങളുടെ ചോദ്യം വ്യക്തമായി മനസ്സിലായില്ല. താഴെയുള്ള ചോദ്യങ്ങളിൽ ഒന്ന് തിരഞ്ഞെടുക്കുക.",
            "mr": "मला तुमचा प्रश्न नीट समजला नाही. कृपया खालील सुचवलेल्या प्रश्नांपैकी एक निवडा.",
            "ur": "میں آپ کا سوال واضح طور پر نہیں سمجھ سکا۔ براہ کرم نیچے دیے گئے تجویز کردہ سوالات میں سے ایک منتخب کریں۔",
        },
        "batches_found": {
            "en": "{count} published tomato batch(es) found ({district}): {items}.",
            "kn": "{district} ಹತ್ತಿರ {count} ಟೊಮೆಟೊ ಬ್ಯಾಚ್‌ಗಳು ಲಭ್ಯವಿವೆ: {items}.",
            "hi": "{district} क्षेत्र में {count} टमाटर बैच उपलब्ध हैं: {items}।",
            "te": "{district} వద్ద {count} టమోటా బ్యాచ్‌లు అందుబాటులో ఉన్నాయి: {items}.",
            "ta": "{district} அருகே {count} தக்காளி தொகுப்புகள் கிடைக்கின்றன: {items}.",
            "ml": "{district} സമീപം {count} തക്കാളി ബാച്ചുകൾ ലഭ്യമാണ്: {items}.",
            "mr": "{district} जवळ {count} टोमॅटो बॅच उपलब्ध आहेत: {items}.",
            "ur": "{district} کے قریب {count} ٹماٹر بیچ دستیاب ہیں: {items}۔",
        },
        "price_summary": {
            "en": "Current market prices: {items}.",
            "kn": "ಪ್ರಸ್ತುತ ಮಾರುಕಟ್ಟೆ ಬೆಲೆಗಳು: {items}.",
            "hi": "वर्तमान मंडी भाव: {items}।",
            "te": "ప్రస్తుత మార్కెట్ ధరలు: {items}.",
            "ta": "தற்போதைய சந்தை விலைகள்: {items}.",
            "ml": "നിലവിലെ വിപണി വിലകൾ: {items}.",
            "mr": "सध्याचे बाजार भाव: {items}.",
            "ur": "موجودہ منڈی کی قیمتیں: {items}۔",
        },
        "best_quality": {
            "en": "Best available quality batch: {name} (Grade {grade}, {ripeness}, {qty} kg in {district}, ₹{price}/kg).",
            "kn": "ಅತ್ಯುತ್ತಮ ಗುಣಮಟ್ಟದ ಬ್ಯಾಚ್: {name} (ಗ್ರೇಡ್ {grade}, {ripeness}, {qty} ಕೆಜಿ, {district}, ₹{price}/ಕೆಜಿ).",
            "hi": "सर्वोत्तम गुणवत्ता वाला बैच: {name} (ग्रेड {grade}, {ripeness}, {qty} किग्रा, {district}, ₹{price}/किग्रा)।",
            "te": "అత్యుత్తమ నాణ్యత బ్యాచ్: {name} (గ్రేడ్ {grade}, {ripeness}, {qty} కిలోలు, {district}, ₹{price}/కిలో).",
            "ta": "சிறந்த தரம் கொண்ட தொகுப்பு: {name} (தரம் {grade}, {ripeness}, {qty} கிலோ, {district}, ₹{price}/கிலோ).",
            "ml": "ഏറ്റവും മികച്ച ഗുണനിലവാരമുള്ള ബാച്ച്: {name} (ഗ്രേഡ് {grade}, {ripeness}, {qty} കി.ഗ്രാം, {district}, ₹{price}/കി.ഗ്രാം).",
            "mr": "सर्वोत्तम गुणवत्तेचा बॅच: {name} (ग्रेड {grade}, {ripeness}, {qty} किलो, {district}, ₹{price}/किलो).",
            "ur": "بہترین معیار کا بیچ: {name} (گریڈ {grade}، {ripeness}، {qty} کلوگرام، {district}، ₹{price}/کلو)۔",
        },
        "total_qty": {
            "en": "Total available across {count} published batch(es): {total_kg} kg.",
            "kn": "{count} ಪ್ರಕಟಿತ ಬ್ಯಾಚ್‌ಗಳಲ್ಲಿ ಒಟ್ಟು {total_kg} ಕೆಜಿ ಲಭ್ಯವಿದೆ.",
            "hi": "{count} प्रकाशित बैचों में कुल {total_kg} किग्रा उपलब्ध है।",
            "te": "{count} బ్యాచ్‌లలో మొత్తం {total_kg} కిలోలు అందుబాటులో ఉంది.",
            "ta": "{count} தொகுப்புகளில் மொத்தம் {total_kg} கிலோ கிடைக்கிறது.",
            "ml": "{count} ബാച്ചുകളിലായി ആകെ {total_kg} കിലോഗ്രാം ലഭ്യമാണ്.",
            "mr": "{count} बॅचमध्ये एकूण {total_kg} किलो उपलब्ध आहे.",
            "ur": "{count} دستیاب بیچوں میں کل {total_kg} کلوگرام موجود ہے۔",
        },
        "contact_locked": {
            "en": "Seller phone numbers are shared only after the farmer accepts your offer. You can submit an offer with a note in MandiConnect.",
            "kn": "ರೈತರು ನಿಮ್ಮ ಆಫರ್ ಅನ್ನು ಸ್ವೀಕರಿಸಿದ ನಂತರವೇ ಮಾರಾಟಗಾರರ ಫೋನ್ ಸಂಖ್ಯೆ ತೋರಿಸಲಾಗುತ್ತದೆ.",
            "hi": "किसान द्वारा आपका ऑफर स्वीकार करने के बाद ही विक्रेता का फोन नंबर दिखाया जाता है।",
            "te": "రైతు మీ ఆఫర్‌ను అంగీకరించిన తర్వాతే విక్రేత ఫోన్ నంబర్ కనిపిస్తుంది.",
            "ta": "விவசாயி உங்கள் சலுகையை ஏற்ற பிறகே விற்பனையாளர் தொலைபேசி எண் காட்டப்படும்.",
            "ml": "കർഷകൻ നിങ്ങളുടെ ഓഫർ സ്വീകരിച്ച ശേഷം മാത്രമേ വിൽപ്പനക്കാരന്റെ ഫോൺ നമ്പർ കാണിക്കുകയുള്ളൂ.",
            "mr": "शेतकऱ्याने तुमची ऑफर स्वीकारल्यानंतरच विक्रेत्याचा फोन नंबर दाखवला जातो.",
            "ur": "کسان کے آپ کی پیشکش قبول کرنے کے بعد ہی فروخت کنندہ کا فون نمبر دکھایا جاتا ہے۔",
        },
        "contact_unlocked": {
            "en": "Accepted seller contacts: {items}.",
            "kn": "ಸ್ವೀಕೃತ ಮಾರಾಟಗಾರರ ಸಂಪರ್ಕ ವಿವರ: {items}.",
            "hi": "स्वीकृत विक्रेता संपर्क: {items}।",
            "te": "ఆమోదించబడిన విక్రేత సంప్రదింపు వివరాలు: {items}.",
            "ta": "ஏற்கப்பட்ட விற்பனையாளர் தொடர்புகள்: {items}.",
            "ml": "അംഗീകരിച്ച വിൽപ്പനക്കാരന്റെ വിവരങ്ങൾ: {items}.",
            "mr": "स्वीकृत विक्रेता संपर्क: {items}.",
            "ur": "منظور شدہ فروخت کنندگان کے رابطے: {items}۔",
        },
        "offer_status": {
            "en": "Your recent purchase offers ({count}): {items}.",
            "kn": "ನಿಮ್ಮ ಇತ್ತೀಚಿನ ಖರೀದಿ ಆಫರ್‌ಗಳು ({count}): {items}.",
            "hi": "आपके हाल के खरीद ऑफर ({count}): {items}।",
            "te": "మీ ఇటీవలి కొనుగోలు ఆఫర్లు ({count}): {items}.",
            "ta": "உங்கள் சமீபத்திய கொள்முதல் சலுகைகள் ({count}): {items}.",
            "ml": "നിങ്ങളുടെ സമീപകാല വാങ്ങൽ ഓഫറുകൾ ({count}): {items}.",
            "mr": "तुमच्या अलीकडील खरेदी ऑफर ({count}): {items}.",
            "ur": "آپ کی حالیہ خریداری کی پیشکشیں ({count}): {items}۔",
        },
    }
    tpl = templates[key].get(lang) or templates[key]["en"]
    return tpl.format(**kw)


def _optional_llm_rephrase(text: str, lang: str) -> str:
    if not settings.ENABLE_LLM_ASSISTANT or not settings.GEMINI_API_KEY:
        return text
    try:
        import google.generativeai as genai

        genai.configure(api_key=settings.GEMINI_API_KEY)
        model = genai.GenerativeModel("gemini-1.5-flash")
        prompt = (
            f"Rephrase the following factual database response naturally in language code '{lang}'. "
            f"Do NOT add, remove, or invent any numbers, prices, quantities, or names:\n\n{text}"
        )
        res = model.generate_content(prompt)
        out = (res.text or "").strip()
        return out or text
    except Exception:
        return text


def answer_buyer_question(
    question: str,
    buyer_user: Dict[str, Any],
    language: str = "en",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    lang = language if language in SUPPORTED_LANGUAGES else (buyer_user.get("preferred_language") or "en")
    if lang not in SUPPORTED_LANGUAGES:
        lang = "en"

    intent = _detect_buyer_intent(question)
    all_batches = list_published_batches_for_buyer(buyer_user=buyer_user, db=db)
    entities = _extract_entities(question, buyer_district=buyer_user.get("district") or "Mysuru", all_batches=all_batches)
    grounded: Dict[str, Any] = {"intent": intent, "entities": entities}

    if intent == "batches_near_district":
        dist = entities["district"]
        near = [b for b in all_batches if dist.lower() in (b.get("seller_district") or "").lower()]
        pool = near or all_batches
        if entities["grade"]:
            pool = [b for b in pool if b["grade"] == entities["grade"]]
        if not pool:
            reply = _render_template(lang, "unavailable")
        else:
            items = ", ".join(
                f"{b['batch_name']} ({b['available_quantity_kg']}kg, Gr {b['grade']}, ₹{b.get('asking_price_per_kg_inr') or '--'}/kg)"
                for b in pool[:3]
            )
            grounded["batches"] = [b["batch_id"] for b in pool[:3]]
            reply = _render_template(lang, "batches_found", count=len(pool), district=dist if near else "All", items=items)

    elif intent == "current_price":
        mkt = list_mandis_and_prices(db=db)
        price_strs: List[str] = []
        for m in mkt["mandis"]:
            b_price = (m.get("prices") or {}).get(entities["grade"] or "B")
            if b_price:
                price_strs.append(f"{m['name']}: ₹{b_price['price_per_kg_inr']}/kg ({b_price['source']})")
        for b in all_batches[:3]:
            if b.get("asking_price_per_kg_inr"):
                price_strs.append(f"{b['batch_name']}: ₹{b['asking_price_per_kg_inr']}/kg (Farmer asking)")
        if not price_strs:
            reply = _render_template(lang, "unavailable")
        else:
            grounded["prices_count"] = len(price_strs)
            reply = _render_template(lang, "price_summary", items="; ".join(price_strs[:4]))

    elif intent == "best_quality":
        if not all_batches:
            reply = _render_template(lang, "unavailable")
        else:
            grade_rank = {"A": 0, "B": 1, "C": 2}
            best = sorted(all_batches, key=lambda b: (grade_rank.get(b["grade"], 3), -float(b["available_quantity_kg"])))[0]
            grounded["best_batch_id"] = best["batch_id"]
            reply = _render_template(
                lang,
                "best_quality",
                name=best["batch_name"],
                grade=best["grade"],
                ripeness=best["ripeness_stage"],
                qty=best["available_quantity_kg"],
                district=best["seller_district"],
                price=best.get("asking_price_per_kg_inr") or "--",
            )

    elif intent == "available_quantity":
        if not all_batches:
            reply = _render_template(lang, "unavailable")
        else:
            total_kg = round(sum(float(b["available_quantity_kg"]) for b in all_batches), 2)
            grounded["total_available_kg"] = total_kg
            reply = _render_template(lang, "total_qty", count=len(all_batches), total_kg=total_kg)

    elif intent == "contact_seller":
        offers = list_buyer_own_offers(buyer_user=buyer_user, db=db)
        accepted = [o for o in offers if o["status"] == "accepted" and o.get("seller_phone")]
        if accepted:
            items = ", ".join(f"{o['seller_name']} ({o['seller_district']}): {o['seller_phone']}" for o in accepted[:3])
            grounded["unlocked_contacts"] = len(accepted)
            reply = _render_template(lang, "contact_unlocked", items=items)
        else:
            grounded["unlocked_contacts"] = 0
            reply = _render_template(lang, "contact_locked")

    elif intent == "offer_status":
        offers = list_buyer_own_offers(buyer_user=buyer_user, db=db)
        if not offers:
            reply = _render_template(lang, "unavailable")
        else:
            items = "; ".join(
                f"{o.get('batch_name') or o['offer_id']}: {o['status'].upper()} ({o['quantity_kg']}kg @ ₹{o['price_per_kg_inr']}/kg)"
                for o in offers[:3]
            )
            grounded["offers_count"] = len(offers)
            reply = _render_template(lang, "offer_status", count=len(offers), items=items)

    else:
        reply = _render_template(lang, "unknown")

    reply = _optional_llm_rephrase(reply, lang)

    db.execute(
        """
        INSERT INTO assistant_logs (log_id, uid, language, question, intent, reply, grounded_data_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (new_id("ast"), buyer_user["uid"], lang, question, intent, reply, json.dumps(grounded), utc_now_iso()),
    )

    return {
        "success": True,
        "intent": intent,
        "language": lang,
        "reply": reply,
        "grounded_data": grounded,
        "suggested_questions": BUYER_SUGGESTED_QUESTIONS[lang],
    }
