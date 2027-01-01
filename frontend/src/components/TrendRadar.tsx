import { Flame, ArrowRightLeft, Calendar, ExternalLink } from "lucide-react";
import type { TrendRadarResponse } from "../types";

interface Props {
  trends: TrendRadarResponse | null;
  loading: boolean;
  onInspectSymbol: (symbol: string) => void;
}

export function TrendRadar({ trends, loading, onInspectSymbol }: Props) {
  if (loading && !trends) {
    return (
      <div className="rounded-xl border border-slate-800 bg-[#101623] p-10 text-center text-sm text-slate-400">
        Computing 7-day sector catalyst velocity, second-order macro spillovers, and upcoming NSE board meetings...
      </div>
    );
  }

  if (!trends) {
    return null;
  }

  return (
    <div className="space-y-6">
      {/* 1. Sector Velocity Heatmap */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <Flame className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Sector Catalyst Velocity & Momentum (Rolling 7D)
          </h2>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {trends.sector_velocities.map((sec) => {
            const idxChg = sec.index_change_pct ?? 0;
            return (
              <div
                key={sec.sector}
                className="rounded-xl border border-slate-800 bg-[#101623] p-3.5 hover:border-slate-700 transition"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-slate-100">{sec.sector}</div>
                    <div className="text-[11px] text-slate-400">{sec.nse_sector_index}</div>
                  </div>
                  <div className="text-right">
                    <div
                      className={`tabular-nums text-xs font-bold ${
                        idxChg >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {sec.index_change_pct != null ? `${idxChg >= 0 ? "+" : ""}${idxChg.toFixed(2)}%` : "—"}
                    </div>
                    <div className="tabular-nums text-[10px] text-slate-400">Velocity {sec.velocity_score}</div>
                  </div>
                </div>

                <div className="mt-2.5 flex items-center gap-3 text-xs text-slate-300 tabular-nums">
                  <span>
                    <strong className="text-white">{sec.catalyst_count_7d}</strong> filings/news
                  </span>
                  <span>•</span>
                  <span className="text-emerald-300">{sec.positive_count_7d} positive</span>
                </div>

                <div className="mt-2 flex flex-wrap gap-1.5">
                  {sec.top_symbols.map((sym) => (
                    <button
                      key={sym}
                      onClick={() => onInspectSymbol(sym)}
                      className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] font-semibold text-emerald-300 hover:border-emerald-400 cursor-pointer"
                    >
                      {sym}
                    </button>
                  ))}
                </div>
                <div className="mt-2 text-[11px] text-slate-400 truncate">
                  Themes: {sec.recent_themes.join(", ")}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* 2. Second-Order Macro & Policy Spillovers */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <ArrowRightLeft className="h-4 w-4 text-sky-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Second-Order Macro, Raw-Material & PIB Policy Ripples
          </h2>
        </div>
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {trends.second_order_spillovers.map((sp, idx) => (
            <div
              key={`${sp.trigger_name}-${idx}`}
              className="rounded-xl border border-slate-800 bg-[#101623] p-4 space-y-2.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    {sp.trigger_type.replace("_", " ")}
                  </span>
                  <h3 className="text-sm font-semibold text-slate-100">{sp.trigger_name}</h3>
                </div>
                <span
                  className={`rounded-md border px-2 py-0.5 text-[11px] font-semibold ${
                    sp.impact_direction === "TAILWIND"
                      ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                      : "border-rose-500/40 bg-rose-500/15 text-rose-300"
                  }`}
                >
                  {sp.impact_direction}
                </span>
              </div>

              <div className="rounded-lg border border-slate-800/80 bg-[#0b101b] px-3 py-2 text-xs text-slate-200">
                {sp.trigger_move_or_headline}
              </div>

              <p className="text-xs text-slate-300 leading-relaxed">{sp.rationale}</p>

              <div className="flex flex-wrap items-center gap-1.5">
                {sp.affected_symbols.map((a) => (
                  <button
                    key={a.symbol}
                    onClick={() => onInspectSymbol(a.symbol)}
                    title={`${a.company_name} (${a.sector})`}
                    className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs font-semibold text-emerald-300 hover:border-emerald-400 cursor-pointer"
                  >
                    {a.symbol}
                  </button>
                ))}
                {sp.source_url && (
                  <a
                    href={sp.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="ml-auto inline-flex items-center gap-1 text-xs text-sky-300 hover:underline"
                  >
                    PIB/Source <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 3. Upcoming NSE Board Meetings & Corporate Actions */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <Calendar className="h-4 w-4 text-indigo-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Upcoming NSE Board Meetings & Corporate Actions ({trends.upcoming_catalysts.length})
          </h2>
        </div>
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#101623]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#0b101b] text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Symbol</th>
                <th className="px-4 py-2.5">Date</th>
                <th className="px-4 py-2.5">Purpose / Event</th>
                <th className="px-4 py-2.5 text-right">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {trends.upcoming_catalysts.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-slate-400">
                    No upcoming board meetings cached yet — click Scan Feeds Now.
                  </td>
                </tr>
              ) : (
                trends.upcoming_catalysts.map((u, i) => (
                  <tr key={i} className="hover:bg-slate-900/50">
                    <td className="px-4 py-2.5">
                      <button
                        onClick={() => onInspectSymbol(u.symbol)}
                        className="font-bold text-emerald-300 hover:underline cursor-pointer"
                      >
                        {u.symbol}
                      </button>
                    </td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-300">{u.event_date}</td>
                    <td className="px-4 py-2.5 text-slate-200">{u.purpose}</td>
                    <td className="px-4 py-2.5 text-right">
                      {u.source_url && (
                        <a
                          href={u.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-indigo-300 hover:underline"
                        >
                          NSE <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
