import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import en from './en';
import kn from './kn';
import hi from './hi';
import te from './te';
import ta from './ta';
import ml from './ml';
import mr from './mr';
import ur from './ur';
import type { Language } from '../lib/types';

export const TRANSLATIONS: Record<Language, typeof en> = {
  en,
  kn,
  hi,
  te,
  ta,
  ml,
  mr,
  ur
};

export const LANGUAGE_LABELS: Record<Language, string> = {
  en: 'English',
  kn: 'ಕನ್ನಡ',
  hi: 'हिन्दी',
  te: 'తెలుగు',
  ta: 'தமிழ்',
  ml: 'മലയാളം',
  mr: 'मराठी',
  ur: 'اردو'
};

export const SPEECH_LOCALES: Record<Language, string> = {
  en: 'en-IN',
  kn: 'kn-IN',
  hi: 'hi-IN',
  te: 'te-IN',
  ta: 'ta-IN',
  ml: 'ml-IN',
  mr: 'mr-IN',
  ur: 'ur-IN'
};

export const IS_RTL: Partial<Record<Language, boolean>> = {
  ur: true
};

if (!i18n.isInitialized) {
  i18n.use(initReactI18next).init({
    resources: {
      en: { translation: en },
      kn: { translation: kn },
      hi: { translation: hi },
      te: { translation: te },
      ta: { translation: ta },
      ml: { translation: ml },
      mr: { translation: mr },
      ur: { translation: ur }
    },
    lng: 'en',
    fallbackLng: 'en',
    interpolation: { escapeValue: false }
  });
}

export function applyLanguageDirection(lang: Language) {
  if (typeof document !== 'undefined') {
    document.documentElement.lang = lang;
    document.documentElement.dir = IS_RTL[lang] ? 'rtl' : 'ltr';
  }
  if (i18n.language !== lang) {
    void i18n.changeLanguage(lang);
  }
}

export function useT(lang: Language) {
  return TRANSLATIONS[lang] || TRANSLATIONS.en;
}

export default i18n;
