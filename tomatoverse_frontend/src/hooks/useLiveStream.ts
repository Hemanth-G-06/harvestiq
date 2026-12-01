import { useEffect, useRef, useState } from 'react';
import { API_BASE, NODE_SENSOR_BASE, getStoredToken } from '../lib/api';

export interface LiveBridgePacket {
  deviceId: string;
  temperature: number | null;
  humidity: number | null;
  soilPct: number | null;
  ldrPct: number | null;
  source: 'LIVE' | 'OFFLINE';
  timestamp: string;
  transport: string;
}

/**
 * Connects directly to:
 *  1) TomatoVerse FastAPI SSE (/events/stream) for real-time crate/reading updates
 *  2) Preserved existing Agriverse360/RootPulse sensor bridge (:5001 ws:// & HTTP)
 *     WITHOUT modifying any existing sensor code!
 */
export function useLiveStream(onBackendUpdate: () => void, enabled = true) {
  const [sseConnected, setSseConnected] = useState(false);
  const [existingBridgePacket, setExistingBridgePacket] = useState<LiveBridgePacket | null>(null);
  const [offlineMode, setOfflineMode] = useState(!navigator.onLine);
  const onUpdateRef = useRef(onBackendUpdate);
  onUpdateRef.current = onBackendUpdate;

  useEffect(() => {
    const handleOnline = () => setOfflineMode(false);
    const handleOffline = () => setOfflineMode(true);
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  useEffect(() => {
    if (!enabled) return;
    const token = getStoredToken();
    if (!token) return;

    const es = new EventSource(`${API_BASE}/events/stream?token=${encodeURIComponent(token)}`);
    es.addEventListener('connected', () => setSseConnected(true));
    es.addEventListener('update', () => {
      setSseConnected(true);
      onUpdateRef.current();
    });
    es.onerror = () => setSseConnected(false);

    return () => {
      es.close();
      setSseConnected(false);
    };
  }, [enabled]);

  // Passive read-only listener to preserved :5001 Node WebSocket + HTTP latest
  useEffect(() => {
    if (!enabled) return;
    let active = true;
    let ws: WebSocket | null = null;

    const parseExisting = (raw: any, transport: string) => {
      if (!raw || !active) return;
      const obj = raw.telemetry || raw.data || raw;
      if (!obj || typeof obj !== 'object') return;
      if (raw.source === 'initial_default') return; // Never treat static default as LIVE
      if (obj.temperature == null && obj.humidity == null && obj.soilPct == null) return;
      setExistingBridgePacket({
        deviceId: String(obj.deviceId || 'esp32-01'),
        temperature: typeof obj.temperature === 'number' ? obj.temperature : null,
        humidity: typeof obj.humidity === 'number' ? obj.humidity : null,
        soilPct: typeof obj.soilPct === 'number' ? obj.soilPct : null,
        ldrPct: typeof obj.ldrPct === 'number' ? obj.ldrPct : null,
        source: 'LIVE',
        timestamp: String(obj.timestamp || new Date().toISOString()),
        transport
      });
    };

    try {
      const wsUrl = NODE_SENSOR_BASE.replace(/^http/, 'ws') + '/ws';
      ws = new WebSocket(wsUrl);
      ws.onmessage = (evt) => {
        try {
          parseExisting(JSON.parse(evt.data), 'Preserved Sensor WS (:5001)');
        } catch {
          // ignore non-json
        }
      };
    } catch {
      // ignore if :5001 offline
    }

    const poll = async () => {
      try {
        const res = await fetch(`${NODE_SENSOR_BASE}/api/telemetry/latest`, { cache: 'no-cache' });
        if (res.ok) {
          const json = await res.json();
          parseExisting(json, 'Preserved Sensor HTTP (:5001)');
        }
      } catch {
        // :5001 bridge offline — truthful fallback
      }
    };
    poll();
    const timer = setInterval(poll, 10000);

    return () => {
      active = false;
      clearInterval(timer);
      if (ws) ws.close();
    };
  }, [enabled]);

  return { sseConnected, existingBridgePacket, offlineMode };
}
