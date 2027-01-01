import { RefreshCw, Settings, Activity, Clock } from "lucide-react";
import type { MarketPulseResponse, SettingsResponse } from "../types";

interface Props {
  pulse: MarketPulseResponse | null;
  settings: SettingsResponse | null;
  scanning: boolean;
  onScanNow: () => void;
  onOpenSettings: () => void;
  onRefreshPulse: () => void;
}

export function MarketPulseBar({
  pulse,
  settings,
  scanning,
  onScanNow,
  onOpenSettings,
  onRefreshPulse,
}: Props) {
  const session = pulse?.session;
  const items = [...(pulse?.indices ?? []), ...(pulse?.macros ?? [])];

  const sessionColor =
    session?.state === "LIVE_MARKET"
      ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
      : session?.state === "PRE_OPEN"
        ? "bg-amber-500/15 text-amber-300 border-amber-500/40"
        : "bg-slate-800/80 text-slate-300 border-slate-700";

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-[#0b101b]/95 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        {/* Brand + IST Market Session */}
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400">
              <Activity className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-100">
                ArthaPulse <span className="text-emerald-400 font-semibold">NSE/BSE</span>
              </div>
              <div className="text-[11px] text-slate-400">Factual Catalyst & Priced-In Terminal</div>
            </div>
          </div>

          {session && (
            <div
              title={session.note}
              className={`hidden sm:flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${sessionColor}`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  session.state === "LIVE_MARKET"
                    ? "bg-emerald-400 animate-pulse"
                    : session.state === "PRE_OPEN"
                      ? "bg-amber-400 animate-pulse"
                      : "bg-slate-400"
                }`}
              />
              <span>{session.state.replace("_", " ")}</span>
              <span className="text-slate-400">•</span>
              <Clock className="h-3 w-3 opacity-75" />
              <span className="tabular-nums">{session.ist_time}</span>
            </div>
          )}
        </div>

        {/* Actions */}
        <div className="flex items-center gap-2">
          <button
            onClick={onRefreshPulse}
            className="rounded-lg border border-slate-700/80 bg-slate-900/80 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white transition"
            title="Refresh live index & macro quotes"
          >
            Refresh Quotes
          </button>
          <button
            onClick={onScanNow}
            disabled={scanning}
            className="flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60 transition cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${scanning ? "animate-spin" : ""}`} />
            {scanning ? "Scanning Feeds..." : "Scan Feeds Now"}
          </button>
          <button
            onClick={onOpenSettings}
            className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200 hover:border-slate-500 transition cursor-pointer"
          >
            <Settings className="h-3.5 w-3.5 text-slate-400" />
            <span className="hidden md:inline">{settings?.active_engine_label || "AI Settings"}</span>
          </button>
        </div>
      </div>

      {/* Ticker Strip */}
      <div className="border-t border-slate-800/70 bg-[#080c14]">
        <div className="mx-auto flex max-w-[1600px] items-center gap-4 overflow-x-auto px-4 py-1.5 text-xs">
          {items.length === 0 ? (
            <span className="text-slate-500">Loading Nifty 50, Bank Nifty, India VIX, Brent & USD/INR...</span>
          ) : (
            items.map((it) => {
              const chg = it.change_pct ?? 0;
              const isPos = chg > 0;
              const isNeg = chg < 0;
              const chgColor =
                it.key === "INDIAVIX"
                  ? isPos
                    ? "text-amber-400"
                    : "text-emerald-400"
                  : isPos
                    ? "text-emerald-400"
                    : isNeg
                      ? "text-rose-400"
                      : "text-slate-400";
              return (
                <div key={it.key} className="flex shrink-0 items-center gap-2 border-r border-slate-800/80 pr-4 last:border-none">
                  <span className="text-[11px] font-medium text-slate-400">{it.label}</span>
                  <span className="tabular-nums font-semibold text-slate-100">
                    {it.price !== null ? it.price.toLocaleString("en-IN", { maximumFractionDigits: 2 }) : "—"}
                  </span>
                  <span className={`tabular-nums text-[11px] font-medium ${chgColor}`}>
                    {it.change_pct !== null ? `${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%` : ""}
                  </span>
                </div>
              );
            })
          )}
        </div>
      </div>
    </header>
  );
}
