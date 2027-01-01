import { useCallback, useEffect, useState } from "react";
import { Radio, Search, Compass, Star, Plus, Trash2 } from "lucide-react";
import { api } from "./api";
import type {
  MarketPulseResponse,
  SettingsResponse,
  SignalCard,
  TrendRadarResponse,
  WatchlistItem,
} from "./types";
import { MarketPulseBar } from "./components/MarketPulseBar";
import { CatalystTape } from "./components/CatalystTape";
import { StockInspector } from "./components/StockInspector";
import { TrendRadar } from "./components/TrendRadar";
import { SettingsModal } from "./components/SettingsModal";

type TabId = "tape" | "inspector" | "trends";

export default function App() {
  const [tab, setTab] = useState<TabId>("tape");
  const [inspectTarget, setInspectTarget] = useState("HAL");

  const [pulse, setPulse] = useState<MarketPulseResponse | null>(null);
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [signals, setSignals] = useState<SignalCard[]>([]);
  const [sectors, setSectors] = useState<string[]>([]);
  const [trends, setTrends] = useState<TrendRadarResponse | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);

  const [horizon, setHorizon] = useState("all");
  const [onlyFresh, setOnlyFresh] = useState(false);
  const [watchlistOnly, setWatchlistOnly] = useState(false);
  const [sector, setSector] = useState("ALL");
  const [sourceType, setSourceType] = useState("ALL");

  const [loadingSignals, setLoadingSignals] = useState(true);
  const [loadingTrends, setLoadingTrends] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [scanBanner, setScanBanner] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [newWatchSym, setNewWatchSym] = useState("");

  const loadSignals = useCallback(async () => {
    setLoadingSignals(true);
    try {
      const res = await api.getSignals({
        horizon,
        only_fresh: onlyFresh,
        watchlist_only: watchlistOnly,
        sector,
        source_type: sourceType,
      });
      setSignals(res.signals);
      setSectors(res.sectors);
    } catch {
      // ignore transient errors
    } finally {
      setLoadingSignals(false);
    }
  }, [horizon, onlyFresh, watchlistOnly, sector, sourceType]);

  const loadWatchlist = useCallback(async () => {
    try {
      const wl = await api.getWatchlist();
      setWatchlist(wl);
    } catch {
      // ignore
    }
  }, []);

  const loadPulse = useCallback(async (force = false) => {
    try {
      const p = await api.getPulse(force);
      setPulse(p);
    } catch {
      // ignore
    }
  }, []);

  const loadTrends = useCallback(async () => {
    setLoadingTrends(true);
    try {
      const t = await api.getTrends();
      setTrends(t);
    } catch {
      // ignore
    } finally {
      setLoadingTrends(false);
    }
  }, []);

  useEffect(() => {
    loadPulse(false);
    api.getSettings().then(setSettings).catch(() => {});
    loadWatchlist();
    const timer = setInterval(() => {
      loadPulse(false);
      loadSignals();
    }, 60000);
    return () => clearInterval(timer);
  }, [loadPulse, loadWatchlist, loadSignals]);

  useEffect(() => {
    loadSignals();
  }, [loadSignals]);

  useEffect(() => {
    if (tab === "trends" && !trends) {
      loadTrends();
    }
  }, [tab, trends, loadTrends]);

  async function handleScanNow() {
    setScanning(true);
    setScanBanner("");
    try {
      const res = await api.triggerScan();
      await Promise.all([loadSignals(), loadPulse(true), loadWatchlist()]);
      if (tab === "trends") {
        await loadTrends();
      }
      setScanBanner(
        `Scan complete: ${res.raw_fetched ?? 0} raw items -> ${res.deduped_count ?? 0} unique -> ${res.last_signals_built ?? 0} new/updated signals.`
      );
    } catch (e: unknown) {
      setScanBanner(e instanceof Error ? e.message : "Scan failed");
    } finally {
      setScanning(false);
    }
  }

  function handleInspectSymbol(sym: string) {
    setInspectTarget(sym.toUpperCase());
    setTab("inspector");
  }

  async function handleToggleWatchlist(sym: string, currentlyIn: boolean) {
    if (currentlyIn) {
      await api.removeWatchlist(sym);
    } else {
      await api.addWatchlist(sym);
    }
    await Promise.all([loadWatchlist(), loadSignals()]);
  }

  async function handleAddWatchlist(e: React.FormEvent) {
    e.preventDefault();
    if (!newWatchSym.trim()) return;
    await api.addWatchlist(newWatchSym.trim().toUpperCase());
    setNewWatchSym("");
    await loadWatchlist();
  }

  return (
    <div className="min-h-screen bg-[#090d16] text-slate-100">
      <MarketPulseBar
        pulse={pulse}
        settings={settings}
        scanning={scanning}
        onScanNow={handleScanNow}
        onOpenSettings={() => setSettingsOpen(true)}
        onRefreshPulse={() => loadPulse(true)}
      />

      <div className="mx-auto max-w-[1600px] px-4 py-4">
        {scanBanner && (
          <div className="mb-3 flex items-center justify-between rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
            <span>{scanBanner}</span>
            <button onClick={() => setScanBanner("")} className="text-emerald-300 hover:text-white cursor-pointer">
              Dismiss
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_290px]">
          {/* Main Workspace */}
          <main className="min-w-0 space-y-4">
            {/* Navigation Tabs */}
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-3">
              <button
                onClick={() => setTab("tape")}
                className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition cursor-pointer ${
                  tab === "tape"
                    ? "bg-emerald-500 text-slate-950"
                    : "bg-[#101623] text-slate-300 border border-slate-800 hover:border-slate-700"
                }`}
              >
                <Radio className="h-3.5 w-3.5" />
                Live Catalyst Tape ({signals.length})
              </button>

              <button
                onClick={() => setTab("inspector")}
                className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition cursor-pointer ${
                  tab === "inspector"
                    ? "bg-emerald-500 text-slate-950"
                    : "bg-[#101623] text-slate-300 border border-slate-800 hover:border-slate-700"
                }`}
              >
                <Search className="h-3.5 w-3.5" />
                360° Stock Deep-Check
              </button>

              <button
                onClick={() => setTab("trends")}
                className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition cursor-pointer ${
                  tab === "trends"
                    ? "bg-emerald-500 text-slate-950"
                    : "bg-[#101623] text-slate-300 border border-slate-800 hover:border-slate-700"
                }`}
              >
                <Compass className="h-3.5 w-3.5" />
                Upcoming Trends & Macro Ripples
              </button>
            </div>

            {tab === "tape" && (
              <CatalystTape
                signals={signals}
                sectors={sectors}
                loading={loadingSignals}
                horizon={horizon}
                setHorizon={setHorizon}
                onlyFresh={onlyFresh}
                setOnlyFresh={setOnlyFresh}
                watchlistOnly={watchlistOnly}
                setWatchlistOnly={setWatchlistOnly}
                sector={sector}
                setSector={setSector}
                sourceType={sourceType}
                setSourceType={setSourceType}
                onInspectSymbol={handleInspectSymbol}
                onToggleWatchlist={handleToggleWatchlist}
              />
            )}

            {tab === "inspector" && (
              <StockInspector
                initialSymbol={inspectTarget}
                onToggleWatchlist={handleToggleWatchlist}
              />
            )}

            {tab === "trends" && (
              <TrendRadar
                trends={trends}
                loading={loadingTrends}
                onInspectSymbol={handleInspectSymbol}
              />
            )}
          </main>

          {/* Right Watchlist Sidebar */}
          <aside className="h-fit rounded-xl border border-slate-800 bg-[#101623] p-3.5 xl:sticky xl:top-28">
            <div className="flex items-center justify-between mb-2.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-100">
                <Star className="h-3.5 w-3.5 text-amber-400 fill-amber-400" />
                Personal Watchlist
              </div>
              <span className="text-[11px] text-slate-400">{watchlist.length} stocks</span>
            </div>

            <form onSubmit={handleAddWatchlist} className="flex gap-1.5 mb-3">
              <input
                value={newWatchSym}
                onChange={(e) => setNewWatchSym(e.target.value)}
                placeholder="Add NSE symbol..."
                className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-[#0b101b] px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
              />
              <button
                type="submit"
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-emerald-300 hover:bg-slate-800 cursor-pointer"
                title="Add to watchlist"
              >
                <Plus className="h-3.5 w-3.5" />
              </button>
            </form>

            <div className="space-y-1.5">
              {watchlist.map((w) => {
                const chg = w.day_change_pct ?? 0;
                return (
                  <div
                    key={w.symbol}
                    className="group flex items-center justify-between rounded-lg border border-slate-800/80 bg-[#0b101b] px-2.5 py-2 hover:border-slate-700"
                  >
                    <button
                      onClick={() => handleInspectSymbol(w.symbol)}
                      className="min-w-0 flex-1 text-left cursor-pointer"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-emerald-300">{w.symbol}</span>
                        <span className="tabular-nums text-xs font-semibold text-slate-100">
                          {w.ltp != null ? `₹${w.ltp.toLocaleString("en-IN", { maximumFractionDigits: 1 })}` : "—"}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-[10px] text-slate-400 mt-0.5">
                        <span className="truncate pr-2">{w.sector}</span>
                        <span className={`tabular-nums font-medium ${chg >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                          {w.day_change_pct != null ? `${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%` : ""}
                        </span>
                      </div>
                    </button>
                    <button
                      onClick={() => handleToggleWatchlist(w.symbol, true)}
                      className="ml-2 opacity-40 group-hover:opacity-100 text-slate-400 hover:text-rose-400 cursor-pointer"
                      title="Remove"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                );
              })}
            </div>
          </aside>
        </div>
      </div>

      <SettingsModal
        open={settingsOpen}
        settings={settings}
        onClose={() => setSettingsOpen(false)}
        onSaved={(s) => setSettings(s)}
      />
    </div>
  );
}
