import React, { useEffect, useRef, useState } from 'react';
import { Mic, MicOff, MessageCircle, Send, Volume2, X, Sparkles } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { SPEECH_LOCALES, useT } from '../i18n';
import type { Language } from '../lib/types';

interface Message {
  role: 'user' | 'assistant';
  text: string;
  suggestions?: string[];
}

export const FloatingVoiceAssistant: React.FC<{
  language: Language;
  selectedBatchId?: string | null;
}> = ({ language, selectedBatchId }) => {
  const t = useT(language);
  const [open, setOpen] = useState(false);
  const [listening, setListening] = useState(false);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [speechSupported, setSpeechSupported] = useState(true);
  const [messages, setMessages] = useState<Message[]>([
    {
      role: 'assistant',
      text:
        language === 'kn'
          ? 'ನಮಸ್ಕಾರ! ನಿಮ್ಮ ಟೊಮೆಟೊ ಬ್ಯಾಚ್, ಸೆನ್ಸರ್ ಮತ್ತು ಮಂಡಿ ಲಾಭದ ಬಗ್ಗೆ ಕೇಳಿ.'
          : language === 'hi'
          ? 'नमस्ते! अपने टमाटर बैच, सेंसर और मंडी मुनाफे के बारे में पूछें।'
          : 'Namaste! Ask me which batch to sell first, sensor status, best market return, or deliveries.',
      suggestions:
        language === 'kn'
          ? ['ಯಾವ ಬ್ಯಾಚ್ ಮೊದಲು ಮಾರಬೇಕು?', 'ಯಾವ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಹೆಚ್ಚು ನಿವ್ವಳ ಲಾಭ ಸಿಗುತ್ತದೆ?', 'ಶೇಖರಣಾ ಸೆನ್ಸರ್ ಸ್ಥಿತಿ ಏನು?']
          : language === 'hi'
          ? ['कौन सा बैच पहले बेचना चाहिए?', 'किस मंडी में सबसे ज्यादा शुद्ध मुनाफा मिलेगा?', 'स्टोरेज सेंसर की स्थिति क्या है?']
          : ['Which batch should I sell first?', 'Which market gives the best net return?', 'What is the storage sensor status?']
    }
  ]);

  const recognitionRef = useRef<any>(null);

  useEffect(() => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) setSpeechSupported(false);
  }, []);

  const speakText = (text: string) => {
    try {
      if (!('speechSynthesis' in window)) return;
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = SPEECH_LOCALES[language] || 'en-IN';
      utter.rate = 0.95;
      window.speechSynthesis.speak(utter);
    } catch {
      // TTS optional fallback
    }
  };

  const askQuestion = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setMessages((prev) => [...prev, { role: 'user', text: trimmed }]);
    setInput('');
    setLoading(true);
    try {
      const res = await apiFetch('/assistant/ask', {
        method: 'POST',
        body: JSON.stringify({
          question: trimmed,
          language,
          batch_id: selectedBatchId || undefined
        })
      });
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: res.reply, suggestions: res.suggested_questions }
      ]);
      speakText(res.reply);
    } catch (e: any) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: `Offline or API unreachable: ${e?.message || 'Try again when connected.'}` }
      ]);
    } finally {
      setLoading(false);
    }
  };

  const toggleMic = () => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) {
      setSpeechSupported(false);
      return;
    }
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    try {
      const rec = new SR();
      rec.lang = SPEECH_LOCALES[language] || 'en-IN';
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = (event: any) => {
        const transcript = event.results?.[0]?.[0]?.transcript || '';
        setListening(false);
        if (transcript) askQuestion(transcript);
      };
      rec.onerror = () => setListening(false);
      rec.onend = () => setListening(false);
      recognitionRef.current = rec;
      setListening(true);
      rec.start();
    } catch {
      setListening(false);
      setSpeechSupported(false);
    }
  };

  return (
    <>
      <button
        onClick={() => setOpen((o) => !o)}
        aria-label={t.voiceTitle}
        className="fixed bottom-6 right-5 z-40 w-14 h-14 rounded-full bg-[#1B9A46] hover:bg-[#158039] text-white shadow-xl border-2 border-white flex items-center justify-center hover:scale-105 active:scale-95 transition-transform no-print"
      >
        {open ? <X className="w-6 h-6" /> : <Mic className="w-6 h-6" />}
      </button>

      {open && (
        <div className="fixed bottom-24 right-5 left-4 sm:left-auto sm:w-96 z-40 bg-white rounded-2xl shadow-2xl border border-[#E5E7EB] flex flex-col max-h-[75vh] overflow-hidden no-print">
          <div className="bg-[#14291D] text-white px-4 py-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="w-5 h-5" />
              <div>
                <div className="font-extrabold text-sm">{t.voiceTitle}</div>
                <div className="text-[11px] text-emerald-200">
                  {SPEECH_LOCALES[language]} · Connected to all 5 modules
                </div>
              </div>
            </div>
            <button onClick={() => setOpen(false)} className="p-1.5 rounded-lg hover:bg-white/20">
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-3 bg-stone-50">
            {messages.map((m, idx) => (
              <div key={idx} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                <div
                  className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-[#1B9A46] text-white rounded-br-sm'
                      : 'bg-white text-[#14291D] border border-[#E5E7EB] rounded-bl-sm shadow-sm'
                  }`}
                >
                  <div>{m.text}</div>
                  {m.role === 'assistant' && (
                    <button
                      onClick={() => speakText(m.text)}
                      className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-bold text-[#1B9A46] hover:underline"
                    >
                      <Volume2 className="w-3.5 h-3.5" /> Listen
                    </button>
                  )}
                </div>
                {m.suggestions && m.suggestions.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {m.suggestions.slice(0, 3).map((s) => (
                      <button
                        key={s}
                        onClick={() => askQuestion(s)}
                        className="text-xs px-2.5 py-1.5 rounded-full bg-[#F4F9F5] text-[#14291D] border border-[#1B9A46]/30 font-semibold hover:bg-emerald-100 text-left"
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {loading && <div className="text-xs text-[#64748B] px-2">Thinking from platform data...</div>}
          </div>

          <div className="p-3 bg-white border-t border-[#E5E7EB] space-y-2">
            {speechSupported ? (
              <button
                onClick={toggleMic}
                className={`w-full py-3 rounded-xl font-extrabold text-sm flex items-center justify-center gap-2 tap-target transition ${
                  listening
                    ? 'bg-red-600 text-white animate-pulse'
                    : 'bg-[#1B9A46] hover:bg-[#158039] text-white'
                }`}
              >
                {listening ? <MicOff className="w-5 h-5" /> : <Mic className="w-5 h-5" />}
                {listening ? t.listening : t.speakNow}
              </button>
            ) : (
              <div className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5 flex items-center gap-1.5">
                <MessageCircle className="w-4 h-4 shrink-0" />
                Browser mic unavailable — type or tap a quick question below.
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                askQuestion(input);
              }}
              className="flex gap-2"
            >
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder={t.askPlaceholder}
                className="flex-1 rounded-xl border border-[#E5E7EB] px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#1B9A46]"
              />
              <button
                type="submit"
                disabled={loading}
                className="px-3.5 py-2 rounded-xl bg-[#14291D] hover:bg-black text-white font-bold tap-target"
              >
                <Send className="w-4 h-4" />
              </button>
            </form>
          </div>
        </div>
      )}
    </>
  );
};
