import { useEffect, useRef, useState } from 'react';
import { API_BASE, NODE_SENSOR_BASE, getStoredToken } from '../lib/api';

export interface LiveBridgePacket {
  deviceId: string;
  temperature: number | null;
  humidity: number | null;
  soilPct: number | null;
  ldrPct: number | null;
  relay1: number | null;
  relay2: number | null;
  mqtt: number | null;
  source: 'LIVE' | 'OFFLINE';
  timestamp: string;
  transport: string;
}

export interface RelayCommandResult {
  success: boolean;
  message?: string;
  error?: string;
  channel?: number;
  state?: string;
}

export async function sendRelayCommand(
  channel: 1 | 2,
  state: 'ON' | 'OFF'
): Promise<RelayCommandResult> {
  const res = await fetch(`${NODE_SENSOR_BASE}/api/telemetry/relay`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ channel, state }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.success === false) {
    throw new Error(
      data.error || data.message || `Relay ${channel} command failed (${res.status})`
    );
  }
  return {
    success: true,
    message: data.message,
    channel: data.channel ?? channel,
    state: data.state ?? state,
  };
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

    let lastPacketAt = 0;
    let lastHttpSignature = '';

    const toNumOrNull = (val: any): number | null => {
      if (typeof val === 'number' && Number.isFinite(val)) return val;
      if (typeof val === 'boolean') return val ? 1 : 0;
      return null;
    };

    const parseExisting = (raw: any, transport: string, fromHttp = false) => {
      if (!raw || !active) return;
      const obj = raw.telemetry || raw.data || raw;
      if (!obj || typeof obj !== 'object') return;
      if (raw.source === 'initial_default') return; // Never treat static default as LIVE
      if (raw.source === 'memory_cache' && !obj.raw) return; // Ignore uninitialized startup dummy cache
      if (
        obj.temperature == null &&
        obj.humidity == null &&
        obj.soilPct == null &&
        obj.ldrPct == null &&
        obj.relay1 == null &&
        obj.relay2 == null &&
        obj.mqtt == null
      ) {
        return;
      }

      if (fromHttp) {
        const sig = [
          obj.deviceId,
          obj.timestamp,
          obj.temperature,
          obj.humidity,
          obj.soilPct,
          obj.ldrPct,
          obj.relay1,
          obj.relay2,
          obj.mqtt,
        ].join('|');
        const parsedTs = obj.timestamp ? Date.parse(String(obj.timestamp)) : NaN;
        const isFreshTs = Number.isFinite(parsedTs) && Date.now() - parsedTs <= 25000;
        if (sig === lastHttpSignature && !isFreshTs) return;
        if (lastHttpSignature === '' && Number.isFinite(parsedTs) && !isFreshTs) {
          lastHttpSignature = sig;
          return;
        }
        lastHttpSignature = sig;
      }

      lastPacketAt = Date.now();
      setExistingBridgePacket({
        deviceId: String(obj.deviceId || 'esp32-01'),
        temperature: toNumOrNull(obj.temperature),
        humidity: toNumOrNull(obj.humidity),
        soilPct: toNumOrNull(obj.soilPct),
        ldrPct: toNumOrNull(obj.ldrPct),
        relay1: toNumOrNull(obj.relay1),
        relay2: toNumOrNull(obj.relay2),
        mqtt: toNumOrNull(obj.mqtt),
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
          parseExisting(JSON.parse(evt.data), 'MQTT Bridge WS (:5001)', false);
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
          parseExisting(json, 'MQTT Bridge HTTP (:5001)', true);
        }
      } catch {
        // :5001 bridge offline — truthful fallback
      }
    };
    poll();
    const timer = setInterval(poll, 10000);
    const staleTimer = setInterval(() => {
      if (lastPacketAt > 0 && Date.now() - lastPacketAt > 20000) {
        lastPacketAt = 0;
        setExistingBridgePacket(null);
      }
    }, 5000);

    return () => {
      active = false;
      clearInterval(timer);
      clearInterval(staleTimer);
      if (ws) ws.close();
    };
  }, [enabled]);

  return { sseConnected, existingBridgePacket, offlineMode };
}
