import React, { useState } from 'react';
import { Sprout, AlertCircle } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useT } from '../i18n';
import type { Language, UserProfile } from '../lib/types';

export const MoistureTypeModal: React.FC<{
  user: UserProfile;
  language: Language;
  onUpdated: (u: UserProfile) => void;
}> = ({ user, language, onUpdated }) => {
  const t = useT(language);
  const [choice, setChoice] = useState<UserProfile['moisture_sensor_type']>('soil_preharvest');
  const [saving, setSaving] = useState(false);

  if (user.moisture_prompt_answered) return null;

  const submit = async () => {
    setSaving(true);
    try {
      const updated = await apiFetch<UserProfile>('/me/onboarding', {
        method: 'PATCH',
        body: JSON.stringify({
          moisture_sensor_type: choice,
          moisture_prompt_answered: true
        })
      });
      onUpdated(updated);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-md w-full p-5 shadow-2xl border-2 border-amber-300 space-y-4">
        <div className="flex items-start gap-3">
          <div className="p-2.5 rounded-xl bg-amber-100 text-amber-800 shrink-0">
            <Sprout className="w-6 h-6" />
          </div>
          <div>
            <h3 className="font-extrabold text-stone-900 text-base">{t.moisturePromptTitle}</h3>
            <p className="text-xs text-stone-600 mt-1">{t.moisturePromptBody}</p>
          </div>
        </div>

        <div className="space-y-2 text-sm">
          {[
            {
              val: 'soil_preharvest',
              title: 'Soil Moisture Sensor (Pre-Harvest / Field)',
              desc: 'Shown separately under "Soil / Env Moisture – pre-harvest, optional". Never alters tomato shelf-life.'
            },
            {
              val: 'none',
              title: 'No Moisture Probe Attached',
              desc: 'Use only Temperature, Ambient Humidity & Weight sensors.'
            },
            {
              val: 'crate_surface_humidity',
              title: 'Crate-Surface / Storage Condensation Probe',
              desc: 'Verified post-harvest moisture probe; considered alongside humidity.'
            }
          ].map((opt) => (
            <label
              key={opt.val}
              className={`block p-3 rounded-xl border-2 cursor-pointer transition ${
                choice === opt.val ? 'border-tomato-600 bg-tomato-50/50' : 'border-stone-200 hover:bg-stone-50'
              }`}
            >
              <div className="flex items-center gap-2 font-bold text-stone-900">
                <input
                  type="radio"
                  name="moisture_type"
                  checked={choice === opt.val}
                  onChange={() => setChoice(opt.val as any)}
                />
                {opt.title}
              </div>
              <div className="text-xs text-stone-600 mt-1 ml-6">{opt.desc}</div>
            </label>
          ))}
        </div>

        <div className="text-[11px] text-stone-500 flex items-center gap-1.5">
          <AlertCircle className="w-3.5 h-3.5" /> You can change this anytime in Settings.
        </div>

        <button
          onClick={submit}
          disabled={saving}
          className="w-full py-3 rounded-xl bg-tomato-600 hover:bg-tomato-700 text-white font-extrabold tap-target"
        >
          {saving ? 'Saving...' : t.save}
        </button>
      </div>
    </div>
  );
};
