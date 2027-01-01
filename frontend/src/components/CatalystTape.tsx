import { Filter } from "lucide-react";
import type { SignalCard as SignalCardType } from "../types";
import { SignalCard } from "./SignalCard";

interface Props {
  signals: SignalCardType[];
  sectors: string[];
  loading: boolean;
  horizon: string;
  setHorizon: (v: string) => void;
  onlyFresh: boolean;
  setOnlyFresh: (v: boolean) => void;
  watchlistOnly: boolean;
  setWatchlistOnly: (v: boolean) => void;
  sector: string;
  setSector: (v: string) => void;
  sourceType: string;
  setSourceType: (v: string) => void;
  onInspectSymbol: (symbol: string) => void;
  onToggleWatchlist: (symbol: string, current: boolean) => void;
}

export function CatalystTape({
  signals,
  sectors,
  loading,
  horizon,
  setHorizon,
  onlyFresh,
  setOnlyFresh,
  watchlistOnly,
  setWatchlistOnly,
  sector,
  setSector,
  sourceType,
  setSourceType,
  onInspectSymbol,
  onToggleWatchlist,
}: Props) {
  return (
    <div className="space-y-4">
      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#101623] p-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="flex items-center gap-1 text-xs font-medium text-slate-400 mr-1">
            <Filter className="h-3.5 w-3.5" /> Horizon:
          </span>
          {[
            { id: "all", label: "All Signals" },
            { id: "intraday", label: "Actionable Intraday" },
            { id: "swing", label: "High-Conviction Swing" },
          ].map((h) => (
            <button
              key={h.id}
              onClick={() => setHorizon(h.id)}
              className={`rounded-lg px-2.5 py-1 text-xs font-medium transition cursor-pointer ${
                horizon === h.id
                  ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
                  : "bg-slate-900 text-slate-300 border border-slate-800 hover:border-slate-700"
              }`}
            >
              {h.label}
            </button>
          ))}

          <button
            onClick={() => setOnlyFresh(!onlyFresh)}
            className={`rounded-lg px-2.5 py-1 text-xs font-medium transition cursor-pointer ${
              onlyFresh
                ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                : "bg-slate-900 text-slate-300 border border-slate-800 hover:border-slate-700"
            }`}
          >
            Not Priced-In (&lt;45)
          </button>

          <button
            onClick={() => setWatchlistOnly(!watchlistOnly)}
            className={`rounded-lg px-2.5 py-1 text-xs font-medium transition cursor-pointer ${
              watchlistOnly
                ? "bg-sky-500/20 text-sky-300 border border-sky-500/40"
                : "bg-slate-900 text-slate-300 border border-slate-800 hover:border-slate-700"
            }`}
          >
            Watchlist Only
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={sourceType}
            onChange={(e) => setSourceType(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 focus:border-emerald-500 focus:outline-none"
          >
            <option value="ALL">All Sources</option>
            <option value="NSE_FILING">NSE Filings</option>
            <option value="BSE_FILING">BSE Filings</option>
            <option value="PIB_POLICY">PIB Govt Policy</option>
            <option value="NEWS_WIRE">Financial Wires</option>
          </select>

          <select
            value={sector}
            onChange={(e) => setSector(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 focus:border-emerald-500 focus:outline-none"
          >
            <option value="ALL">All Sectors</option>
            {sectors.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Signal List */}
      {loading && signals.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#101623] p-10 text-center text-sm text-slate-400">
          Fetching live NSE/BSE filings, PIB policy updates, financial wires, and quantitative price checks...
        </div>
      ) : signals.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#101623] p-10 text-center text-sm text-slate-400">
          No signals match your current filters. Try relaxing filters or click <strong>Scan Feeds Now</strong>.
        </div>
      ) : (
        <div className="space-y-3">
          {signals.map((card) => (
            <SignalCard
              key={`${card.event.dedup_key}-${card.symbol}`}
              card={card}
              onInspectSymbol={onInspectSymbol}
              onToggleWatchlist={onToggleWatchlist}
            />
          ))}
        </div>
      )}
    </div>
  );
}
