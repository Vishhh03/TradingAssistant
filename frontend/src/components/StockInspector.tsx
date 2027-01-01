import { useEffect, useState } from "react";
import { Search, Star, ExternalLink, Zap, TrendingUp, AlertTriangle, Layers } from "lucide-react";
import { api } from "../api";
import type { StockDeepCheckResponse } from "../types";

interface Props {
  initialSymbol: string;
  onToggleWatchlist: (symbol: string, current: boolean) => void;
}

export function StockInspector({ initialSymbol, onToggleWatchlist }: Props) {
  const [query, setQuery] = useState(initialSymbol || "HAL");
  const [suggestions, setSuggestions] = useState<{ symbol: string; company_name: string; sector: string }[]>([]);
  const [data, setData] = useState<StockDeepCheckResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function loadSymbol(sym: string) {
    const clean = sym.trim().toUpperCase();
    if (!clean) return;
    setLoading(true);
    setError("");
    setSuggestions([]);
    try {
      const res = await api.inspectStock(clean, true);
      setData(res);
      setQuery(res.symbol);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to inspect ticker");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (initialSymbol) {
      loadSymbol(initialSymbol);
    }
  }, [initialSymbol]);

  async function handleQueryChange(val: string) {
    setQuery(val);
    if (val.trim().length >= 1) {
      try {
        const res = await api.searchStocks(val);
        setSuggestions(res.results.slice(0, 8));
      } catch {
        setSuggestions([]);
      }
    } else {
      setSuggestions([]);
    }
  }

  const snap = data?.snapshot;

  return (
    <div className="space-y-4">
      {/* Search Box */}
      <div className="relative rounded-xl border border-slate-800 bg-[#101623] p-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadSymbol(query);
          }}
          className="flex flex-wrap items-center gap-2"
        >
          <div className="relative flex-1 min-w-[240px]">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              value={query}
              onChange={(e) => handleQueryChange(e.target.value)}
              placeholder="Enter any NSE/BSE symbol (e.g. HAL, BEL, INDIGO, TCS, RELIANCE, ZOMATO)..."
              className="w-full rounded-lg border border-slate-700 bg-[#0b101b] py-2 pl-9 pr-3 text-sm text-slate-100 placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
            {suggestions.length > 0 && (
              <div className="absolute left-0 right-0 top-11 z-20 rounded-lg border border-slate-700 bg-[#0e1525] shadow-2xl">
                {suggestions.map((s) => (
                  <button
                    key={s.symbol}
                    type="button"
                    onClick={() => loadSymbol(s.symbol)}
                    className="flex w-full items-center justify-between px-3 py-2 text-left text-xs hover:bg-slate-800 cursor-pointer"
                  >
                    <span>
                      <strong className="text-emerald-300">{s.symbol}</strong>{" "}
                      <span className="text-slate-300">{s.company_name}</span>
                    </span>
                    <span className="text-slate-400">{s.sector}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60 transition cursor-pointer"
          >
            {loading ? "Running 360° Check..." : "Run 360° Deep Check"}
          </button>
        </form>
        <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] text-slate-400">
          <span>Quick checks:</span>
          {["HAL", "BEL", "INDIGO", "TRENT", "TCS", "TATAPOWER", "CDSL", "DIXON"].map((sym) => (
            <button
              key={sym}
              onClick={() => loadSymbol(sym)}
              className="rounded border border-slate-800 bg-slate-900 px-2 py-0.5 text-slate-300 hover:border-emerald-500/50 hover:text-emerald-300 cursor-pointer"
            >
              {sym}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-950/20 p-4 text-sm text-rose-300">{error}</div>
      )}

      {loading && !data && (
        <div className="rounded-xl border border-slate-800 bg-[#101623] p-12 text-center text-sm text-slate-400">
          Pulling live OHLCV, VWAP, ATR, financials, company filings, and contextual sector news...
        </div>
      )}

      {data && snap && (
        <div className="space-y-4">
          {/* Top Tear-Sheet Header */}
          <div className="rounded-xl border border-slate-800 bg-[#101623] p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <h2 className="text-xl font-bold text-white">{data.symbol}</h2>
                  <span className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 text-xs text-slate-300">
                    {data.profile.sector} • {data.profile.sub_industry}
                  </span>
                  <button
                    onClick={() => {
                      onToggleWatchlist(data.symbol, data.in_watchlist);
                      setData({ ...data, in_watchlist: !data.in_watchlist });
                    }}
                    className="rounded-md border border-slate-700 bg-slate-900 p-1 text-slate-400 hover:text-amber-400 cursor-pointer"
                  >
                    <Star className={`h-4 w-4 ${data.in_watchlist ? "fill-amber-400 text-amber-400" : ""}`} />
                  </button>
                </div>
                <div className="mt-1 text-sm text-slate-300">{snap.company_name}</div>
                <div className="mt-1 text-xs text-slate-400">
                  Yahoo: {snap.yahoo_symbol} • Data as of: {snap.data_as_of} • Engine: {data.ai_provider}
                </div>
              </div>

              <div className="text-right">
                <div className="tabular-nums text-2xl font-bold text-white">
                  {snap.ltp != null ? `₹${snap.ltp.toLocaleString("en-IN", { maximumFractionDigits: 2 })}` : "Price N/A"}
                  {snap.day_change_pct != null && (
                    <span
                      className={`ml-2 text-base font-semibold ${
                        snap.day_change_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {snap.day_change_pct >= 0 ? "+" : ""}
                      {snap.day_change_pct.toFixed(2)}%
                    </span>
                  )}
                </div>
                <div className="mt-1 tabular-nums text-xs text-slate-400">
                  Sector Index: {data.sector_index_change_pct != null ? `${data.sector_index_change_pct >= 0 ? "+" : ""}${data.sector_index_change_pct.toFixed(2)}%` : "—"} •{" "}
                  Rel Strength: <strong className={((data.relative_strength_pct ?? 0) >= 0 ? "text-emerald-300" : "text-rose-300")}>
                    {data.relative_strength_pct != null ? `${data.relative_strength_pct >= 0 ? "+" : ""}${data.relative_strength_pct.toFixed(2)}%` : "—"}
                  </strong>
                </div>
              </div>
            </div>

            {/* Key Metrics Grid */}
            <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-8 text-xs">
              {[
                { k: "VWAP / Dist", v: snap.vwap ? `₹${snap.vwap} (${snap.vwap_dist_pct ?? 0}%)` : "—" },
                { k: "14D ATR", v: snap.atr_14 ? `₹${snap.atr_14} (${snap.atr_pct ?? 0}%)` : "—" },
                { k: "Today ATR Used", v: snap.day_range_atr_used != null ? `${snap.day_range_atr_used}x` : "—" },
                { k: "RVOL", v: snap.rvol != null ? `${snap.rvol}x` : "—" },
                { k: "5D Pre-Move", v: snap.ret_5d_pre_pct != null ? `${snap.ret_5d_pre_pct >= 0 ? "+" : ""}${snap.ret_5d_pre_pct}%` : "—" },
                { k: "20D / 50D SMA", v: snap.sma_20 ? `₹${snap.sma_20} / ₹${snap.sma_50}` : "—" },
                { k: "ADTV (20D)", v: snap.adtv_cr != null ? `₹${snap.adtv_cr} Cr` : "—" },
                { k: "Mcap / TTM Rev", v: snap.mcap_cr ? `₹${Math.round(snap.mcap_cr).toLocaleString("en-IN")} / ${snap.ttm_revenue_cr ? Math.round(snap.ttm_revenue_cr).toLocaleString("en-IN") : "—"} Cr` : "—" },
              ].map((m) => (
                <div key={m.k} className="rounded-lg border border-slate-800 bg-[#0b101b] p-2.5">
                  <div className="text-[10px] text-slate-400">{m.k}</div>
                  <div className="mt-1 tabular-nums font-semibold text-slate-100 truncate" title={m.v}>{m.v}</div>
                </div>
              ))}
            </div>
          </div>

          {/* Priced-In Diagnostic + Dual Playbook */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-[#101623] p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-100">Priced-In Diagnostic</h3>
                <span className="tabular-nums text-sm font-bold text-amber-300">{data.priced_in.score}/100</span>
              </div>
              <div className="mt-2 h-2 w-full rounded-full bg-slate-800 overflow-hidden">
                <div
                  className={`h-full ${
                    data.priced_in.score < 35
                      ? "bg-emerald-400"
                      : data.priced_in.score < 60
                        ? "bg-amber-400"
                        : "bg-rose-500"
                  }`}
                  style={{ width: `${data.priced_in.score}%` }}
                />
              </div>
              <div className="mt-1.5 text-xs font-medium text-slate-200">{data.priced_in.label}</div>
              <div className="mt-3 space-y-2">
                {data.priced_in.factors.map((f) => (
                  <div key={f.name} className="rounded-lg border border-slate-800/80 bg-[#0b101b] p-2 text-xs">
                    <div className="flex justify-between font-medium text-slate-200">
                      <span>{f.name}</span>
                      <span className="tabular-nums text-amber-300">{f.points}/{f.max_points}</span>
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5">{f.detail}</div>
                  </div>
                ))}
              </div>
            </div>

            {/* AI Factual Synthesis + Intraday/Swing */}
            <div className="lg:col-span-2 space-y-4">
              <div className="rounded-xl border border-slate-800 bg-[#101623] p-4 space-y-3 text-xs">
                <div className="text-sm font-semibold text-white">{data.ai_verdict.headline_verdict}</div>
                <ul className="list-disc pl-4 space-y-1 text-slate-300">
                  {data.ai_verdict.what_happened_facts.map((f, i) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
                <div className="rounded-lg border border-slate-800 bg-[#0b101b] p-3">
                  <div className="font-semibold text-slate-200 mb-1">Contextual Sector, Peers & Input Read</div>
                  <p className="text-slate-300 leading-relaxed">{data.ai_verdict.contextual_sector_read}</p>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="rounded-lg border border-amber-500/20 bg-amber-950/10 p-3">
                    <div className="flex items-center justify-between font-semibold text-amber-300 mb-1">
                      <span className="flex items-center gap-1"><Zap className="h-3.5 w-3.5" /> Intraday ({data.intraday.score}/10)</span>
                      <span>{data.intraday.verdict}</span>
                    </div>
                    <p className="text-slate-300">{data.ai_verdict.intraday_plan}</p>
                  </div>
                  <div className="rounded-lg border border-sky-500/20 bg-sky-950/10 p-3">
                    <div className="flex items-center justify-between font-semibold text-sky-300 mb-1">
                      <span className="flex items-center gap-1"><TrendingUp className="h-3.5 w-3.5" /> Swing ({data.swing.score}/10)</span>
                      <span>{data.swing.verdict}</span>
                    </div>
                    <p className="text-slate-300">{data.ai_verdict.swing_plan}</p>
                  </div>
                </div>
                <div className="rounded-lg border border-rose-500/20 bg-rose-950/10 p-3">
                  <div className="flex items-center gap-1 font-semibold text-rose-300 mb-1">
                    <AlertTriangle className="h-3.5 w-3.5" /> Risks & Invalidation
                  </div>
                  <ul className="list-disc pl-4 space-y-1 text-slate-300">
                    {data.ai_verdict.key_risks_and_invalidation.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              </div>

              {/* Raw Material Sensitivities */}
              {data.raw_material_snapshot.length > 0 && (
                <div className="rounded-xl border border-slate-800 bg-[#101623] p-4">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200 mb-2">
                    <Layers className="h-3.5 w-3.5 text-emerald-400" /> Supply-Chain & Macro Drivers
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {data.raw_material_snapshot.map((rm) => (
                      <div key={rm.name} className="rounded-lg border border-slate-800 bg-[#0b101b] p-2.5 text-xs">
                        <div className="flex items-center justify-between font-medium text-slate-200">
                          <span>{rm.name} ({rm.direction})</span>
                          <span className="tabular-nums text-slate-300">
                            {rm.price != null ? `${rm.price} (${(rm.change_pct ?? 0) >= 0 ? "+" : ""}${(rm.change_pct ?? 0).toFixed(2)}%)` : "—"}
                          </span>
                        </div>
                        <div className="mt-1 text-[11px] text-slate-400">{rm.rationale}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Two-Column News Context: Company Direct vs Sector/Product/Field */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-[#101623] p-4">
              <h3 className="text-sm font-semibold text-slate-100 mb-3">
                Direct Company Filings & News ({data.company_filings_and_news.length + data.contextual_company_news.length})
              </h3>
              <div className="space-y-2 text-xs">
                {data.company_filings_and_news.map((ev, i) => (
                  <div key={`db-${i}`} className="rounded-lg border border-indigo-500/20 bg-[#0b101b] p-2.5">
                    <div className="flex items-center justify-between text-[11px] text-indigo-300">
                      <span>{ev.source_name}</span>
                      <span>{ev.first_seen_at.slice(0, 16).replace("T", " ")}</span>
                    </div>
                    <div className="mt-1 font-medium text-slate-200">{ev.title}</div>
                    {ev.url && (
                      <a href={ev.url} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 text-indigo-300 hover:underline">
                        Open Filing <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                ))}
                {data.contextual_company_news.map((cn, i) => (
                  <a
                    key={`cn-${i}`}
                    href={cn.url}
                    target="_blank"
                    rel="noreferrer"
                    className="block rounded-lg border border-slate-800 bg-[#0b101b] p-2.5 hover:border-slate-700"
                  >
                    <div className="flex justify-between text-[11px] text-slate-400">
                      <span>{cn.source}</span>
                      <span>{cn.published_at.slice(0, 10)}</span>
                    </div>
                    <div className="mt-1 text-slate-200">{cn.title}</div>
                  </a>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#101623] p-4">
              <h3 className="text-sm font-semibold text-slate-100 mb-3">
                Contextual Sector, Product & Field News ({data.profile.sub_industry})
              </h3>
              <div className="space-y-2 text-xs">
                {data.contextual_sector_news.length === 0 ? (
                  <div className="text-slate-400">No recent sector-wide headlines found.</div>
                ) : (
                  data.contextual_sector_news.map((sn, i) => (
                    <a
                      key={i}
                      href={sn.url}
                      target="_blank"
                      rel="noreferrer"
                      className="block rounded-lg border border-slate-800 bg-[#0b101b] p-2.5 hover:border-slate-700"
                    >
                      <div className="flex justify-between text-[11px] text-slate-400">
                        <span>{sn.source}</span>
                        <span>{sn.published_at.slice(0, 10)}</span>
                      </div>
                      <div className="mt-1 text-slate-200">{sn.title}</div>
                    </a>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
