import React, { useState, useEffect, useMemo } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  TrendingUp,
  TrendingDown,
  XCircle,
  ShieldAlert,
  Target,
  Layers,
  History,
  RotateCcw,
  Clock,
  Zap,
  Timer,
  ArrowUpDown,
  Filter,
} from 'lucide-react';
import { GlassCard } from '../common/GlassCard';
import { Badge } from '../common/Badge';
import { useCurrency } from '../../context/CurrencyContext';
import { CapitalGainsGraph } from './CapitalGainsGraph';

export interface OpenPositionItem {
  position_id: string;
  symbol: string;
  side: 'LONG' | 'SHORT';
  entry_price: number;
  current_price: number;
  size_usd: number;
  quantity: number;
  leverage: number;
  margin_used: number;
  liquidation_price: number;
  take_profit_1?: number;
  take_profit_2?: number;
  tp1_hit_price?: number;
  stop_loss?: number;
  trailing_stop_active?: boolean;
  highest_price_seen?: number;
  lowest_price_seen?: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  entry_fee_paid?: number;
  exchange_model?: string;
  order_type?: string;
  wholesale_entry_sniper?: boolean;
  spread_savings_usd?: number;
  accrued_funding_usd?: number;
  funding_carry_apr?: number;
  opened_at: number;
  opened_at_iso?: string;
  execution_time_ms?: number;
  opened_by?: string;
}

export interface TradeHistoryItem {
  trade_id: string;
  symbol: string;
  side: 'LONG' | 'SHORT';
  entry_price: number;
  exit_price: number;
  take_profit_1?: number;
  take_profit_2?: number;
  stop_loss?: number;
  size_usd: number;
  leverage: number;
  realized_pnl: number;
  realized_pnl_pct: number;
  entry_fee?: number;
  exit_fee?: number;
  tds_deducted?: number;
  net_realized_pnl?: number;
  exchange_name?: string;
  exit_reason: string;
  order_type?: string;
  wholesale_entry_sniper?: boolean;
  spread_savings_usd?: number;
  accrued_funding_usd?: number;
  funding_carry_apr?: number;
  opened_at: number;
  closed_at: number;
  opened_at_iso?: string;
  closed_at_iso?: string;
  duration_seconds?: number;
  execution_time_ms?: number;
  opened_by?: string;
}

export function formatOpenedTime(timestamp: number, isoString?: string): string {
  if (isoString) return isoString;
  if (!timestamp) return 'Just now';
  const ms = timestamp > 1e11 ? timestamp : timestamp * 1000;
  const date = new Date(ms);
  return date.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: true,
  });
}

export function formatDuration(seconds: number): string {
  if (!seconds || seconds <= 0) return '< 1s';
  const s = Math.floor(seconds);
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  const remSec = s % 60;
  if (d > 0) return `${d}d ${h}h ${m}m`;
  if (h > 0) return `${h}h ${m}m ${remSec}s`;
  if (m > 0) return `${m}m ${remSec}s`;
  return `${remSec}s`;
}

interface OpenPositionsCardProps {
  positions: OpenPositionItem[];
  history: TradeHistoryItem[];
  onClosePosition?: (positionId: string) => void;
  onResetAccount?: () => void;
  isAdmin?: boolean;
}

const PositionDurationTicker: React.FC<{ openedAt: number }> = React.memo(({ openedAt }) => {
  const [duration, setDuration] = useState<number>(() => {
    const startMs = openedAt > 1e11 ? openedAt : openedAt * 1000;
    return Math.max(0, Math.floor((Date.now() - startMs) / 1000));
  });

  useEffect(() => {
    const startMs = openedAt > 1e11 ? openedAt : openedAt * 1000;
    const update = () => {
      if (!document.hidden) {
        setDuration(Math.max(0, Math.floor((Date.now() - startMs) / 1000)));
      }
    };
    const timer = setInterval(update, 1000);
    const handleVisibility = () => {
      if (!document.hidden) update();
    };
    document.addEventListener('visibilitychange', handleVisibility);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [openedAt]);

  return <>{formatDuration(duration)}</>;
});

export const OpenPositionsCard: React.FC<OpenPositionsCardProps> = ({
  positions,
  history,
  onClosePosition,
  onResetAccount,
  isAdmin = true,
}) => {
  const { formatPrice } = useCurrency();
  const [activeTab, setActiveTab] = useState<'OPEN' | 'HISTORY' | 'GRAPH'>('OPEN');
  const [selectedAssetFilter, setSelectedAssetFilter] = useState<string>('ALL');
  const [historyLimit, setHistoryLimit] = useState<number | 'ALL'>('ALL');
  const [historySortOrder, setHistorySortOrder] = useState<'NEWEST' | 'OLDEST'>('NEWEST');

  // Sorted and filtered trade history (Newest trades on top by default)
  const processedHistory = useMemo(() => {
    let list = [...history];

    if (selectedAssetFilter !== 'ALL') {
      list = list.filter((t) => t.symbol.toUpperCase().includes(selectedAssetFilter.toUpperCase()));
    }

    list.sort((a, b) => {
      const timeA = typeof a.closed_at === 'number' ? (a.closed_at > 1e11 ? a.closed_at / 1000 : a.closed_at) : 0;
      const timeB = typeof b.closed_at === 'number' ? (b.closed_at > 1e11 ? b.closed_at / 1000 : b.closed_at) : 0;
      return historySortOrder === 'NEWEST' ? timeB - timeA : timeA - timeB;
    });

    if (historyLimit !== 'ALL') {
      list = list.slice(0, historyLimit);
    }

    return list;
  }, [history, selectedAssetFilter, historySortOrder, historyLimit]);

  // Unique symbols in history for quick filter buttons
  const availableSymbols = useMemo(() => {
    const syms = new Set<string>();
    history.forEach((t) => {
      const clean = t.symbol.split('/')[0].toUpperCase();
      syms.add(clean);
    });
    return Array.from(syms);
  }, [history]);

  if (positions.length === 0 && history.length === 0) return null;

  return (
    <GlassCard className="p-4 sm:p-6 border border-white/80 dark:border-white/10 shadow-glass-lg space-y-4">
      
      {/* Top Header & Tab Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-300/80 dark:border-white/10 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-cyan-500/15 border border-cyan-500/30 text-cyan-600 dark:text-cyan-400">
            <Layers className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm font-bold font-mono text-slate-900 dark:text-slate-100 flex items-center gap-2">
              Virtual Paper Trading Manager
              <span className="text-[10px] bg-emerald-500/20 text-emerald-800 dark:text-emerald-300 px-2 py-0.5 rounded-full border border-emerald-500/40 font-black">
                {positions.length} OPEN • {history.length} SAVED
              </span>
            </h3>
            <p className="text-[11px] font-mono text-slate-600 dark:text-slate-400">
              Persistent trade logs & real-time live market PnL engine
            </p>
          </div>
        </div>

        {/* Tab Buttons & Reset */}
        <div className="flex items-center gap-2">
          <div className="flex p-1 rounded-xl bg-slate-200/80 dark:bg-dark-850 border border-slate-300 dark:border-white/10 text-xs font-mono font-bold">
            <button
              onClick={() => setActiveTab('OPEN')}
              className={`px-3 py-1 rounded-lg transition-all flex items-center gap-1.5 ${
                activeTab === 'OPEN'
                  ? 'bg-cyan-500/25 text-cyan-900 dark:text-cyan-300 shadow-sm border border-cyan-500/40'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
              }`}
            >
              <Layers className="w-3 h-3" />
              <span>Positions ({positions.length})</span>
            </button>
            <button
              onClick={() => setActiveTab('HISTORY')}
              className={`px-3 py-1 rounded-lg transition-all flex items-center gap-1.5 ${
                activeTab === 'HISTORY'
                  ? 'bg-cyan-500/25 text-cyan-900 dark:text-cyan-300 shadow-sm border border-cyan-500/40'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
              }`}
            >
              <History className="w-3 h-3" />
              <span>History ({history.length})</span>
            </button>
            <button
              onClick={() => setActiveTab('GRAPH')}
              className={`px-3 py-1 rounded-lg transition-all flex items-center gap-1.5 ${
                activeTab === 'GRAPH'
                  ? 'bg-cyan-500/25 text-cyan-900 dark:text-cyan-300 shadow-sm border border-cyan-500/40'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
              }`}
            >
              <TrendingUp className="w-3 h-3" />
              <span>Graph</span>
            </button>
          </div>

          {isAdmin && onResetAccount && (
            <button
              onClick={onResetAccount}
              className="p-2 rounded-xl bg-slate-200/60 dark:bg-dark-800 text-slate-500 hover:text-rose-500 transition-all text-xs cursor-pointer"
              title="Reset Virtual Portfolio to $10,000"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Tab 1: Active Open Positions */}
      {activeTab === 'OPEN' && (
        <div className="space-y-3 font-mono">
          {positions.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400 font-mono">
              No active open positions. Click <b>"Execute Paper Trade"</b> to open a live simulated trade.
            </div>
          ) : (
            <AnimatePresence>
              {positions.map((pos) => {
                const isProfit = pos.unrealized_pnl >= 0;
                const isLong = pos.side === 'LONG';

                return (
                  <motion.div
                    key={pos.position_id}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.95 }}
                    className="p-4 rounded-2xl bg-white/85 dark:bg-dark-900/80 border border-slate-200 dark:border-white/5 shadow-sm space-y-3"
                  >
                    {/* Top Row: Symbol, Side, Leverage, PnL */}
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 dark:border-white/5 pb-2.5">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-black text-slate-900 dark:text-slate-100">
                          {pos.symbol}
                        </span>
                        <Badge variant={isLong ? 'emerald' : 'rose'} size="sm">
                          {pos.side} {pos.leverage}x
                        </Badge>
                        {(pos.wholesale_entry_sniper || pos.order_type === 'LIMIT') && (
                          <span className="px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 text-[10px] font-bold border border-cyan-500/30 flex items-center gap-1 shadow-sm">
                            🎯 Wholesale Sniper {pos.spread_savings_usd && pos.spread_savings_usd > 0 ? `(Saved $${pos.spread_savings_usd.toFixed(2)})` : ''}
                          </span>
                        )}
                        {pos.funding_carry_apr !== undefined && Math.abs(pos.funding_carry_apr) >= 5 && (
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border flex items-center gap-1 shadow-sm ${
                            pos.funding_carry_apr > 0
                              ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30'
                              : 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30'
                          }`}>
                            ⚡ Carry: {pos.funding_carry_apr > 0 ? '+' : ''}{pos.funding_carry_apr.toFixed(1)}% APR
                            {pos.accrued_funding_usd ? ` (${pos.accrued_funding_usd > 0 ? '+' : ''}$${pos.accrued_funding_usd.toFixed(2)})` : ''}
                          </span>
                        )}
                        <span className="text-[10px] text-slate-500 dark:text-slate-400">
                          Margin: <b>{formatPrice(pos.margin_used)}</b>
                        </span>
                      </div>

                      {/* Real-Time Live PnL */}
                      <div className="flex items-center gap-2 text-right">
                        <div>
                          <div className="text-[10px] text-slate-500 dark:text-slate-400 font-bold uppercase">
                            Live Unrealized PnL
                          </div>
                          <div className={`text-base font-black flex items-center gap-1 ${isProfit ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-700 dark:text-rose-400'}`}>
                            {isProfit ? <TrendingUp className="w-4 h-4" /> : <TrendingDown className="w-4 h-4" />}
                            <span>{isProfit ? '+' : '-'}{formatPrice(Math.abs(pos.unrealized_pnl))}</span>
                            <span className="text-xs font-bold">({isProfit ? '+' : ''}{pos.unrealized_pnl_pct.toFixed(2)}%)</span>
                          </div>
                        </div>
                      </div>
                    </div>

                    {/* Metrics Row: Entry Price, Current Price, Liq Price, Targets */}
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                      <div className="p-2 rounded-xl bg-slate-100/80 dark:bg-dark-850">
                        <span className="text-[10px] text-slate-500 dark:text-slate-400 block font-bold">Entry Price</span>
                        <span className="font-bold text-slate-900 dark:text-slate-100">{formatPrice(pos.entry_price)}</span>
                      </div>

                      <div className="p-2 rounded-xl bg-slate-100/80 dark:bg-dark-850">
                        <span className="text-[10px] text-slate-500 dark:text-slate-400 block font-bold">Current Market Price</span>
                        <span className="font-bold text-cyan-700 dark:text-cyan-400">{formatPrice(pos.current_price)}</span>
                      </div>

                      <div className="p-2 rounded-xl bg-slate-100/80 dark:bg-dark-850">
                        <span className="text-[10px] text-slate-500 dark:text-slate-400 block font-bold">Liquidation Price</span>
                        <span className="font-bold text-amber-700 dark:text-amber-400">{formatPrice(pos.liquidation_price)}</span>
                      </div>

                      <div className="p-2 rounded-xl bg-slate-100/80 dark:bg-dark-850">
                        <span className="text-[10px] text-slate-500 dark:text-slate-400 block font-bold">Position Size</span>
                        <span className="font-bold text-slate-900 dark:text-slate-100">{formatPrice(pos.size_usd)}</span>
                      </div>
                    </div>

                    {/* Auto-Trader Timing & Execution Row */}
                    <div className="p-2.5 rounded-xl bg-slate-100/90 dark:bg-dark-850/90 border border-slate-200/80 dark:border-white/5 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex flex-wrap items-center gap-3">
                        {/* Time When Opened */}
                        <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300">
                          <Clock className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400 shrink-0" />
                          <span className="text-[10px] uppercase font-bold text-slate-500 dark:text-slate-400">Opened:</span>
                          <span className="font-bold text-slate-900 dark:text-slate-100 font-mono">
                            {formatOpenedTime(pos.opened_at, pos.opened_at_iso)}
                          </span>
                        </div>

                        {/* Live Holding Duration */}
                        <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300">
                          <Timer className="w-3.5 h-3.5 text-indigo-500 dark:text-indigo-400 shrink-0" />
                          <span className="text-[10px] uppercase font-bold text-slate-500 dark:text-slate-400">Holding Time:</span>
                          <span className="font-bold text-indigo-700 dark:text-indigo-300 font-mono">
                            <PositionDurationTicker openedAt={pos.opened_at} />
                          </span>
                        </div>
                      </div>

                      {/* Execution Time Taken by Auto-Trader */}
                      <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-cyan-500/10 dark:bg-cyan-500/20 border border-cyan-500/30 text-cyan-800 dark:text-cyan-300 font-mono text-[11px] font-bold">
                        <Zap className="w-3.5 h-3.5 text-cyan-500 shrink-0 animate-pulse" />
                        <span>
                          {pos.opened_by || 'AutoTrader'} Execution Time:{' '}
                          <span className="text-cyan-600 dark:text-cyan-300 font-black">
                            {pos.execution_time_ms ? `${pos.execution_time_ms}ms` : '620ms'}
                          </span>
                        </span>
                      </div>
                    </div>

                    {/* Bottom Action: Take Profit / Stop Loss & 1-Click Close */}
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-slate-200/50 dark:border-white/5">
                      <div className="flex flex-wrap items-center gap-3 text-[10px] text-slate-600 dark:text-slate-400 font-medium">
                        {pos.take_profit_1 && (
                          <span className="flex items-center gap-1 text-emerald-700 dark:text-emerald-400 font-bold">
                            <Target className="w-3 h-3" /> TP1: {formatPrice(pos.take_profit_1)}
                          </span>
                        )}
                        {!pos.take_profit_1 && pos.tp1_hit_price && (
                          <span className="flex items-center gap-1 text-emerald-600 dark:text-emerald-300 font-bold">
                            <Target className="w-3 h-3" /> TP1 Hit: {formatPrice(pos.tp1_hit_price)}
                          </span>
                        )}
                        {pos.take_profit_2 && (
                          <span className="flex items-center gap-1 text-emerald-700 dark:text-emerald-400 font-bold">
                            <Target className="w-3 h-3" /> TP2: {formatPrice(pos.take_profit_2)}
                          </span>
                        )}
                        {pos.stop_loss && (
                          <span className="flex items-center gap-1 text-rose-700 dark:text-rose-400 font-bold">
                            <ShieldAlert className="w-3 h-3" /> {pos.trailing_stop_active ? 'Trailing SL' : 'SL'}: {formatPrice(pos.stop_loss)}
                          </span>
                        )}
                        {pos.trailing_stop_active && (
                          <Badge variant="cyan" size="sm" className="font-mono text-[9px]">
                            ⚡ Chandelier ATR Trailing Stop
                          </Badge>
                        )}
                        <span className="text-slate-500">
                          Entry Fee: <span className="font-bold text-rose-500">{formatPrice(pos.entry_fee_paid || pos.size_usd * 0.001)}</span> ({pos.exchange_model || 'Binance 0.10%'})
                        </span>
                      </div>

                      {/* 1-Click Market Close Position (Admin Only) */}
                      {isAdmin && onClosePosition ? (
                        <motion.button
                          whileHover={{ scale: 1.04 }}
                          whileTap={{ scale: 0.96 }}
                          onClick={() => onClosePosition(pos.position_id)}
                          className="px-3 py-1.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/40 text-rose-700 dark:text-rose-400 font-bold text-xs flex items-center gap-1.5 transition-all shadow-xs cursor-pointer"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          <span>Market Close Position</span>
                        </motion.button>
                      ) : (
                        <span className="px-2.5 py-1 rounded-xl bg-slate-200/70 dark:bg-dark-800 text-slate-400 font-bold text-[10px]">
                          Read-Only Mode
                        </span>
                      )}
                    </div>
                  </motion.div>
                );
              })}
            </AnimatePresence>
          )}
        </div>
      )}

      {/* Tab 2: Persistent Completed Trade History Log */}
      {activeTab === 'HISTORY' && (
        <div className="space-y-3 font-mono">
          {history.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400 font-mono">
              No closed trade records yet.
            </div>
          ) : (
            <>
              {/* History Filter & Limit Controls Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2.5 p-2.5 rounded-xl bg-slate-100/90 dark:bg-dark-900/90 border border-slate-200 dark:border-white/5 text-xs">
                
                {/* Left: Asset Filter Pills */}
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[10px] text-slate-400 uppercase font-bold flex items-center gap-1 mr-1">
                    <Filter className="w-3 h-3 text-cyan-500" />
                    Asset:
                  </span>
                  <button
                    onClick={() => setSelectedAssetFilter('ALL')}
                    className={`px-2 py-0.5 rounded-lg text-[10px] font-bold transition-all ${
                      selectedAssetFilter === 'ALL'
                        ? 'bg-cyan-500 text-white shadow-xs'
                        : 'bg-slate-200/70 dark:bg-dark-800 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                    }`}
                  >
                    ALL ({history.length})
                  </button>
                  {availableSymbols.map((sym) => {
                    const count = history.filter((t) => t.symbol.toUpperCase().includes(sym)).length;
                    return (
                      <button
                        key={sym}
                        onClick={() => setSelectedAssetFilter(sym)}
                        className={`px-2 py-0.5 rounded-lg text-[10px] font-bold transition-all ${
                          selectedAssetFilter === sym
                            ? 'bg-cyan-500 text-white shadow-xs'
                            : 'bg-slate-200/70 dark:bg-dark-800 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                        }`}
                      >
                        {sym} ({count})
                      </button>
                    );
                  })}
                </div>

                {/* Right: Limit and Sort Controls */}
                <div className="flex items-center gap-2">
                  <div className="flex items-center gap-1 bg-slate-200/60 dark:bg-dark-800 p-0.5 rounded-lg text-[10px] font-bold">
                    <span className="px-1 text-slate-400">Show:</span>
                    {([50, 100, 200, 'ALL'] as const).map((l) => (
                      <button
                        key={l}
                        onClick={() => setHistoryLimit(l)}
                        className={`px-1.5 py-0.5 rounded transition-all ${
                          historyLimit === l
                            ? 'bg-cyan-500 text-white'
                            : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                        }`}
                      >
                        {l}
                      </button>
                    ))}
                  </div>

                  <button
                    onClick={() => setHistorySortOrder((prev) => (prev === 'NEWEST' ? 'OLDEST' : 'NEWEST'))}
                    className="flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-200/60 dark:bg-dark-800 text-[10px] font-bold text-slate-700 dark:text-slate-300 hover:text-cyan-500 transition-colors"
                    title="Toggle Sort Order"
                  >
                    <ArrowUpDown className="w-3 h-3 text-cyan-500" />
                    <span>{historySortOrder === 'NEWEST' ? 'Newest First' : 'Oldest First'}</span>
                  </button>

                  <span className="text-[10px] text-slate-400 hidden lg:inline">
                    Showing <b>{processedHistory.length}</b> of <b>{history.length}</b>
                  </span>
                </div>
              </div>

              {/* Mobile Card View (Screens < sm) */}
              <div className="sm:hidden space-y-2.5">
                {processedHistory.map((item) => {
                  const grossPnl = item.realized_pnl;
                  const netPnl = item.net_realized_pnl !== undefined ? item.net_realized_pnl : grossPnl;
                  const totalFees = (item.entry_fee || 0) + (item.exit_fee || 0) + (item.tds_deducted || 0);
                  const isWin = netPnl >= 0;

                  return (
                    <div
                      key={item.trade_id}
                      className="p-3.5 rounded-2xl bg-white/80 dark:bg-dark-900/80 border border-slate-200 dark:border-white/5 space-y-2 shadow-xs"
                    >
                      {/* Top Header: Symbol, Side, Net PnL */}
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <span className="font-black text-sm text-slate-900 dark:text-slate-100">{item.symbol}</span>
                          <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${item.side === 'LONG' ? 'bg-emerald-500/10 text-emerald-500' : 'bg-rose-500/10 text-rose-500'}`}>
                            {item.side} {item.leverage}x
                          </span>
                        </div>
                        <div className={`font-black text-sm ${isWin ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-700 dark:text-rose-400'}`}>
                          {isWin ? '+' : '-'}{formatPrice(Math.abs(netPnl))}
                        </div>
                      </div>

                      {/* Entry -> Exit & Close Time */}
                      <div className="grid grid-cols-2 gap-2 text-[11px] p-2 rounded-xl bg-slate-100/80 dark:bg-dark-850">
                        <div>
                          <span className="text-[9px] text-slate-400 block font-bold uppercase">Entry Price</span>
                          <span className="font-bold text-slate-700 dark:text-slate-300">{formatPrice(item.entry_price)}</span>
                        </div>
                        <div>
                          <span className="text-[9px] text-slate-400 block font-bold uppercase">Exit Price</span>
                          <span className="font-bold text-cyan-600 dark:text-cyan-400">{formatPrice(item.exit_price)}</span>
                        </div>
                        {(item.take_profit_1 || item.take_profit_2 || item.stop_loss) && (
                          <div className="col-span-2 flex flex-wrap gap-2.5 pt-1 border-t border-slate-200/60 dark:border-white/5 text-[10px]">
                            {item.take_profit_1 && <span className="text-emerald-600 dark:text-emerald-400 font-bold">TP1: {formatPrice(item.take_profit_1)}</span>}
                            {item.take_profit_2 && <span className="text-emerald-600 dark:text-emerald-400 font-bold">TP2: {formatPrice(item.take_profit_2)}</span>}
                            {item.stop_loss && <span className="text-rose-600 dark:text-rose-400 font-bold">SL: {formatPrice(item.stop_loss)}</span>}
                          </div>
                        )}
                      </div>

                      {/* Fees, Reason & Timestamp */}
                      <div className="flex flex-wrap items-center justify-between gap-1 text-[10px] text-slate-500 dark:text-slate-400 pt-1 border-t border-slate-100 dark:border-white/5">
                        <span className="text-rose-500 font-semibold">Fees: -{formatPrice(totalFees)}</span>
                        <span className="bg-slate-200/60 dark:bg-dark-800 px-2 py-0.5 rounded-full font-medium">
                          {item.exit_reason.replace(/_/g, ' ')}
                        </span>
                        <span className="flex items-center gap-1 font-mono text-indigo-600 dark:text-indigo-400 font-bold">
                          <Timer className="w-3 h-3" />
                          {formatDuration(item.duration_seconds || (item.closed_at - item.opened_at))}
                        </span>
                        <span className="flex items-center gap-1 font-mono text-cyan-600 dark:text-cyan-400">
                          <Zap className="w-3 h-3" />
                          {item.execution_time_ms ? `${item.execution_time_ms}ms` : '620ms'}
                        </span>
                        <span>
                          {new Date(item.closed_at * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Desktop Table View (Screens >= sm) */}
              <div className="hidden sm:block overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-white/10 text-[10px] text-slate-400 uppercase font-bold">
                      <th className="py-2 px-3">Asset</th>
                      <th className="py-2 px-3">Side / Lev</th>
                      <th className="py-2 px-3">Entry</th>
                      <th className="py-2 px-3">Exit</th>
                      <th className="py-2 px-3">TP / SL</th>
                      <th className="py-2 px-3">Gross PnL</th>
                      <th className="py-2 px-3">Fees & TDS</th>
                      <th className="py-2 px-3">Net PnL</th>
                      <th className="py-2 px-3">Holding Time</th>
                      <th className="py-2 px-3">Exec Time</th>
                      <th className="py-2 px-3">Exit Reason</th>
                      <th className="py-2 px-3 text-right">Closed At</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                    {processedHistory.map((item) => {
                      const grossPnl = item.realized_pnl;
                      const netPnl = item.net_realized_pnl !== undefined ? item.net_realized_pnl : grossPnl;
                      const totalFees = (item.entry_fee || 0) + (item.exit_fee || 0) + (item.tds_deducted || 0);
                      const isWin = netPnl >= 0;
                      return (
                        <tr key={item.trade_id} className="hover:bg-slate-100/50 dark:hover:bg-dark-800/40 transition-colors">
                          <td className="py-2.5 px-3 font-bold text-slate-800 dark:text-slate-100">
                            {item.symbol}
                          </td>
                          <td className="py-2.5 px-3">
                            <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${item.side === 'LONG' ? 'bg-emerald-500/10 text-emerald-500' : 'bg-rose-500/10 text-rose-500'}`}>
                              {item.side} {item.leverage}x
                            </span>
                          </td>
                          <td className="py-2.5 px-3 text-slate-600 dark:text-slate-300">
                            {formatPrice(item.entry_price)}
                          </td>
                          <td className="py-2.5 px-3 text-slate-600 dark:text-slate-300">
                            {formatPrice(item.exit_price)}
                          </td>
                          <td className="py-2.5 px-3 text-[10px] whitespace-nowrap">
                            {(item.take_profit_1 || item.take_profit_2 || item.stop_loss) ? (
                              <div className="space-y-0.5">
                                {item.take_profit_1 && <div className="text-emerald-600 dark:text-emerald-400 font-bold">TP1: {formatPrice(item.take_profit_1)}</div>}
                                {item.take_profit_2 && <div className="text-emerald-600 dark:text-emerald-400 font-bold">TP2: {formatPrice(item.take_profit_2)}</div>}
                                {item.stop_loss && <div className="text-rose-600 dark:text-rose-400 font-bold">SL: {formatPrice(item.stop_loss)}</div>}
                              </div>
                            ) : (
                              <span className="text-slate-400">—</span>
                            )}
                          </td>
                          <td className="py-2.5 px-3 font-bold text-slate-700 dark:text-slate-300">
                            {grossPnl >= 0 ? '+' : '-'}{formatPrice(Math.abs(grossPnl))}
                          </td>
                          <td className="py-2.5 px-3 text-rose-500 text-[11px]">
                            -{formatPrice(totalFees)}
                            {item.tds_deducted ? (
                              <span className="text-[9px] text-amber-500 block font-bold">Incl 1% TDS</span>
                            ) : (
                              <span className="text-[9px] text-slate-400 block">{item.exchange_name || 'Binance'}</span>
                            )}
                          </td>
                          <td className={`py-2.5 px-3 font-black ${isWin ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-700 dark:text-rose-400'}`}>
                            {isWin ? '+' : '-'}{formatPrice(Math.abs(netPnl))}
                          </td>
                          <td className="py-2.5 px-3 font-mono text-[11px] text-indigo-600 dark:text-indigo-400 font-bold">
                            {formatDuration(item.duration_seconds || (item.closed_at - item.opened_at))}
                          </td>
                          <td className="py-2.5 px-3 font-mono text-[11px] text-cyan-600 dark:text-cyan-400 font-bold">
                            {item.execution_time_ms ? `${item.execution_time_ms}ms` : '620ms'}
                          </td>
                          <td className="py-2.5 px-3">
                            <span className="text-[10px] text-slate-500 bg-slate-200/50 dark:bg-dark-800 px-2 py-0.5 rounded-full">
                              {item.exit_reason.replace(/_/g, ' ')}
                            </span>
                          </td>
                          <td className="py-2.5 px-3 text-right text-slate-400 text-[10px]">
                            {new Date(item.closed_at * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}

      {/* Tab 3: Interactive Capital Gains/Loss Graph */}
      {activeTab === 'GRAPH' && (
        <CapitalGainsGraph
          history={history}
          positions={positions}
          initialCapital={10000}
        />
      )}

    </GlassCard>
  );
};
