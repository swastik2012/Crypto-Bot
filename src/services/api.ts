/**
 * AetherTrade AI Frontend API Client
 * Dynamically supports local dev (http://127.0.0.1:8000) and Vercel Serverless
 */
import type { CryptoAsset } from '../types';

const isLocalhost = typeof window !== 'undefined' && (
  window.location.hostname === 'localhost' || 
  window.location.hostname === '127.0.0.1' ||
  window.location.hostname.startsWith('192.168.') ||
  window.location.hostname.startsWith('10.') ||
  window.location.hostname.startsWith('172.') ||
  window.location.hostname.endsWith('.local')
);
const API_BASE_URL = import.meta.env.VITE_API_URL !== undefined 
  ? import.meta.env.VITE_API_URL 
  : (isLocalhost && typeof window !== 'undefined' ? `http://${window.location.hostname}:8000` : '');

const WS_BASE_URL = import.meta.env.VITE_WS_URL || (
  API_BASE_URL.startsWith('https')
    ? API_BASE_URL.replace('https', 'wss')
    : API_BASE_URL.startsWith('http')
    ? API_BASE_URL.replace('http', 'ws')
    : (typeof window !== 'undefined' ? `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}` : 'ws://127.0.0.1:8000')
) + '/ws/live-stream';

export interface LiveTicker {
  symbol: string;
  price: number;
  change24h: number;
  high24h: number;
  low24h: number;
  volume24h: string;
}

export interface SymbolSearchResult {
  query: string;
  best_match: {
    symbol: string;
    pair: string;
    base_asset: string;
    quote_asset: string;
    exchange: string;
    match_score: number;
    current_price: number;
    change_24h: number;
    high_24h?: number;
    low_24h?: number;
    volume_24h: string;
  } | null;
  results: Array<{
    symbol: string;
    pair: string;
    base_asset: string;
    quote_asset: string;
    exchange: string;
    match_score: number;
    current_price: number;
    change_24h: number;
    high_24h?: number;
    low_24h?: number;
    volume_24h: string;
  }>;
}

export interface PaperAccountStateResponse {
  account_id: string;
  quote_currency: string;
  cash_balance: number;
  total_equity: number;
  unrealized_pnl: number;
  realized_pnl: number;
  margin_used: number;
  margin_available: number;
  win_rate_pct: number;
  total_trades_count: number;
  open_positions: Array<any>;
  trade_history: Array<any>;
}

export interface AutoTraderStatus {
  is_running: boolean;
  interval_seconds: number;
  seconds_until_next_cycle: number;
  last_run_timestamp: number | null;
  next_run_timestamp: number | null;
  cycle_count: number;
  active_positions_count: number;
  max_positions_limit?: number;
  recent_logs: Array<any>;
}

export interface AuthUserProfile {
  uid: string;
  email: string;
  name: string;
  picture?: string;
  role: 'admin' | 'viewer';
  is_admin: boolean;
  eligible_admin?: boolean;
}

export interface AuthConfigResponse {
  firebase_configured: boolean;
  firebase_config: {
    apiKey?: string;
    authDomain?: string;
    projectId?: string;
    storageBucket?: string;
    messagingSenderId?: string;
    appId?: string;
  };
}

const AUTH_TOKEN_KEY = 'aethertrade_session_token_v1';
const AUTH_USER_KEY = 'aethertrade_auth_user_v1';
const useHttpOnlyCookieOnly = !isLocalhost && API_BASE_URL === '';

let inMemoryToken = '';
let unauthorizedListener: (() => void) | null = null;

function getStoredToken(): string {
  if (inMemoryToken) return inMemoryToken;
  if (useHttpOnlyCookieOnly) return '';
  try {
    return sessionStorage.getItem(AUTH_TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

async function authFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  const response = await fetch(input, {
    ...init,
    headers,
    credentials: 'include',
  });
  if (response.status === 401 && unauthorizedListener) {
    unauthorizedListener();
  }
  return response;
}

export const api = {
  getAuthToken(): string {
    return getStoredToken();
  },

  getStoredUser(): AuthUserProfile | null {
    try {
      const storage = useHttpOnlyCookieOnly ? sessionStorage : localStorage;
      const raw = storage.getItem(AUTH_USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  },

  setAuthSession(token: string, user: AuthUserProfile): void {
    inMemoryToken = useHttpOnlyCookieOnly ? '' : token;
    try {
      // Remove any legacy localStorage token from prior builds
      localStorage.removeItem(AUTH_TOKEN_KEY);
      if (useHttpOnlyCookieOnly) {
        sessionStorage.setItem(AUTH_USER_KEY, JSON.stringify(user));
      } else {
        sessionStorage.setItem(AUTH_TOKEN_KEY, token);
        localStorage.setItem(AUTH_USER_KEY, JSON.stringify(user));
      }
    } catch {
      // ignore storage errors
    }
  },

  clearAuthSession(): void {
    inMemoryToken = '';
    try {
      localStorage.removeItem(AUTH_TOKEN_KEY);
      localStorage.removeItem(AUTH_USER_KEY);
      sessionStorage.removeItem(AUTH_TOKEN_KEY);
      sessionStorage.removeItem(AUTH_USER_KEY);
    } catch {
      // ignore storage errors
    }
  },

  setUnauthorizedHandler(cb: (() => void) | null): void {
    unauthorizedListener = cb;
  },

  getAuthorizedWebSocketUrl(): string {
    const token = getStoredToken();
    return token ? `${WS_BASE_URL}?token=${encodeURIComponent(token)}` : WS_BASE_URL;
  },

  async fetchAuthConfig(): Promise<AuthConfigResponse> {
    try {
      const res = await fetch(`${API_BASE_URL}/api/auth/config`);
      if (res.ok) return await res.json();
    } catch (e) {
      console.warn('[API] Auth config error:', e);
    }
    return { firebase_configured: false, firebase_config: {} };
  },

  async firebaseLogin(idToken: string, loginType: 'admin' | 'viewer'): Promise<{ access_token: string; user: AuthUserProfile }> {
    const res = await fetch(`${API_BASE_URL}/api/auth/firebase-login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ id_token: idToken, login_type: loginType }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data?.detail || `Authentication failed (${res.status})`);
    }
    this.setAuthSession(data.access_token, data.user);
    return data;
  },

  async fetchCurrentUser(): Promise<AuthUserProfile | null> {
    try {
      const token = getStoredToken();
      if (!useHttpOnlyCookieOnly && !token) return null;
      const headers: Record<string, string> = {};
      if (token) headers['Authorization'] = `Bearer ${token}`;
      const res = await fetch(`${API_BASE_URL}/api/auth/me`, {
        headers,
        credentials: 'include',
      });
      if (res.ok) {
        const data = await res.json();
        if (data?.user) {
          this.setAuthSession(token, data.user);
          return data.user;
        }
      } else if (res.status === 401) {
        this.clearAuthSession();
      }
    } catch (e) {
      console.warn('[API] Current user check error:', e);
    }
    return null;
  },

  async logoutAuth(): Promise<void> {
    const token = getStoredToken();
    this.clearAuthSession();
    try {
      const headers: Record<string, string> = {};
      if (token) headers['Authorization'] = `Bearer ${token}`;
      await fetch(`${API_BASE_URL}/api/auth/logout`, {
        method: 'POST',
        headers,
        credentials: 'include',
      });
    } catch {
      // ignore network error on logout
    }
  },

  // 1. Fetch Real-time Live Ticker Prices (from Backend / Binance Vision)
  async fetchLiveTicker(symbol: string): Promise<LiveTicker | null> {
    try {
      const response = await authFetch(`${API_BASE_URL}/api/search-symbol`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: symbol, limit: 1 }),
      });
      if (response.ok) {
        const data = await response.json();
        const m = data?.best_match;
        if (m && typeof m.current_price === 'number') {
          const factor = m.current_price < 1 ? 10000 : 100;
          return {
            symbol: m.symbol,
            price: m.current_price,
            change24h: m.change_24h,
            high24h: m.high_24h ?? Math.round(m.current_price * 1.02 * factor) / factor,
            low24h: m.low_24h ?? Math.round(m.current_price * 0.98 * factor) / factor,
            volume24h: m.volume_24h,
          };
        }
      }
    } catch {
      // Backend unreachable; fall through to direct market feed
    }

    const bSym = symbol.replace('/', '').toUpperCase();
    const pairSym = bSym.includes('USDT') ? bSym : `${bSym}USDT`;
    for (const host of ['https://data-api.binance.vision', 'https://api.binance.com']) {
      try {
        const bResp = await fetch(`${host}/api/v3/ticker/24hr?symbol=${pairSym}`);
        if (bResp.ok) {
          const bData = await bResp.json();
          const quoteVol = parseFloat(bData.quoteVolume);
          return {
            symbol,
            price: parseFloat(bData.lastPrice),
            change24h: parseFloat(bData.priceChangePercent),
            high24h: parseFloat(bData.highPrice),
            low24h: parseFloat(bData.lowPrice),
            volume24h: quoteVol >= 1e9 ? `$${(quoteVol / 1e9).toFixed(1)}B` : `$${(quoteVol / 1e6).toFixed(1)}M`,
          };
        }
      } catch (err) {
        console.warn(`[API] Ticker fetch error (${host}):`, err);
      }
    }
    return null;
  },

  // 1b. Fetch Curated Supported Assets with Live Prices from Backend
  async fetchSupportedAssets(): Promise<CryptoAsset[] | null> {
    try {
      const response = await authFetch(`${API_BASE_URL}/api/supported-assets`);
      if (response.ok) {
        const data = await response.json();
        if (data.assets && Array.isArray(data.assets)) {
          return data.assets;
        }
      }
    } catch {
      // Offline fallback
    }
    return null;
  },

  // 2. Fuzzy Symbol Search
  async searchSymbol(query: string, preferredQuote: string = 'USDT'): Promise<SymbolSearchResult> {
    try {
      const response = await authFetch(`${API_BASE_URL}/api/search-symbol`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, preferred_quote: preferredQuote, limit: 6 }),
      });
      if (!response.ok) throw new Error('Search failed');
      return await response.json();
    } catch (e) {
      console.warn('[API] Backend search unavailable, using client fallback:', e);
      return {
        query,
        best_match: {
          symbol: query.toUpperCase(),
          pair: `${query.toUpperCase()}/USDT`,
          base_asset: query.toUpperCase(),
          quote_asset: preferredQuote,
          exchange: 'BINANCE',
          match_score: 100,
          current_price: 71700,
          change_24h: -3.5,
          volume_24h: '$32.4B',
        },
        results: [],
      };
    }
  },

  // 3. Fetch Paper Trading Account State
  async getPaperAccountState(): Promise<PaperAccountStateResponse | null> {
    try {
      const response = await authFetch(`${API_BASE_URL}/api/paper-trading/state`);
      if (!response.ok) throw new Error('Failed to fetch state');
      return await response.json();
    } catch (e) {
      console.warn('[API] Backend paper state unavailable:', e);
      return null;
    }
  },

  // 4. Trigger 4-Stage LangGraph Multi-Agent Consensus
  async runMultiAgentAnalysis(payload: {
    symbol: string;
    timeframe: string;
    chart_image_base64?: string;
    current_price?: number;
    strategy_preset?: string;
    auto_execute?: boolean;
    custom_gemini_key?: string;
    custom_nvidia_key?: string;
    custom_openai_key?: string;
    custom_deepseek_key?: string;
    custom_typesafe_key?: string;
    custom_jev_key?: string;
  }) {
    try {
      const response = await authFetch(`${API_BASE_URL}/api/analyze-and-trade`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!response.ok) throw new Error('Analysis request failed');
      return await response.json();
    } catch (e) {
      console.warn('[API] Analysis endpoint unavailable, using simulated data:', e);
      return null;
    }
  },

  async fetchLatestAnalysis(symbol: string): Promise<any> {
    try {
      const clean = symbol.replace('/', '').toUpperCase();
      const res = await authFetch(`${API_BASE_URL}/api/analysis/latest/${clean}`);
      if (res.ok) {
        const data = await res.json();
        return data.data;
      }
    } catch {
      // Offline fallback
    }
    return null;
  },

  // 5. Autonomous 30-Minute Trader Controls
  async getAutoTraderStatus(): Promise<AutoTraderStatus | null> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/auto-trader/status`);
      if (res.ok) return await res.json();
    } catch {
      // Offline fallback
    }
    return null;
  },

  async toggleAutoTrader(): Promise<boolean> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/auto-trader/toggle`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        return data.is_running;
      }
    } catch (e) {
      console.warn('[API] Toggle auto trader error:', e);
    }
    return false;
  },

  // 6. Fetch Live Multi-Agent Recent Consensus Signals
  async fetchRecentConsensusSignals(): Promise<{
    signals: any[];
    win_rate: number;
    total_count: number;
  } | null> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/consensus/recent-signals?limit=10`);
      if (res.ok) {
        return await res.json();
      }
    } catch (e) {
      console.warn('[API] Failed to fetch live consensus signals:', e);
    }
    return null;
  },

  async triggerAutoTraderNow() {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/auto-trader/trigger-now`, { method: 'POST' });
      if (res.ok) return await res.json();
    } catch (e) {
      console.warn('[API] Trigger auto trader cycle error:', e);
    }
    return null;
  },

  async resetAutoTraderTimer(): Promise<AutoTraderStatus | null> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/auto-trader/reset-timer`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        return data.state;
      }
    } catch (e) {
      console.warn('[API] Reset auto-trader timer error:', e);
    }
    return null;
  },

  async placePaperOrder(order: {
    symbol: string;
    side: 'LONG' | 'SHORT';
    size_usd: number;
    leverage: number;
    entry_price?: number;
    take_profit_1?: number;
    take_profit_2?: number;
    stop_loss?: number;
    agent_rationale?: string;
  }): Promise<any | null> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/paper-trading/order`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          symbol: order.symbol,
          side: order.side,
          size_usd: order.size_usd,
          leverage: order.leverage,
          entry_price: order.entry_price,
          take_profit_1: order.take_profit_1,
          take_profit_2: order.take_profit_2,
          stop_loss: order.stop_loss,
          order_type: 'MARKET',
          agent_rationale: order.agent_rationale || 'Manual Trade via Web Dashboard',
        }),
      });
      if (res.ok) return await res.json();
    } catch (e) {
      console.warn('[API] Place paper order error:', e);
    }
    return null;
  },

  async closePaperPosition(positionId: string, exitPrice?: number): Promise<PaperAccountStateResponse | null> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/paper-trading/close`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ position_id: positionId, exit_price: exitPrice }),
      });
      if (res.ok) return await res.json();
    } catch (e) {
      console.warn('[API] Close paper position error:', e);
    }
    return null;
  },

  async resetPaperAccount(): Promise<any> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/paper-trading/reset`, { method: 'POST' });
      if (res.ok) return await res.json();
    } catch (e) {
      console.warn('[API] Reset paper account error:', e);
    }
    return null;
  },

  // 6. Agent Telemetry & Diagnostics
  async getTelemetryLogs(limit: number = 100, provider?: string) {
    try {
      const base = API_BASE_URL || (typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:8000');
      const url = new URL('/api/telemetry/logs', base);
      url.searchParams.append('limit', limit.toString());
      if (provider && provider !== 'All') {
        url.searchParams.append('provider', provider);
      }
      const res = await authFetch(url.toString());
      if (res.ok) return await res.json();
    } catch (e) {
      console.warn('[API] Telemetry logs fetch error:', e);
    }
    return null;
  },

  async clearTelemetryLogs() {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/telemetry/clear`, { method: 'POST' });
      if (res.ok) return await res.json();
    } catch (e) {
      console.warn('[API] Clear telemetry logs error:', e);
    }
    return null;
  },

  async getTradeLearnings(): Promise<{ status: string; count: number; learnings: any[] }> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/paper-trading/learnings`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch (e) {
      console.warn('[API] Failed to fetch trade learnings:', e);
      return { status: 'fallback', count: 0, learnings: [] };
    }
  },

  // 7. Fetch Real-time Live Forex Exchange Rates (USD/INR etc)
  async fetchForexRates(): Promise<Record<string, number> | null> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/forex/rates`);
      if (res.ok) {
        const data = await res.json();
        if (data && data.rates) return data.rates;
      }
    } catch {
      // Fallback directly to public live Forex feed
      try {
        const publicRes = await fetch('https://open.er-api.com/v6/latest/USD');
        if (publicRes.ok) {
          const data = await publicRes.json();
          if (data && data.rates) return data.rates;
        }
      } catch (err) {
        console.warn('[API] Forex public fallback notice:', err);
      }
    }
    return null;
  },

  // 8. Connect WebSocket Live Stream
  connectLiveStream(onMessage: (data: any) => void) {
    try {
      const ws = new WebSocket(WS_BASE_URL);
      ws.onmessage = (event) => {
        try {
          const parsed = JSON.parse(event.data);
          onMessage(parsed);
        } catch (err) {
          console.error('[WS] Parse error:', err);
        }
      };
      ws.onerror = (err) => console.warn('[WS] Stream disconnected:', err);
      return ws;
    } catch (e) {
      console.warn('[WS] Failed to connect WebSocket:', e);
      return null;
    }
  },

  // 9. Fetch Real-time Macroeconomic Calendar & Circuit Breaker Status
  async fetchMacroCalendarStatus(): Promise<any> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/macro-calendar/status`);
      if (res.ok) {
        return await res.json();
      }
    } catch (e) {
      console.warn('[API] Macro calendar fetch error, using fallback:', e);
    }
    return {
      status: 'CLEAR',
      lockout_active: false,
      tighten_stops_required: false,
      active_event_name: null,
      active_event_impact: null,
      minutes_to_event: null,
      directive: 'Macro conditions clear. Standard algorithmic trade execution permitted.',
      upcoming_events: [],
    };
  },

  async fetchMacroCalendarEvents(limit: number = 10): Promise<any[]> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/macro-calendar/events?limit=${limit}`);
      if (res.ok) {
        return await res.json();
      }
    } catch (e) {
      console.warn('[API] Macro calendar events error:', e);
    }
    return [];
  },

  async fetchLearningSummary(): Promise<any> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/learning/summary`);
      if (res.ok) {
        return await res.json();
      }
    } catch (e) {
      console.warn('[API] fetchLearningSummary error:', e);
    }
    return null;
  },

  async fetchTradePostMortems(limit: number = 25): Promise<any[]> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/learning/post-mortems?limit=${limit}`);
      if (res.ok) {
        return await res.json();
      }
    } catch (e) {
      console.warn('[API] fetchTradePostMortems error:', e);
    }
    return [];
  },

  async fetchPlaybookRules(): Promise<{ status: string; count: number; rules: any[] }> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/learning/rules`);
      if (res.ok) {
        return await res.json();
      }
    } catch (e) {
      console.warn('[API] fetchPlaybookRules error:', e);
    }
    return { status: 'fallback', count: 0, rules: [] };
  },

  async triggerAuditAll(limit: number = 15): Promise<any> {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/learning/audit-all?limit=${limit}`, {
        method: 'POST',
      });
      if (res.ok) {
        return await res.json();
      }
    } catch (e) {
      console.warn('[API] triggerAuditAll error:', e);
    }
    return null;
  },
};
