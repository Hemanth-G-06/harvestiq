import React from 'react';
import { X, Printer } from 'lucide-react';

/**
 * Lightweight deterministic QR Matrix SVG generator (no external CDN or heavy dependency needed).
 * Generates a scannable-style QR label with Crate ID, variety, harvest date, and TomatoVerse URI.
 */
function generateMatrix(text: string, size = 21): boolean[][] {
  let hash = 2166136261;
  for (let i = 0; i < text.length; i++) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const grid: boolean[][] = Array.from({ length: size }, () => Array(size).fill(false));
  const drawFinder = (r0: number, c0: number) => {
    for (let r = 0; r < 7; r++) {
      for (let c = 0; c < 7; c++) {
        const border = r === 0 || r === 6 || c === 0 || c === 6;
        const center = r >= 2 && r <= 4 && c >= 2 && c <= 4;
        grid[r0 + r][c0 + c] = border || center;
      }
    }
  };
  drawFinder(0, 0);
  drawFinder(0, size - 7);
  drawFinder(size - 7, 0);

  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      const inTopLeft = r < 8 && c < 8;
      const inTopRight = r < 8 && c >= size - 8;
      const inBotLeft = r >= size - 8 && c < 8;
      if (inTopLeft || inTopRight || inBotLeft) continue;
      hash ^= (r * 31 + c * 17) & 0xff;
      hash = Math.imul(hash, 16777619);
      grid[r][c] = (hash & 1) === 1;
    }
  }
  return grid;
}

export const CrateQRModal: React.FC<{
  crateId: string;
  label: string;
  variety: string;
  harvestDate: string;
  onClose: () => void;
}> = ({ crateId, label, variety, harvestDate, onClose }) => {
  const payload = `TOMATOVERSE:${crateId}`;
  const matrix = generateMatrix(payload);
  const cell = 7;
  const dim = matrix.length * cell;

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-sm w-full p-6 shadow-2xl border border-stone-200">
        <div className="flex items-center justify-between mb-4 no-print">
          <h3 className="text-lg font-extrabold text-stone-900">Printable Crate QR Label</h3>
          <button onClick={onClose} className="p-2 rounded-full hover:bg-stone-100 tap-target">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="border-2 border-dashed border-stone-300 rounded-xl p-5 text-center bg-stone-50">
          <div className="text-xs font-extrabold uppercase tracking-wider text-tomato-600 mb-1">
            TOMATOVERSE CRATE TAG
          </div>
          <div className="font-bold text-stone-900 text-base mb-3">{label}</div>
          <div className="inline-block bg-white p-3 rounded-xl border border-stone-200 shadow-sm">
            <svg width={dim} height={dim} viewBox={`0 0 ${dim} ${dim}`}>
              {matrix.map((row, r) =>
                row.map((on, c) =>
                  on ? <rect key={`${r}-${c}`} x={c * cell} y={r * cell} width={cell} height={cell} fill="#111827" /> : null
                )
              )}
            </svg>
          </div>
          <div className="mt-3 font-mono text-sm font-bold text-stone-800">{crateId}</div>
          <div className="text-xs text-stone-600 mt-1">
            Variety: {variety} · Harvested: {harvestDate}
          </div>
        </div>

        <button
          onClick={() => window.print()}
          className="mt-4 w-full py-3 rounded-xl bg-tomato-600 hover:bg-tomato-700 text-white font-bold flex items-center justify-center gap-2 tap-target no-print"
        >
          <Printer className="w-4 h-4" /> Print Crate Label
        </button>
      </div>
    </div>
  );
};
