import { useState } from "react";
import { X, CheckCircle2, AlertCircle } from "lucide-react";
import { api } from "../api";
import type { SettingsResponse } from "../types";

interface Props {
  open: boolean;
  settings: SettingsResponse | null;
  onClose: () => void;
  onSaved: (s: SettingsResponse) => void;
}

export function SettingsModal({ open, settings, onClose, onSaved }: Props) {
  const [aiProvider, setAiProvider] = useState(settings?.ai_provider || "auto");
  const [geminiKey, setGeminiKey] = useState("");
  const [openaiUrl, setOpenaiUrl] = useState(settings?.openai_base_url || "");
  const [openaiKey, setOpenaiKey] = useState("");
  const [openaiModel, setOpenaiModel] = useState(settings?.openai_model || "gpt-4o-mini");
  const [pollSec, setPollSec] = useState(settings?.poll_interval_sec || 120);
  const [saving, setSaving] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; msg: string } | null>(null);

  if (!open) return null;

  async function handleSave() {
    setSaving(true);
    setTestResult(null);
    try {
      const updated = await api.saveSettings({
        ai_provider: aiProvider,
        gemini_api_key: geminiKey || undefined,
        openai_base_url: openaiUrl,
        openai_api_key: openaiKey || undefined,
        openai_model: openaiModel,
        poll_interval_sec: Number(pollSec),
      });
      onSaved(updated);
      setGeminiKey("");
      setOpenaiKey("");
      setTestResult({ ok: true, msg: `Saved! Active engine: ${updated.active_engine_label}` });
    } catch (e: unknown) {
      setTestResult({ ok: false, msg: e instanceof Error ? e.message : "Failed to save" });
    } finally {
      setSaving(false);
    }
  }

  async function handleTest() {
    setTestResult(null);
    try {
      const res = await api.testAI();
      setTestResult({
        ok: res.ok,
        msg: res.ok ? `Connected (${res.provider}): ${res.reply}` : `Error: ${res.error}`,
      });
    } catch (e: unknown) {
      setTestResult({ ok: false, msg: e instanceof Error ? e.message : "Test failed" });
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-2xl border border-slate-700 bg-[#0e1422] p-5 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div>
            <h2 className="text-base font-bold text-white">AI & Feed Engine Settings</h2>
            <p className="text-xs text-slate-400">
              Works 100% free without keys via Quant Fact Engine, or upgrade with Gemini 4 / Ollama.
            </p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white cursor-pointer">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-4 space-y-3 text-xs">
          <div>
            <label className="block text-slate-300 font-medium mb-1">Active Provider Mode</label>
            <select
              value={aiProvider}
              onChange={(e) => setAiProvider(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#090d16] px-3 py-2 text-slate-100"
            >
              <option value="auto">Auto (Gemini 4 if key set -&gt; OpenAI/Ollama -&gt; Quant Fact Engine)</option>
              <option value="gemini">Google Gemini 4 Hydrogen</option>
              <option value="openai_compatible">OpenAI-Compatible / Local Ollama</option>
              <option value="quant_only">Deterministic Quant Fact Engine Only (Zero API calls)</option>
            </select>
          </div>

          <div>
            <div className="flex justify-between mb-1">
              <label className="text-slate-300 font-medium">Google Gemini API Key</label>
              <span className="text-slate-400">
                {settings?.gemini_configured ? `Configured (${settings.gemini_key_masked})` : "Not set"}
              </span>
            </div>
            <input
              type="password"
              value={geminiKey}
              onChange={(e) => setGeminiKey(e.target.value)}
              placeholder="Paste AIza... key (free at aistudio.google.com/apikey)"
              className="w-full rounded-lg border border-slate-700 bg-[#090d16] px-3 py-2 text-slate-100"
            />
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div>
              <label className="block text-slate-300 font-medium mb-1">OpenAI / Ollama Base URL</label>
              <input
                value={openaiUrl}
                onChange={(e) => setOpenaiUrl(e.target.value)}
                placeholder="http://localhost:11434/v1"
                className="w-full rounded-lg border border-slate-700 bg-[#090d16] px-3 py-2 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-slate-300 font-medium mb-1">Model Name</label>
              <input
                value={openaiModel}
                onChange={(e) => setOpenaiModel(e.target.value)}
                placeholder="llama3.2 / gpt-4o-mini"
                className="w-full rounded-lg border border-slate-700 bg-[#090d16] px-3 py-2 text-slate-100"
              />
            </div>
          </div>

          <div>
            <label className="block text-slate-300 font-medium mb-1">Background Feed Poll Interval (seconds)</label>
            <input
              type="number"
              min={30}
              value={pollSec}
              onChange={(e) => setPollSec(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-700 bg-[#090d16] px-3 py-2 text-slate-100"
            />
          </div>

          {testResult && (
            <div
              className={`flex items-start gap-2 rounded-lg border p-2.5 ${
                testResult.ok
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-rose-500/40 bg-rose-500/10 text-rose-300"
              }`}
            >
              {testResult.ok ? <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" /> : <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />}
              <span>{testResult.msg}</span>
            </div>
          )}
        </div>

        <div className="mt-5 flex items-center justify-end gap-2 border-t border-slate-800 pt-3">
          <button
            onClick={handleTest}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800 cursor-pointer"
          >
            Test AI Connection
          </button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="rounded-lg bg-emerald-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 cursor-pointer"
          >
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </div>
      </div>
    </div>
  );
}
