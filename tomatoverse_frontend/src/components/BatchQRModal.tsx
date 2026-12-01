import React, { useEffect, useRef, useState } from 'react';
import { X, Printer, Camera, QrCode, Search } from 'lucide-react';
import QRCode from 'qrcode';
import jsQR from 'jsqr';
import type { BatchRecord } from '../lib/types';

export const BatchQRModal: React.FC<{
  batch: BatchRecord;
  onClose: () => void;
}> = ({ batch, onClose }) => {
  const [dataUrl, setDataUrl] = useState<string>('');
  const payloadUrl = batch.qr?.payload_url || `${window.location.origin}/?batch=${batch.batch_id}`;

  useEffect(() => {
    QRCode.toDataURL(payloadUrl, { width: 220, margin: 2, color: { dark: '#14291D', light: '#ffffff' } })
      .then(setDataUrl)
      .catch(() => {});
  }, [payloadUrl]);

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-sm w-full p-6 shadow-2xl border border-[#E5E7EB]">
        <div className="flex items-center justify-between mb-4 no-print">
          <h3 className="text-lg font-bold text-[#14291D]">Printable Batch QR Label</h3>
          <button onClick={onClose} className="p-2 rounded-full hover:bg-stone-100 tap-target">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="border-2 border-dashed border-[#E5E7EB] rounded-xl p-5 text-center bg-[#F4F9F5]">
          <div className="text-xs font-extrabold uppercase tracking-wider text-[#1B9A46] mb-1">
            TOMATOVERSE BATCH TAG
          </div>
          <div className="font-bold text-[#14291D] text-base mb-3">{batch.batch_name}</div>
          <div className="inline-block bg-white p-3 rounded-xl border border-[#E5E7EB] shadow-sm">
            {dataUrl ? (
              <img src={dataUrl} alt={`QR for ${batch.batch_id}`} className="w-44 h-44 mx-auto" />
            ) : batch.qr?.svg_data ? (
              <div className="w-44 h-44 mx-auto" dangerouslySetInnerHTML={{ __html: batch.qr.svg_data }} />
            ) : (
              <QrCode className="w-24 h-24 text-[#14291D] mx-auto" />
            )}
          </div>
          <div className="mt-3 font-mono text-sm font-bold text-[#14291D]">{batch.batch_id}</div>
          <div className="text-xs text-[#64748B] mt-1">
            {batch.variety} · Grade {batch.grade} · {batch.harvest_date}
          </div>
          <div className="text-[10px] text-[#64748B] mt-1 break-all">{payloadUrl}</div>
        </div>

        <button
          onClick={() => window.print()}
          className="mt-4 w-full py-3 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-bold flex items-center justify-center gap-2 tap-target no-print"
        >
          <Printer className="w-4 h-4" /> Print QR Label
        </button>
      </div>
    </div>
  );
};

export const QRScannerModal: React.FC<{
  onDetected: (code: string) => void;
  onClose: () => void;
}> = ({ onDetected, onClose }) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [manualId, setManualId] = useState('');
  const [camError, setCamError] = useState('');
  const [camActive, setCamActive] = useState(false);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let rafId = 0;
    let active = true;

    const startCam = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setCamError('Camera not available in this browser — enter Batch ID manually below.');
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
        if (!active) return;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
          setCamActive(true);
          const scanFrame = () => {
            if (!active || !videoRef.current || !canvasRef.current) return;
            const v = videoRef.current;
            const c = canvasRef.current;
            if (v.readyState === v.HAVE_ENOUGH_DATA) {
              c.width = v.videoWidth;
              c.height = v.videoHeight;
              const ctx = c.getContext('2d');
              if (ctx) {
                ctx.drawImage(v, 0, 0, c.width, c.height);
                const imgData = ctx.getImageData(0, 0, c.width, c.height);
                const code = jsQR(imgData.data, imgData.width, imgData.height);
                if (code?.data) {
                  onDetected(code.data);
                  return;
                }
              }
            }
            rafId = requestAnimationFrame(scanFrame);
          };
          rafId = requestAnimationFrame(scanFrame);
        }
      } catch {
        setCamError('Camera permission denied or unavailable — use manual Batch ID lookup below.');
      }
    };

    startCam();
    return () => {
      active = false;
      if (rafId) cancelAnimationFrame(rafId);
      if (stream) stream.getTracks().forEach((t) => t.stop());
    };
  }, [onDetected]);

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-md w-full p-5 shadow-2xl border border-[#E5E7EB] space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-bold text-[#14291D] flex items-center gap-2">
            <Camera className="w-5 h-5 text-[#1B9A46]" /> Scan Batch QR Code
          </h3>
          <button onClick={onClose} className="p-2 rounded-full hover:bg-stone-100 tap-target">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="rounded-xl overflow-hidden bg-stone-900 aspect-video flex items-center justify-center relative">
          <video ref={videoRef} className="w-full h-full object-cover" muted playsInline />
          <canvas ref={canvasRef} className="hidden" />
          {!camActive && (
            <div className="absolute inset-0 flex items-center justify-center p-4 text-center text-xs text-stone-200 bg-stone-900/90">
              {camError || 'Starting camera...'}
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (manualId.trim()) onDetected(manualId.trim());
          }}
          className="space-y-2 pt-2 border-t border-[#E5E7EB]"
        >
          <label className="text-xs font-semibold text-[#14291D] block">
            Manual Batch ID / QR URL Fallback
          </label>
          <div className="flex gap-2">
            <input
              value={manualId}
              onChange={(e) => setManualId(e.target.value)}
              placeholder="e.g. TV-20261201-A1B2"
              className="flex-1 rounded-xl border border-[#E5E7EB] px-3 py-2.5 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-[#1B9A46]"
            />
            <button
              type="submit"
              className="px-4 py-2.5 rounded-xl bg-[#1B9A46] hover:bg-[#158039] text-white font-semibold text-sm flex items-center gap-1.5 tap-target"
            >
              <Search className="w-4 h-4" /> Lookup
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
