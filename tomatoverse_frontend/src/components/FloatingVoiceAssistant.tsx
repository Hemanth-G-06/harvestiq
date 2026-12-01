import React, { useEffect, useState } from 'react';
import { MessageSquare, Mic, MicOff, Volume2, Send, X, Sparkles } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { apiFetch } from '../lib/api';
import { IS_RTL, SPEECH_LOCALES } from '../i18n';
import { SourceBadge } from './SourceBadge';
import type { Language } from '../lib/types';

interface Msg {
  role: 'user' | 'assistant';
  text: string;
  source?: string;
}

interface Props {
  language: Language;
  userRole?: 'farmer' | 'buyer' | 'admin';
  onBatchFocus?: (batchId: string) => void;
}

const KANNADA_SPEECH_REPLACEMENTS: Array<[RegExp, string]> = [
  [/\bWelcome to HARVESTIQ\b/gi, 'ಹಾರ್ವೆಸ್ಟ್‌ಐಕ್ಯೂಗೆ ಸ್ವಾಗತ'],
  [/\bHARVESTIQ\b/gi, 'ಹಾರ್ವೆಸ್ಟ್ ಐಕ್ಯೂ'],
  [/\bHarvestVision\b/gi, 'ಹಾರ್ವೆಸ್ಟ್ ವಿಷನ್'],
  [/\bFreshGuard\b/gi, 'ಫ್ರೆಶ್ ಗಾರ್ಡ್'],
  [/\bMandiConnect\b/gi, 'ಮಂಡಿ ಕನೆಕ್ಟ್'],
  [/\bHarvestOptimizer\b/gi, 'ಹಾರ್ವೆಸ್ಟ್ ಆಪ್ಟಿಮೈಜರ್'],
  [/\bSmartLogistics\b/gi, 'ಸ್ಮಾರ್ಟ್ ಲಾಜಿಸ್ಟಿಕ್ಸ್'],
  [/\bNo market prices entered yet\b/gi, 'ಇನ್ನೂ ಮಾರುಕಟ್ಟೆ ಬೆಲೆಗಳನ್ನು ನಮೂದಿಸಲಾಗಿಲ್ಲ'],
  [/\bSensor offline\s*[—–-]?\s*no readings received yet\b/gi, 'ಶೇಖರಣಾ ಯಂತ್ರದ ಸಂಪರ್ಕ ಕಡಿತಗೊಂಡಿದೆ, ಇನ್ನೂ ಮಾಪನ ಬಂದಿಲ್ಲ'],
  [/\bno readings received yet\b/gi, 'ಇನ್ನೂ ಮಾಪನ ಬಂದಿಲ್ಲ'],
  [/\babout\s+(\d+(?:\.\d+)?)\s+to\s+(\d+(?:\.\d+)?)\s+days?\b/gi, 'ಸುಮಾರು $1 ರಿಂದ $2 ದಿನಗಳು'],
  [/\bSELL FIRST\b/gi, 'ಮೊದಲು ಮಾರಾಟ ಮಾಡಿ'],
  [/\bSELL SOON\b/gi, 'ಶೀಘ್ರದಲ್ಲೇ ಮಾರಾಟ ಮಾಡಿ'],
  [/\bHOLD\b/gi, 'ಕಾಯ್ದಿರಿಸಿ'],
  [/\bFarmer asking\b/gi, 'ರೈತರು ಕೇಳಿದ ಬೆಲೆ'],
  [/\bPENDING\b/gi, 'ಬಾಕಿ ಇದೆ'],
  [/\bACCEPTED\b/gi, 'ಸ್ವೀಕರಿಸಲಾಗಿದೆ'],
  [/\bREJECTED\b/gi, 'ತಿರಸ್ಕರಿಸಲಾಗಿದೆ'],
  [/\bCOUNTERED\b/gi, 'ಹೊಸ ಬೆಲೆ ಕಳುಹಿಸಲಾಗಿದೆ'],
  [/\bCANCELLED\b/gi, 'ರದ್ದುಗೊಂಡಿದೆ'],
  [/\bEXPIRED\b/gi, 'ಅವಧಿ ಮುಗಿದಿದೆ'],
  [/\bLIVE\b/g, 'ನೇರ'],
  [/\bMANUAL\b/g, 'ಕೈಯಾರೆ ನಮೂದಿಸಿದ'],
  [/\bSAMPLE\b/g, 'ಮಾದರಿ'],
  [/\bESTIMATE\b/g, 'ಅಂದಾಜು'],
  [/\bSIMULATED\b/g, 'ಪ್ರಾಯೋಗಿಕ'],
  [/\bOffline\b/gi, 'ಸಂಪರ್ಕ ಕಡಿತಗೊಂಡಿದೆ'],
  [/\bGrade\s*A\b|\bGr\s*A\b/gi, 'ದರ್ಜೆ ಎ'],
  [/\bGrade\s*B\b|\bGr\s*B\b/gi, 'ದರ್ಜೆ ಬಿ'],
  [/\bGrade\s*C\b|\bGr\s*C\b/gi, 'ದರ್ಜೆ ಸಿ'],
  [/\bmature_green\b/gi, 'ಹಸಿರು'],
  [/\bbreaker\b/gi, 'ಮಾಗಲು ಆರಂಭ'],
  [/\bturning\b/gi, 'ಅರ್ಧ ಮಾಗಿದ'],
  [/\bpink\b/gi, 'ಹೆಚ್ಚು ಮಾಗಿದ'],
  [/\bred\b/gi, 'ಪೂರ್ಣ ಮಾಗಿದ'],
  [/\bAll\b/g, 'ಎಲ್ಲಾ ಜಿಲ್ಲೆಗಳು'],
  [/(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*(?:days|day|d)\b/gi, '$1 ರಿಂದ $2 ದಿನಗಳು'],
  [/(\d+(?:\.\d+)?)\s*(?:days|day)\b/gi, '$1 ದಿನಗಳು'],
  [/₹\s*(\d+(?:\.\d+)?)\s*\/\s*(?:kg|ಕೆಜಿ)/gi, '$1 ರೂಪಾಯಿ ಪ್ರತಿ ಕಿಲೋಗ್ರಾಂ'],
  [/(\d+(?:\.\d+)?)\s*kg\b/gi, '$1 ಕಿಲೋಗ್ರಾಂ'],
  [/\/\s*kg\b/gi, ' ಪ್ರತಿ ಕಿಲೋಗ್ರಾಂ'],
  [/\bkg\b/gi, 'ಕಿಲೋಗ್ರಾಂ'],
  [/°\s*C\b/gi, ' ಡಿಗ್ರಿ ಸೆಲ್ಸಿಯಸ್'],
  [/\bRH\b/g, 'ತೇವಾಂಶ'],
  [/₹\s*(\d+(?:\.\d+)?)/g, '$1 ರೂಪಾಯಿ'],
  [/₹/g, 'ರೂಪಾಯಿ']
];

function prepareSpokenText(text: string, language: Language): string {
  if (language !== 'kn') return text;
  let out = text;
  for (const [pattern, replacement] of KANNADA_SPEECH_REPLACEMENTS) {
    out = out.replace(pattern, replacement);
  }
  return out;
}

function findBestVoiceForLanguage(voices: SpeechSynthesisVoice[], targetLocale: string): SpeechSynthesisVoice | undefined {
  const lowerLocale = targetLocale.toLowerCase();
  const base = lowerLocale.split('-')[0];
  return (
    voices.find((v) => v.lang.toLowerCase() === lowerLocale) ||
    voices.find((v) => v.lang.toLowerCase().startsWith(base)) ||
    (base === 'kn' ? voices.find((v) => /kannada/i.test(v.name)) : undefined)
  );
}

export default function FloatingVoiceAssistant({ language, userRole = 'farmer', onBatchFocus }: Props) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [listening, setListening] = useState(false);
  const [micAvailable, setMicAvailable] = useState(true);
  const [ttsAvailableForLang, setTtsAvailableForLang] = useState(true);

  const greetingText = userRole === 'buyer' ? t('voiceGreetingBuyer') : t('voiceGreetingFarmer');
  const [messages, setMessages] = useState<Msg[]>([{ role: 'assistant', text: greetingText }]);

  useEffect(() => {
    setMessages([{ role: 'assistant', text: greetingText }]);
  }, [language, userRole, greetingText]);

  useEffect(() => {
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    setMicAvailable(Boolean(SpeechRec));
  }, []);

  useEffect(() => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      setTtsAvailableForLang(false);
      return;
    }
    const checkVoices = () => {
      const voices = window.speechSynthesis.getVoices();
      if (!voices || voices.length === 0) {
        setTtsAvailableForLang(false);
        return;
      }
      const targetLocale = SPEECH_LOCALES[language] || 'en-IN';
      const matched = Boolean(findBestVoiceForLanguage(voices, targetLocale));
      setTtsAvailableForLang(matched);
    };
    checkVoices();
    window.speechSynthesis.addEventListener?.('voiceschanged', checkVoices);
    return () => {
      window.speechSynthesis.removeEventListener?.('voiceschanged', checkVoices);
    };
  }, [language]);

  const speak = (text: string) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const spokenText = prepareSpokenText(text, language);
    const utter = new SpeechSynthesisUtterance(spokenText);
    const targetLocale = SPEECH_LOCALES[language] || 'en-IN';
    const voices = window.speechSynthesis.getVoices() || [];
    const voice = findBestVoiceForLanguage(voices, targetLocale);
    if (voice) {
      utter.voice = voice;
      setTtsAvailableForLang(true);
    } else {
      setTtsAvailableForLang(false);
    }
    utter.lang = targetLocale;
    window.speechSynthesis.speak(utter);
  };

  const ask = async (q: string) => {
    const text = q.trim();
    if (!text) return;
    setMessages((prev) => [...prev, { role: 'user', text }]);
    setInput('');
    setLoading(true);
    try {
      const res = await apiFetch<{ reply?: string; answer?: string; source?: string; grounded_data?: any }>('/assistant/ask', {
        method: 'POST',
        body: JSON.stringify({ question: text, language })
      });
      setMessages((prev) => [...prev, { role: 'assistant', text: res.reply || res.answer || '', source: res.source }]);
      if (res.grounded_data?.batch_id && onBatchFocus) onBatchFocus(res.grounded_data.batch_id);
    } catch (err: any) {
      const errText =
        language === 'kn'
          ? 'ಕ್ಷಮಿಸಿ, ವಿವರಗಳನ್ನು ಪಡೆಯಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.'
          : `Error: ${err.message}`;
      setMessages((prev) => [...prev, { role: 'assistant', text: errText }]);
    } finally {
      setLoading(false);
    }
  };

  const startVoice = () => {
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setMicAvailable(false);
      return;
    }
    const rec = new SpeechRec();
    rec.lang = SPEECH_LOCALES[language] || 'en-IN';
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    setListening(true);
    rec.onresult = (event: any) => {
      const transcript = event.results?.[0]?.[0]?.transcript || '';
      setListening(false);
      if (transcript) void ask(transcript);
    };
    rec.onerror = () => {
      setListening(false);
      if (language === 'kn') {
        setMessages((prev) => [
          ...prev,
          { role: 'assistant', text: 'ನಿಮ್ಮ ಧ್ವನಿ ಸ್ಪಷ್ಟವಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಮಾತನಾಡಿ ಅಥವಾ ಕೆಳಗೆ ಬರೆಯಿರಿ.' }
        ]);
      }
    };
    rec.onend = () => setListening(false);
    rec.start();
  };

  const rawBuyerQs = t('buyerQuestions', { returnObjects: true }) as unknown;
  const farmerQuestions =
    language === 'kn'
      ? [
          'ಯಾವ ಬೆಳೆಯ ಬ್ಯಾಚ್ ಅನ್ನು ಮೊದಲು ಮಾರಾಟ ಮಾಡಬೇಕು?',
          'ಯಾವ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಉತ್ತಮ ಲಾಭ ಸಿಗುತ್ತದೆ?',
          'ಶೇಖರಣಾ ಯಂತ್ರದ ಸ್ಥಿತಿ ಏನು?',
          'ಬಾಕಿ ಇರುವ ಸಾಗಣೆ ಮತ್ತು ಮಾರಾಟ ವಿವರ ಏನು?'
        ]
      : [
          'Which crop batch should I sell first?',
          'How is my storage sensor and how long will my harvest stay fresh?',
          'Which market gives the best profit today?',
          'Do I have any buyer offers or deliveries waiting?'
        ];
  const suggestedQuestions =
    userRole === 'buyer' && Array.isArray(rawBuyerQs) ? (rawBuyerQs as string[]) : farmerQuestions;

  const isRtl = Boolean(IS_RTL[language]);

  return (
    <div dir={isRtl ? 'rtl' : 'ltr'}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="fixed bottom-5 right-5 z-40 rounded-full bg-[#14291D] text-white shadow-xl px-4 py-3 flex items-center gap-2 hover:bg-[#1B9A46] transition print:hidden"
        title={t('voiceTitle')}
      >
        <MessageSquare className="w-5 h-5 text-[#4ADE80]" />
        <span className="text-sm font-semibold hidden sm:inline">{t('voiceTitle')}</span>
      </button>

      {open && (
        <div className="fixed bottom-20 right-5 z-50 w-[92vw] max-w-md bg-white border border-[#E5E7EB] rounded-2xl shadow-2xl flex flex-col max-h-[75vh] print:hidden">
          <div className="bg-[#14291D] text-white px-4 py-3 rounded-t-2xl flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#4ADE80]" />
              <div>
                <div className="font-semibold text-sm">{t('voiceTitle')}</div>
                <div className="text-[11px] text-emerald-200">{t('voiceSubtitle')}</div>
              </div>
            </div>
            <button onClick={() => setOpen(false)} className="text-emerald-200 hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="p-3 overflow-y-auto space-y-3 flex-1 bg-[#F4F9F5]">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`rounded-xl p-3 text-sm ${
                  m.role === 'user'
                    ? 'bg-[#14291D] text-white ml-8'
                    : 'bg-white border border-[#E5E7EB] text-gray-800 mr-6'
                }`}
              >
                <div className="whitespace-pre-line">{m.text}</div>
                {m.role === 'assistant' && (
                  <div className="mt-2 flex items-center justify-between gap-2">
                    {m.source && <SourceBadge source={m.source as any} />}
                    <button
                      onClick={() => speak(m.text)}
                      className="text-xs text-[#1B9A46] hover:underline flex items-center gap-1"
                    >
                      <Volume2 className="w-3.5 h-3.5" /> {t('listenBtn')}
                    </button>
                  </div>
                )}
              </div>
            ))}
            {loading && <div className="text-xs text-gray-500 px-2">{t('thinkingText')}</div>}
          </div>

          <div className="p-2.5 border-t border-[#E5E7EB] bg-white space-y-2 rounded-b-2xl">
            <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">
              {t('suggestedQuestionsLabel')}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {suggestedQuestions.slice(0, 4).map((q, idx) => (
                <button
                  key={idx}
                  onClick={() => void ask(q)}
                  className="text-[11px] px-2.5 py-1 rounded-full bg-emerald-50 text-[#14291D] hover:bg-emerald-100 border border-emerald-200 text-left"
                >
                  {q}
                </button>
              ))}
            </div>

            {!micAvailable && <div className="text-[11px] text-amber-700">{t('micUnavailable')}</div>}
            {!ttsAvailableForLang && (
              <div className="text-[11px] text-amber-700">{t('ttsUnavailableForLang')}</div>
            )}

            <div className="flex items-center gap-2">
              <button
                onClick={startVoice}
                disabled={!micAvailable}
                title={t('speakNow')}
                className={`p-2 rounded-lg border ${
                  listening
                    ? 'bg-red-500 text-white border-red-500 animate-pulse'
                    : 'bg-white text-[#14291D] border-[#E5E7EB] hover:bg-emerald-50 disabled:opacity-40'
                }`}
              >
                {micAvailable ? <Mic className="w-4 h-4" /> : <MicOff className="w-4 h-4" />}
              </button>
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && void ask(input)}
                placeholder={t('askPlaceholder')}
                className="flex-1 text-sm border border-[#E5E7EB] rounded-lg px-3 py-2 focus:outline-none focus:border-[#1B9A46]"
              />
              <button
                onClick={() => void ask(input)}
                disabled={loading}
                className="p-2 rounded-lg bg-[#1B9A46] text-white hover:bg-[#158038] disabled:opacity-50"
              >
                <Send className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
