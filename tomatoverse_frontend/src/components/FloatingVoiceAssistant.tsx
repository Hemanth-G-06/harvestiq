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
        setTtsAvailableForLang(true); // voices may populate lazily until first speech
        return;
      }
      const targetLocale = SPEECH_LOCALES[language] || 'en-IN';
      const base = targetLocale.split('-')[0].toLowerCase();
      const matched = voices.some((v) => v.lang.toLowerCase().startsWith(base));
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
    const utter = new SpeechSynthesisUtterance(text);
    const targetLocale = SPEECH_LOCALES[language] || 'en-IN';
    const base = targetLocale.split('-')[0].toLowerCase();
    const voices = window.speechSynthesis.getVoices() || [];
    const voice = voices.find((v) => v.lang.toLowerCase().startsWith(base));
    if (voice) {
      utter.voice = voice;
    } else if (voices.length > 0) {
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
      setMessages((prev) => [...prev, { role: 'assistant', text: `Error: ${err.message}` }]);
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
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    rec.start();
  };

  const rawBuyerQs = t('buyerQuestions', { returnObjects: true }) as unknown;
  const farmerQuestions = [
    'Which batch should I sell first?',
    'What is the sensor reading and freshness risk?',
    'Which market gives the highest net return today?',
    'Any offers or deliveries waiting?'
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
