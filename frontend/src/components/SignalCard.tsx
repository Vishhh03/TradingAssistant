import { useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileText,
  Star,
  AlertTriangle,
  Zap,
  TrendingUp,
} from "lucide-react";
import type { SignalCard as SignalCardType } from "../types";

interface Props {
  card: SignalCardType;
  onInspectSymbol: (symbol: string) => void;
  onToggleWatchlist: (symbol: string, current: boolean) => void;
}

function sourceBadgeStyle(st: string) {
  if (st === "NSE_FILING") return "bg-indigo-500/15 text-indigo-300 border-indigo-500/30";
  if (st === "BSE_FILING") return "bg-cyan-500/15 text-cyan-300 border-cyan-500/30";
  if (st === "PIB_POLICY") return "bg-amber-500/15 text-amber-300 border-amber-500/30";
  return "bg-slate-800 text-slate-300 border-slate-700";
}

function materialityBadgeStyle(lbl: string) {
  if (lbl === "MASSIVE") return "bg-emerald-500/20 text-emerald-300 border-emerald-500/40";
  if (lbl === "HIGH") return "bg-emerald-500/10 text-emerald-300 border-emerald-500/30";
  if (lbl === "MODERATE") return "bg-sky-500/10 text-sky-300 border-sky-500/30";
  if (lbl === "LOW") return "bg-rose-500/10 text-rose-300 border-rose-500/30";
  return "bg-slate-800 text-slate-300 border-slate-700";
}

function pricedInColor(score: number) {
  if (score < 35) return { bar: "bg-emerald-400", text: "text-emerald-300" };
  if (score < 60) return { bar: "bg-amber-400", text: "text-amber-300" };
  return { bar: "bg-rose-500", text: "text-rose-300" };
}

function biasStyle(bias: string) {
  if (bias === "BULLISH") return "bg-emerald-500/15 text-emerald-300 border-emerald-500/35";
  if (bias === "BEARISH" || bias === "AVOID") return "bg-rose-500/15 text-rose-300 border-rose-500/35";
  return "bg-slate-800 text-slate-300 border-slate-700";
}

function formatAge(iso: string) {
  try {
    const ms = Date.now() - new Date(iso).getTime();
    const mins = Math.max(1, Math.floor(ms / 60000));
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    return `${Math.floor(hrs / 24)}d ago`;
  } catch {
    return "";
  }
}

export function SignalCard({ card, onInspectSymbol, onToggleWatchlist }: Props) {
  const [expanded, setExpanded] = useState(false);
  const { event, snapshot, materiality, priced_in, intraday, swing, ai_verdict } = card;
  const piStyle = pricedInColor(priced_in.score);
  const dayChg = snapshot?.day_change_pct ?? 0;

  return (
    <article className="rounded-xl border border-slate-800/90 bg-[#101623] p-4 hover:border-slate-700 transition">
      {/* Header Row */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={() => onInspectSymbol(card.symbol)}
            className="rounded-lg bg-slate-900 border border-slate-700 px-2.5 py-1 text-sm font-bold tracking-wide text-emerald-300 hover:border-emerald-400 hover:bg-emerald-500/10 transition cursor-pointer"
            title="Open 360° Stock Deep-Check"
          >
            {card.symbol}
          </button>

          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-slate-100">{card.company_name}</span>
              <button
                onClick={() => onToggleWatchlist(card.symbol, card.in_watchlist)}
                className="text-slate-500 hover:text-amber-400 transition cursor-pointer"
                title={card.in_watchlist ? "Remove from Watchlist" : "Add to Watchlist"}
              >
                <Star className={`h-3.5 w-3.5 ${card.in_watchlist ? "fill-amber-400 text-amber-400" : ""}`} />
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
              <span>{card.sector}</span>
              <span>•</span>
              <span>{card.sub_industry}</span>
              <span>•</span>
              <span className="text-slate-300">{formatAge(event.first_seen_at)}</span>
              {event.duplicate_count > 1 && (
                <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                  {event.duplicate_count} sources merged
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Live Price + Source Badges */}
        <div className="flex flex-wrap items-center gap-2.5">
          {snapshot?.ltp != null && (
            <div className="text-right">
              <div className="tabular-nums text-sm font-bold text-slate-100">
                ₹{snapshot.ltp.toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                <span className={`ml-1.5 text-xs font-semibold ${dayChg >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                  {dayChg >= 0 ? "+" : ""}
                  {dayChg.toFixed(2)}%
                </span>
              </div>
              <div className="tabular-nums text-[11px] text-slate-400">
                RVOL {snapshot.rvol != null ? `${snapshot.rvol.toFixed(2)}x` : "—"} • VWAP{" "}
                {snapshot.vwap_dist_pct != null ? `${snapshot.vwap_dist_pct >= 0 ? "+" : ""}${snapshot.vwap_dist_pct.toFixed(2)}%` : "—"}
              </div>
            </div>
          )}

          <span className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${sourceBadgeStyle(event.source_type)}`}>
            {event.source_type.replace("_", " ")}
          </span>
          <div className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 text-xs font-semibold tabular-nums text-slate-200">
            Conv {card.conviction_score}/10
          </div>
        </div>
      </div>

      {/* Headline & AI Synthesis */}
      <div className="mt-3">
        <div className="text-sm font-medium text-slate-100 leading-snug">{event.title}</div>
        <p className="mt-1 text-xs text-slate-300 leading-relaxed">{ai_verdict.headline_verdict}</p>
      </div>

      {/* Quantitative Strip: Materiality | Priced-In | Intraday | Swing */}
      <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
        {/* Materiality */}
        <div className="rounded-lg border border-slate-800 bg-[#0b101b] p-2.5">
          <div className="flex items-center justify-between text-[11px] text-slate-400">
            <span>Materiality</span>
            <span className={`rounded border px-1.5 py-0.2 text-[10px] font-semibold ${materialityBadgeStyle(materiality.label)}`}>
              {materiality.label}
            </span>
          </div>
          <div className="mt-1 text-xs font-medium text-slate-200 tabular-nums">
            {materiality.extracted_value_cr ? `₹${materiality.extracted_value_cr.toLocaleString("en-IN")} Cr` : event.event_category.replace("_", " ")}
            {materiality.pct_of_revenue != null && (
              <span className="ml-1 text-emerald-400">({materiality.pct_of_revenue}% Rev)</span>
            )}
          </div>
        </div>

        {/* Priced-In Meter */}
        <div className="rounded-lg border border-slate-800 bg-[#0b101b] p-2.5">
          <div className="flex items-center justify-between text-[11px] text-slate-400">
            <span>Priced-In Check</span>
            <span className={`tabular-nums text-[11px] font-semibold ${piStyle.text}`}>
              {priced_in.score}/100
            </span>
          </div>
          <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
            <div className={`h-full ${piStyle.bar}`} style={{ width: `${priced_in.score}%` }} />
          </div>
          <div className="mt-1 text-[11px] text-slate-300 truncate">{priced_in.label}</div>
        </div>

        {/* Intraday Playbook */}
        <div className="rounded-lg border border-slate-800 bg-[#0b101b] p-2.5">
          <div className="flex items-center justify-between text-[11px] text-slate-400">
            <span className="flex items-center gap-1"><Zap className="h-3 w-3 text-amber-400" /> Intraday</span>
            <span className="tabular-nums font-semibold text-slate-200">{intraday.score}/10</span>
          </div>
          <div className={`mt-1 inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold ${biasStyle(intraday.bias)}`}>
            {intraday.verdict}
          </div>
        </div>

        {/* Swing Playbook */}
        <div className="rounded-lg border border-slate-800 bg-[#0b101b] p-2.5">
          <div className="flex items-center justify-between text-[11px] text-slate-400">
            <span className="flex items-center gap-1"><TrendingUp className="h-3 w-3 text-sky-400" /> Swing (2–15D)</span>
            <span className="tabular-nums font-semibold text-slate-200">{swing.score}/10</span>
          </div>
          <div className={`mt-1 inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold ${biasStyle(swing.bias)}`}>
            {swing.verdict}
          </div>
        </div>
      </div>

      {/* Footer Actions */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/70 pt-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-3 text-slate-400">
          <span>Engine: <strong className="text-slate-300 font-medium">{card.ai_provider}</strong></span>
          {event.pdf_url && (
            <a
              href={event.pdf_url}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1 text-indigo-300 hover:text-indigo-200"
            >
              <FileText className="h-3.5 w-3.5" /> Official PDF
            </a>
          )}
          {event.url && event.url !== event.pdf_url && (
            <a
              href={event.url}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1 text-slate-300 hover:text-white"
            >
              <ExternalLink className="h-3.5 w-3.5" /> Source Link
            </a>
          )}
        </div>

        <button
          onClick={() => setExpanded(!expanded)}
          className="flex items-center gap-1 rounded-md border border-slate-700/80 bg-slate-900 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-800 transition cursor-pointer"
        >
          {expanded ? (
            <>Hide Factual Breakdown <ChevronUp className="h-3.5 w-3.5" /></>
          ) : (
            <>Factual Breakdown & Levels <ChevronDown className="h-3.5 w-3.5" /></>
          )}
        </button>
      </div>

      {/* Expanded Factual Drill-Down */}
      {expanded && (
        <div className="mt-3 space-y-3 border-t border-slate-800/80 pt-3 text-xs">
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {/* Facts & PDF Excerpt */}
            <div className="rounded-lg border border-slate-800 bg-[#0b101b] p-3">
              <div className="font-semibold text-slate-200 mb-1.5">Verified Facts Extracted</div>
              <ul className="space-y-1 text-slate-300 list-disc pl-4">
                {ai_verdict.what_happened_facts.map((f, i) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
              <div className="mt-2.5 font-semibold text-slate-200">Sector & Input Context</div>
              <p className="mt-1 text-slate-300 leading-relaxed">{ai_verdict.contextual_sector_read}</p>
            </div>

            {/* Priced-In Breakdown */}
            <div className="rounded-lg border border-slate-800 bg-[#0b101b] p-3">
              <div className="font-semibold text-slate-200 mb-1.5">Priced-In Diagnostic ({priced_in.score}/100)</div>
              <p className="text-slate-300 mb-2">{ai_verdict.priced_in_assessment}</p>
              <div className="space-y-1.5">
                {priced_in.factors.map((fac) => (
                  <div key={fac.name} className="rounded bg-slate-900/90 px-2 py-1.5">
                    <div className="flex justify-between font-medium text-slate-200">
                      <span>{fac.name}</span>
                      <span className="tabular-nums text-amber-300">{fac.points}/{fac.max_points} pts</span>
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5">{fac.detail}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Intraday vs Swing Playbooks + Risks */}
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
            <div className="rounded-lg border border-slate-800 bg-[#0b101b] p-3">
              <div className="font-semibold text-amber-300 mb-1">Intraday Plan</div>
              <p className="text-slate-300 leading-relaxed">{ai_verdict.intraday_plan}</p>
              {intraday.key_levels.vwap != null && (
                <div className="mt-2 tabular-nums text-[11px] text-slate-400">
                  VWAP: ₹{intraday.key_levels.vwap} • 1x ATR Range: ₹{intraday.key_levels.atr_lower_1x} – ₹{intraday.key_levels.atr_upper_1x}
                </div>
              )}
            </div>

            <div className="rounded-lg border border-slate-800 bg-[#0b101b] p-3">
              <div className="font-semibold text-sky-300 mb-1">Swing Plan (2–15 Days)</div>
              <p className="text-slate-300 leading-relaxed">{ai_verdict.swing_plan}</p>
              {swing.key_levels.sma_20 != null && (
                <div className="mt-2 tabular-nums text-[11px] text-slate-400">
                  20D SMA: ₹{swing.key_levels.sma_20} • 50D SMA: ₹{swing.key_levels.sma_50} • 2x ATR Stop Ref: ₹{swing.key_levels.invalidation_2atr}
                </div>
              )}
            </div>

            <div className="rounded-lg border border-rose-500/20 bg-rose-950/10 p-3">
              <div className="flex items-center gap-1 font-semibold text-rose-300 mb-1">
                <AlertTriangle className="h-3.5 w-3.5" /> Key Risks & Invalidation
              </div>
              <ul className="space-y-1 text-slate-300 list-disc pl-4">
                {ai_verdict.key_risks_and_invalidation.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </article>
  );
}
