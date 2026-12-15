"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  Download,
  Film,
  HardDrive,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
  Sliders,
  Square,
  Wrench,
} from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8718";

type Variant = {
  slug: string;
  official_name: string;
  short_name: string;
  model_name: string;
  generation_code: string;
  power_ps?: number;
  displacement_cc?: number;
  available_transmissions?: string[];
  production_start_yr?: number;
};

type Job = {
  job_id: string;
  episode_number: number;
  title: string;
  variant_slug: string;
  model_year: number;
  transmission_variant: string;
  target_duration_minutes: number;
  narrator_voice: string;
  target_resolution: string;
  state: string;
  progress_pct: number;
  retry_count: number;
  api_calls_used: number;
  api_spend_gbp: number;
  output_dir?: string;
  error_message?: string;
  created_at: string;
  updated_at: string;
  approved_at?: string;
  exported_at?: string;
};

type TabKey = "progress" | "sources" | "facts" | "storyboard" | "qa" | "exports";

const PIPELINE_STATES = [
  "QUEUED",
  "DISCOVERING_SOURCES",
  "DOWNLOADING_ASSETS",
  "VERIFYING_ASSETS",
  "EXTRACTING_FACTS",
  "VALIDATING_FACTS",
  "WRITING_SCRIPT",
  "VERIFYING_SCRIPT",
  "BUILDING_STORYBOARD",
  "GENERATING_NARRATION",
  "GENERATING_GRAPHICS",
  "RENDERING_SCENES",
  "ASSEMBLING_MASTER",
  "RUNNING_QA",
  "READY_FOR_REVIEW",
  "APPROVED",
  "EXPORTED",
];

export default function StudioDashboard() {
  const [variants, setVariants] = useState<Variant[]>([]);
  const [health, setHealth] = useState<any>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string>("");
  const [jobDetail, setJobDetail] = useState<any>(null);
  const [sources, setSources] = useState<any[]>([]);
  const [facts, setFacts] = useState<any[]>([]);
  const [assets, setAssets] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState<TabKey>("progress");

  // Production configuration state
  const [variantSlug, setVariantSlug] = useState("982-718-cayman-gt4");
  const [modelYear, setModelYear] = useState(2019);
  const [transmission, setTransmission] = useState("manual_6");
  const [durationMin, setDurationMin] = useState(20);
  const [narrator, setNarrator] = useState("bm_daniel");
  const [resolution, setResolution] = useState("4k");
  const [includePdk, setIncludePdk] = useState(true);
  const [advancedEditMode, setAdvancedEditMode] = useState(false);
  const [editingSceneId, setEditingSceneId] = useState<string | null>(null);
  const [editingNarration, setEditingNarration] = useState("");
  const [busy, setBusy] = useState(false);

  const selectedVariant = useMemo(
    () => variants.find((v) => v.slug === variantSlug),
    [variants, variantSlug]
  );

  const fetchOverview = useCallback(async () => {
    try {
      const [hRes, mRes, jRes] = await Promise.all([
        fetch(`${API_BASE}/api/health`),
        fetch(`${API_BASE}/api/models`),
        fetch(`${API_BASE}/api/jobs`),
      ]);
      if (hRes.ok) setHealth(await hRes.json());
      if (mRes.ok) {
        const md = await mRes.json();
        setVariants(md.variants || []);
      }
      if (jRes.ok) {
        const jd = await jRes.json();
        const jlist: Job[] = jd.jobs || [];
        setJobs(jlist);
        if (!selectedJobId && jlist.length > 0) {
          setSelectedJobId(jlist[0].job_id);
        }
      }
    } catch {
      // Backend starting or unreachable
    }
  }, [selectedJobId]);

  const fetchModelArchive = useCallback(async (slug: string) => {
    try {
      const [sRes, fRes, aRes] = await Promise.all([
        fetch(`${API_BASE}/api/sources/${slug}`),
        fetch(`${API_BASE}/api/facts/${slug}`),
        fetch(`${API_BASE}/api/assets/${slug}`),
      ]);
      if (sRes.ok) setSources((await sRes.json()).sources || []);
      if (fRes.ok) setFacts((await fRes.json()).facts || []);
      if (aRes.ok) setAssets((await aRes.json()).assets || []);
    } catch {
      // Ignore
    }
  }, []);

  const fetchJobDetail = useCallback(async (jid: string) => {
    if (!jid) return;
    try {
      const r = await fetch(`${API_BASE}/api/jobs/${jid}`);
      if (r.ok) {
        setJobDetail(await r.json());
      }
    } catch {
      // Ignore
    }
  }, []);

  useEffect(() => {
    fetchOverview();
    const timer = setInterval(() => {
      fetchOverview();
      if (selectedJobId) fetchJobDetail(selectedJobId);
    }, 2500);
    return () => clearInterval(timer);
  }, [fetchOverview, fetchJobDetail, selectedJobId]);

  useEffect(() => {
    fetchModelArchive(variantSlug);
  }, [variantSlug, fetchModelArchive]);

  useEffect(() => {
    if (selectedJobId) fetchJobDetail(selectedJobId);
  }, [selectedJobId, fetchJobDetail]);

  const handleVariantChange = (slug: string) => {
    setVariantSlug(slug);
    const v = variants.find((x) => x.slug === slug);
    if (v?.production_start_yr) setModelYear(v.production_start_yr);
    if (v?.available_transmissions?.length) setTransmission(v.available_transmissions[0]);
  };

  const handleGenerate = async () => {
    setBusy(true);
    try {
      const r = await fetch(`${API_BASE}/api/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          variant_slug: variantSlug,
          model_year: modelYear,
          transmission_variant: transmission,
          target_duration_minutes: durationMin,
          narrator_voice: narrator,
          target_resolution: resolution,
          include_pdk_chapter: includePdk,
          episode_number: jobs.length + 1,
        }),
      });
      if (r.ok) {
        const d = await r.json();
        setSelectedJobId(d.job.job_id);
        setActiveTab("progress");
        await fetchOverview();
      }
    } finally {
      setBusy(false);
    }
  };

  const jobAction = async (action: "pause" | "resume" | "cancel" | "retry" | "approve" | "export") => {
    if (!selectedJobId) return;
    await fetch(`${API_BASE}/api/jobs/${selectedJobId}/${action}`, { method: "POST" });
    await fetchJobDetail(selectedJobId);
    await fetchOverview();
  };

  const saveSceneEdit = async (sceneId: string) => {
    if (!selectedJobId) return;
    await fetch(`${API_BASE}/api/jobs/${selectedJobId}/scenes/${sceneId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ narration: editingNarration }),
    });
    setEditingSceneId(null);
    await fetchJobDetail(selectedJobId);
  };

  const activeJob: Job | undefined = jobDetail?.job || jobs.find((j) => j.job_id === selectedJobId);
  const estRenderMinutes = useMemo(() => {
    const mult = resolution === "4k" ? 2.1 : resolution === "1080p" ? 0.7 : 0.4;
    return Math.max(1, Math.round(durationMin * mult));
  }, [durationMin, resolution]);

  return (
    <div className="min-h-screen bg-[#0C0C0E] text-[#F5F5F7]">
      {/* Top Studio Header */}
      <header className="border-b border-white/10 bg-[#111114]/90 backdrop-blur sticky top-0 z-20">
        <div className="max-w-[1440px] mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3.5">
            <div className="w-9 h-9 rounded-lg bg-[#18181B] border border-white/15 flex flex-col items-center justify-center">
              <span className="text-xs font-semibold tracking-wider">GT</span>
              <span className="w-5 h-[2px] bg-[#C8102E] rounded-full mt-0.5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-sm font-semibold tracking-tight uppercase">GT Intel Studio</h1>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#C8102E]/15 text-[#E3263C] border border-[#C8102E]/30">
                  FACTORY ARCHIVE
                </span>
              </div>
              <p className="text-[11px] text-[#A1A1A6]">
                Autonomous Engineering Documentary Platform · Independent Archive (Not Official Porsche AG)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-6 text-xs font-mono tabular-nums text-[#A1A1A6]">
            <div className="flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-[#C8102E]" />
              <span>ENC: {health?.hardware?.selected_h264_encoder || "libx264"}</span>
            </div>
            <div className="flex items-center gap-1.5">
              <HardDrive className="w-3.5 h-3.5 text-[#A1A1A6]" />
              <span>
                STORAGE: {health?.storage?.total_studio_gb ?? "0.0"} / {health?.storage?.max_disk_usage_gb ?? 40} GB
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-[#2EA05A]">
              <span>COST: £{(activeJob?.api_spend_gbp ?? 0).toFixed(2)}</span>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-[1440px] mx-auto px-6 py-6 grid grid-cols-12 gap-6">
        {/* Left Column: Configuration + Render Queue */}
        <aside className="col-span-12 lg:col-span-4 space-y-6">
          <section className="editorial-panel rounded-xl p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <div className="flex items-center gap-2">
                <Sliders className="w-4 h-4 text-[#C8102E]" />
                <h2 className="text-xs font-mono uppercase tracking-wider text-[#F5F5F7]">
                  Documentary Specification
                </h2>
              </div>
              <span className="text-[11px] font-mono text-[#A1A1A6]">£0.00 Local Mode</span>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="block text-[#A1A1A6] mb-1">Porsche GT Model</label>
                <select
                  aria-label="Porsche GT Model"
                  value={variantSlug}
                  onChange={(e) => handleVariantChange(e.target.value)}
                  className="w-full bg-[#18181B] border border-white/15 rounded-lg px-3 py-2 text-[#F5F5F7]"
                >
                  {variants.map((v) => (
                    <option key={v.slug} value={v.slug}>
                      {v.official_name} ({v.power_ps ?? "?"} PS)
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[#A1A1A6] mb-1">Model Year</label>
                  <input
                    aria-label="Model Year"
                    type="number"
                    value={modelYear}
                    onChange={(e) => setModelYear(Number(e.target.value))}
                    className="w-full bg-[#18181B] border border-white/15 rounded-lg px-3 py-2 font-mono tabular-nums"
                  />
                </div>
                <div>
                  <label className="block text-[#A1A1A6] mb-1">Transmission</label>
                  <select
                    aria-label="Transmission"
                    value={transmission}
                    onChange={(e) => setTransmission(e.target.value)}
                    className="w-full bg-[#18181B] border border-white/15 rounded-lg px-3 py-2 font-mono"
                  >
                    {(selectedVariant?.available_transmissions || ["manual_6", "pdk_7"]).map((t) => (
                      <option key={t} value={t}>
                        {t === "manual_6" ? "6-Speed Manual" : "7-Speed PDK"}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[#A1A1A6] mb-1">Duration (min)</label>
                  <input
                    aria-label="Duration"
                    type="number"
                    min={2}
                    max={45}
                    value={durationMin}
                    onChange={(e) => setDurationMin(Number(e.target.value))}
                    className="w-full bg-[#18181B] border border-white/15 rounded-lg px-3 py-2 font-mono tabular-nums"
                  />
                </div>
                <div>
                  <label className="block text-[#A1A1A6] mb-1">Master Resolution</label>
                  <select
                    aria-label="Resolution"
                    value={resolution}
                    onChange={(e) => setResolution(e.target.value)}
                    className="w-full bg-[#18181B] border border-white/15 rounded-lg px-3 py-2 font-mono"
                  >
                    <option value="4k">3840×2160 (4K UHD · 25 fps)</option>
                    <option value="1080p">1920×1080 (Full HD · 25 fps)</option>
                    <option value="720p">1280×720 (Preview · 25 fps)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-[#A1A1A6] mb-1">British English Narrator (Kokoro Local)</label>
                <select
                  aria-label="Narrator"
                  value={narrator}
                  onChange={(e) => setNarrator(e.target.value)}
                  className="w-full bg-[#18181B] border border-white/15 rounded-lg px-3 py-2"
                >
                  <option value="bm_daniel">Daniel — British Engineering Documentary</option>
                  <option value="bm_george">George — Measured Archival Authority</option>
                  <option value="bm_lewis">Lewis — Crisp Technical Presenter</option>
                  <option value="bf_emma">Emma — Studio Narrator (UK)</option>
                </select>
              </div>

              <label className="flex items-center gap-2 pt-1 text-[#A1A1A6] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includePdk}
                  onChange={(e) => setIncludePdk(e.target.checked)}
                  className="accent-[#C8102E]"
                />
                <span>Include separately dated 2020 PDK evolution chapter</span>
              </label>

              <div className="bg-[#18181B] rounded-lg p-3 border border-white/10 flex items-center justify-between font-mono text-[11px] tabular-nums">
                <span className="text-[#A1A1A6]">ESTIMATED RENDER TIME</span>
                <span>~{estRenderMinutes} min · £0.00</span>
              </div>

              <button
                onClick={handleGenerate}
                disabled={busy}
                className="w-full py-3 rounded-lg bg-[#C8102E] hover:bg-[#E3263C] transition text-white font-semibold tracking-wide text-xs uppercase flex items-center justify-center gap-2 cursor-pointer"
              >
                <Film className="w-4 h-4" />
                {busy ? "Initialising Pipeline..." : "GENERATE DOCUMENTARY"}
              </button>
            </div>
          </section>

          {/* Render Queue & Completed Documentaries */}
          <section className="editorial-panel rounded-xl p-5 space-y-3">
            <h2 className="text-xs font-mono uppercase tracking-wider text-[#A1A1A6]">
              Production Queue & Archive ({jobs.length})
            </h2>
            <div className="space-y-2 max-h-[360px] overflow-y-auto pr-1">
              {jobs.length === 0 && (
                <p className="text-xs text-[#6E6E73] py-4">
                  No production runs queued yet. Select a GT model and press Generate Documentary.
                </p>
              )}
              {jobs.map((j) => (
                <button
                  key={j.job_id}
                  onClick={() => setSelectedJobId(j.job_id)}
                  className={`w-full text-left p-3 rounded-lg border transition cursor-pointer ${
                    j.job_id === selectedJobId
                      ? "bg-[#18181B] border-[#C8102E]/70"
                      : "bg-[#141418] border-white/10 hover:border-white/25"
                  }`}
                >
                  <div className="flex items-center justify-between text-[11px] font-mono">
                    <span className="text-[#A1A1A6]">EP {String(j.episode_number).padStart(3, "0")} · {j.variant_slug}</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] ${
                        j.state === "FAILED"
                          ? "bg-[#C8102E]/20 text-[#E3263C]"
                          : ["READY_FOR_REVIEW", "APPROVED", "EXPORTED"].includes(j.state)
                          ? "bg-[#2EA05A]/20 text-[#2EA05A]"
                          : "bg-white/10 text-[#F5F5F7]"
                      }`}
                    >
                      {j.state}
                    </span>
                  </div>
                  <div className="text-xs font-medium mt-1 truncate">{j.title}</div>
                  <div className="w-full h-1 bg-white/10 rounded-full mt-2 overflow-hidden">
                    <div
                      className="h-full bg-[#C8102E] transition-all"
                      style={{ width: `${Math.min(100, j.progress_pct)}%` }}
                    />
                  </div>
                </button>
              ))}
            </div>
          </section>
        </aside>

        {/* Right Column: Active Production Workspace */}
        <section className="col-span-12 lg:col-span-8 space-y-5">
          {/* Job Controls & Telemetry Header */}
          <div className="editorial-panel rounded-xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="text-[11px] font-mono text-[#A1A1A6] uppercase">
                  {activeJob ? `${activeJob.job_id} · ${activeJob.target_resolution.toUpperCase()} · ${activeJob.narrator_voice}` : "Archive Browser"}
                </div>
                <h2 className="text-lg font-semibold mt-0.5">
                  {activeJob ? activeJob.title : selectedVariant?.official_name || "GT Intel Studio"}
                </h2>
              </div>

              {activeJob && (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <button onClick={() => jobAction("pause")} className="px-3 py-1.5 rounded bg-[#18181B] border border-white/15 hover:border-white/30 flex items-center gap-1.5 cursor-pointer">
                    <Pause className="w-3.5 h-3.5" /> Pause
                  </button>
                  <button onClick={() => jobAction("resume")} className="px-3 py-1.5 rounded bg-[#18181B] border border-white/15 hover:border-white/30 flex items-center gap-1.5 cursor-pointer">
                    <Play className="w-3.5 h-3.5" /> Resume
                  </button>
                  <button onClick={() => jobAction("retry")} className="px-3 py-1.5 rounded bg-[#18181B] border border-white/15 hover:border-white/30 flex items-center gap-1.5 cursor-pointer">
                    <RefreshCw className="w-3.5 h-3.5" /> Retry
                  </button>
                  <button onClick={() => jobAction("cancel")} className="px-3 py-1.5 rounded bg-[#18181B] border border-white/15 hover:border-[#C8102E] flex items-center gap-1.5 cursor-pointer">
                    <Square className="w-3.5 h-3.5" /> Cancel
                  </button>
                  {activeJob.state === "READY_FOR_REVIEW" && (
                    <button onClick={() => jobAction("approve")} className="px-3 py-1.5 rounded bg-[#2EA05A] text-black font-semibold flex items-center gap-1.5 cursor-pointer">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Approve Release
                    </button>
                  )}
                  {activeJob.state === "APPROVED" && (
                    <button onClick={() => jobAction("export")} className="px-3 py-1.5 rounded bg-[#F5F5F7] text-black font-semibold flex items-center gap-1.5 cursor-pointer">
                      <Download className="w-3.5 h-3.5" /> Finalise Export
                    </button>
                  )}
                </div>
              )}
            </div>

            {/* Navigation Tabs */}
            <div className="flex flex-wrap gap-2 mt-5 border-t border-white/10 pt-4 text-xs font-mono">
              {(
                [
                  ["progress", "Pipeline & Previews"],
                  ["sources", `Source Library (${sources.length})`],
                  ["facts", `Knowledge Base (${facts.length})`],
                  ["storyboard", `Storyboard (${jobDetail?.storyboard?.total_scenes ?? 0})`],
                  ["qa", `QA Verification (${jobDetail?.qa_findings?.length ?? 0})`],
                  ["exports", `Exports (${jobDetail?.exports?.length ?? 0})`],
                ] as [TabKey, string][]
              ).map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => setActiveTab(key)}
                  className={`px-3 py-1.5 rounded-md border transition cursor-pointer ${
                    activeTab === key
                      ? "bg-[#C8102E] border-[#C8102E] text-white"
                      : "bg-[#18181B] border-white/10 text-[#A1A1A6] hover:text-white"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* Tab Body */}
          {activeTab === "progress" && (
            <div className="editorial-panel rounded-xl p-5 space-y-5">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono tabular-nums">
                <div className="bg-[#18181B] p-3 rounded-lg border border-white/10">
                  <div className="text-[#A1A1A6]">STATE</div>
                  <div className="text-sm font-semibold mt-1">{activeJob?.state || "IDLE"}</div>
                </div>
                <div className="bg-[#18181B] p-3 rounded-lg border border-white/10">
                  <div className="text-[#A1A1A6]">PROGRESS</div>
                  <div className="text-sm font-semibold mt-1">{(activeJob?.progress_pct ?? 0).toFixed(0)}%</div>
                </div>
                <div className="bg-[#18181B] p-3 rounded-lg border border-white/10">
                  <div className="text-[#A1A1A6]">USABLE ASSETS</div>
                  <div className="text-sm font-semibold mt-1">
                    {assets.filter((a) => a.permission_status === "verified_press_archive").length} verified
                  </div>
                </div>
                <div className="bg-[#18181B] p-3 rounded-lg border border-white/10">
                  <div className="text-[#A1A1A6]">API SPEND</div>
                  <div className="text-sm font-semibold text-[#2EA05A] mt-1">£0.00</div>
                </div>
              </div>

              {activeJob?.error_message && (
                <div className="p-3 rounded-lg bg-[#C8102E]/15 border border-[#C8102E]/40 text-xs text-[#F5F5F7]">
                  {activeJob.error_message}
                </div>
              )}

              <div>
                <h3 className="text-xs font-mono uppercase text-[#A1A1A6] mb-3">State Machine Checkpoints</h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-[11px] font-mono">
                  {PIPELINE_STATES.map((st) => {
                    const run = activeJob ? (jobDetail?.job?.stage_runs || []).find((r: any) => r.stage_name === st) : null;
                    const isCur = activeJob?.state === st;
                    return (
                      <div
                        key={st}
                        className={`px-2.5 py-2 rounded border ${
                          isCur
                            ? "border-[#C8102E] bg-[#C8102E]/15 text-white"
                            : run?.status === "completed"
                            ? "border-[#2EA05A]/40 bg-[#2EA05A]/10 text-[#A1A1A6]"
                            : "border-white/10 bg-[#141418] text-[#6E6E73]"
                        }`}
                      >
                        <div className="truncate">{st}</div>
                        {run?.duration_sec != null && (
                          <div className="text-[10px] text-[#A1A1A6] mt-0.5">{run.duration_sec}s</div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>

              {jobDetail?.exports?.some((e: any) => e.filename === "preview-720p.mp4") && (
                <div>
                  <h3 className="text-xs font-mono uppercase text-[#A1A1A6] mb-2">720p Review Preview</h3>
                  <video
                    controls
                    className="w-full rounded-lg border border-white/15 bg-black aspect-video"
                    src={`${API_BASE}/api/jobs/${activeJob?.job_id}/media/preview-720p.mp4`}
                  />
                </div>
              )}
            </div>
          )}

          {activeTab === "sources" && (
            <div className="editorial-panel rounded-xl p-5 space-y-3">
              <div className="flex items-center gap-2 text-xs font-mono text-[#A1A1A6] uppercase">
                <Database className="w-4 h-4 text-[#C8102E]" />
                <span>Verified Manufacturer Sources & Assets ({sources.length} documents)</span>
              </div>
              <div className="space-y-2 max-h-[540px] overflow-y-auto">
                {sources.map((s) => (
                  <div key={s.source_id} className="p-3 rounded-lg bg-[#141418] border border-white/10 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{s.title}</span>
                      <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-white/10">
                        P{s.priority_rank} · {s.source_type}
                      </span>
                    </div>
                    <div className="text-[11px] text-[#A1A1A6] font-mono mt-1 truncate">
                      {s.source_url} · SHA256:{String(s.sha256).slice(0, 14)} · {s.attribution}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeTab === "facts" && (
            <div className="editorial-panel rounded-xl p-5 space-y-3">
              <h3 className="text-xs font-mono uppercase text-[#A1A1A6]">
                Source-Grounded Technical Knowledge Base ({facts.length} verified records)
              </h3>
              <div className="space-y-2 max-h-[560px] overflow-y-auto">
                {facts.map((f) => (
                  <div key={f.fact_id} className="p-3 rounded-lg bg-[#141418] border border-white/10 text-xs space-y-1">
                    <div className="flex items-center justify-between font-mono text-[10px]">
                      <span className="text-[#C8102E] uppercase">{f.category} · {f.transmission_variant} · MY{f.model_year}</span>
                      <span className="text-[#A1A1A6]">
                        {f.source_section} {f.page_number ? `(p. ${f.page_number})` : ""}
                      </span>
                    </div>
                    <p className="text-[#F5F5F7]">{f.claim_text}</p>
                    {f.conflict_status !== "none" && (
                      <p className="text-[11px] text-[#D4AF37] font-mono">
                        CONFLICT RESOLVED: {f.conflict_notes}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeTab === "storyboard" && (
            <div className="editorial-panel rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-mono uppercase text-[#A1A1A6]">
                  Timed Storyboard & Scene Cache
                </h3>
                <button
                  onClick={() => setAdvancedEditMode((v) => !v)}
                  className="text-xs font-mono px-2.5 py-1 rounded border border-white/15 bg-[#18181B] flex items-center gap-1.5 cursor-pointer"
                >
                  <Wrench className="w-3.5 h-3.5" />
                  {advancedEditMode ? "Exit Advanced Edit" : "Advanced Scene Edit"}
                </button>
              </div>
              <div className="space-y-2 max-h-[560px] overflow-y-auto">
                {(jobDetail?.storyboard?.scenes || []).map((sc: any) => (
                  <div key={sc.scene_id} className="p-3 rounded-lg bg-[#141418] border border-white/10 text-xs space-y-1.5">
                    <div className="flex items-center justify-between font-mono text-[11px] text-[#A1A1A6]">
                      <span>
                        {sc.scene_id} · CH{sc.chapter_number} ({sc.start_sec}s → {sc.end_sec}s)
                      </span>
                      <span>
                        {sc.graphic_mode || sc.camera_movement} · {sc.asset_ids?.join(",")}
                      </span>
                    </div>
                    {editingSceneId === sc.scene_id ? (
                      <div className="space-y-2">
                        <textarea
                          value={editingNarration}
                          onChange={(e) => setEditingNarration(e.target.value)}
                          rows={3}
                          className="w-full bg-[#0C0C0E] border border-white/20 rounded p-2 text-xs"
                        />
                        <div className="flex gap-2">
                          <button onClick={() => saveSceneEdit(sc.scene_id)} className="px-3 py-1 rounded bg-[#C8102E] text-white text-xs cursor-pointer">
                            Save & Regenerate Scene Only
                          </button>
                          <button onClick={() => setEditingSceneId(null)} className="px-3 py-1 rounded bg-white/10 text-xs cursor-pointer">
                            Cancel
                          </button>
                        </div>
                      </div>
                    ) : (
                      <p className="text-[#F5F5F7]">{sc.narration}</p>
                    )}
                    <div className="flex items-center justify-between text-[10px] font-mono text-[#6E6E73]">
                      <span>{sc.source_citations?.join(" | ")}</span>
                      {advancedEditMode && editingSceneId !== sc.scene_id && (
                        <button
                          onClick={() => {
                            setEditingSceneId(sc.scene_id);
                            setEditingNarration(sc.narration);
                          }}
                          className="text-[#E3263C] underline cursor-pointer"
                        >
                          Edit Scene
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeTab === "qa" && (
            <div className="editorial-panel rounded-xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-mono uppercase text-[#A1A1A6]">
                  <ShieldCheck className="w-4 h-4 text-[#C8102E]" />
                  <span>Adversarial QA Gate Findings</span>
                </div>
                {jobDetail?.production_report?.qa_summary && (
                  <span
                    className={`text-xs font-mono px-2.5 py-1 rounded ${
                      jobDetail.production_report.qa_summary.passed
                        ? "bg-[#2EA05A]/20 text-[#2EA05A]"
                        : "bg-[#C8102E]/20 text-[#E3263C]"
                    }`}
                  >
                    {jobDetail.production_report.qa_summary.passed ? "PASSED AUTOMATED GATE" : "BLOCKED"}
                  </span>
                )}
              </div>
              <p className="text-xs text-[#A1A1A6] border-l-2 border-[#C8102E] pl-3">
                Automated QA verifies citations, specification isolation, permissions, loudness (-14 LUFS), and media streams. Independent human review remains mandatory prior to publication approval.
              </p>
              <div className="space-y-2">
                {(jobDetail?.qa_findings || []).length === 0 ? (
                  <div className="p-4 rounded-lg bg-[#2EA05A]/10 border border-[#2EA05A]/30 text-xs text-[#2EA05A]">
                    Zero automated defects reported for this production run.
                  </div>
                ) : (
                  (jobDetail?.qa_findings || []).map((f: any) => (
                    <div key={f.id} className="p-3 rounded-lg bg-[#141418] border border-white/10 text-xs">
                      <div className="flex items-center gap-2 font-mono text-[11px]">
                        <AlertTriangle className="w-3.5 h-3.5 text-[#D4AF37]" />
                        <span>{f.severity} · {f.finding_code} · {f.scene_id || "MASTER"}</span>
                      </div>
                      <p className="mt-1">{f.summary}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {activeTab === "exports" && (
            <div className="editorial-panel rounded-xl p-5 space-y-3">
              <h3 className="text-xs font-mono uppercase text-[#A1A1A6]">
                Output Package Deliverables ({activeJob?.output_dir || "—"})
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {(jobDetail?.exports || []).map((ex: any) => (
                  <a
                    key={ex.filename}
                    href={`${API_BASE}/api/jobs/${activeJob?.job_id}/media/${ex.filename}`}
                    target="_blank"
                    rel="noreferrer"
                    className="p-3 rounded-lg bg-[#141418] border border-white/10 hover:border-[#C8102E] flex items-center justify-between text-xs"
                  >
                    <span className="font-mono">{ex.filename}</span>
                    <span className="text-[#A1A1A6] font-mono tabular-nums">
                      {(ex.bytes / (1024 * 1024)).toFixed(2)} MB
                    </span>
                  </a>
                ))}
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
