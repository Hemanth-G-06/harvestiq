import en from './en';
import kn from './kn';
import hi from './hi';
import type { Language } from '../lib/types';

// Extensible registry: ready to add Tamil ('ta'), Telugu ('te'), Marathi ('mr')
export const TRANSLATIONS: Record<Language, typeof en> = {
  en,
  kn,
  hi
};

export const SPEECH_LOCALES: Record<Language, string> = {
  en: 'en-IN',
  kn: 'kn-IN',
  hi: 'hi-IN'
};

export function useT(lang: Language) {
  return TRANSLATIONS[lang] || TRANSLATIONS.en;
}
