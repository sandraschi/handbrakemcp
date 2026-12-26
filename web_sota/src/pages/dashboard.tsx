import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  AudioLines,
  Clapperboard,
  Cpu,
  FolderOpen,
  HardDrive,
  type LucideIcon,
  Merge,
  Package,
  Play,
  Scissors,
  Zap,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { cn } from "@/common/utils";
import { FileBrowser } from "@/components/FileBrowser";
import { JobList } from "@/components/JobList";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { API_BASE } from "@/lib/api";
import { describe, fetchJobs, probeFile } from "@/lib/media";
import { useBackendStatus } from "@/lib/use-backend-status";

const EDITS: { op: string; label: string; icon: LucideIcon }[] = [
  { op: "trim", label: "Trim", icon: Scissors },
  { op: "join", label: "Join", icon: Merge },
  { op: "remux", label: "Change container", icon: Package },
  { op: "extract_audio", label: "Extract audio", icon: AudioLines },
  { op: "gif", label: "Make a GIF", icon: Clapperboard },
];

export function Dashboard() {
  const { backendOk, restarting, restartBackend } = useBackendStatus();

  const { data: healthData } = useQuery({
    queryKey: ["health"],
    queryFn: async () => {
      const resp = await fetch(`${API_BASE}/health`);
      return resp.json();
    },
    refetchInterval: 5000,
  });

  const { data: jobs = [] } = useQuery({
    queryKey: ["jobs"],
    queryFn: fetchJobs,
    refetchInterval: 1500,
  });

  const active = jobs.filter((j) => j.status === "processing").length;
  const completed = jobs.filter((j) => j.status === "completed").length;
  const handbrake = healthData?.handbrake;
  const ffmpeg = healthData?.ffmpeg;

  return (
    <div data-testid="dashboard" className="space-y-6">
      <Hero ffmpegReady={ffmpeg?.available !== false}>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-slate-300">
          <span className="flex items-center gap-2" data-testid="backend-dot">
            <Dot ok={backendOk} />
            {backendOk === null
              ? "Connecting..."
              : backendOk
                ? "Connected"
                : "Offline"}
          </span>
          {handbrake && (
            <span className="flex items-center gap-2">
              <Dot ok={handbrake.cli_available} />
              {handbrake.cli_available
                ? `HandBrake ${handbrake.cli_version}`
                : "HandBrakeCLI missing"}
            </span>
          )}
          {ffmpeg && (
            <span
              className="flex items-center gap-2"
              data-testid="ffmpeg-status"
              title={ffmpeg.hint ?? ffmpeg.path}
            >
              <Dot ok={ffmpeg.available} />
              {ffmpeg.available
                ? `ffmpeg ${String(ffmpeg.version ?? "").split("-")[0]}`
                : "ffmpeg missing"}
            </span>
          )}
          {backendOk === false && !restarting && (
            <button
              type="button"
              onClick={restartBackend}
              className="rounded border border-red-500/40 bg-red-500/20 px-3 py-1 text-xs text-red-300 hover:bg-red-500/30"
            >
              Restart Backend
            </button>
          )}
          {restarting && (
            <span className="text-xs text-amber-400">Restarting...</span>
          )}
        </div>
      </Hero>

      {/* Onboarding gate: HandBrakeCLI missing. Keys off /health handbrake.instance_configured. */}
      {handbrake && handbrake.instance_configured === false && (
        <Link
          to="/settings"
          data-testid="onboarding-cue"
          className="flex w-full items-center justify-center gap-3 rounded-lg border-2 border-red-500 bg-red-950/60 px-4 py-4 text-red-100 transition-colors hover:bg-red-900/60"
        >
          <AlertTriangle className="h-5 w-5 shrink-0 text-red-400" />
          <span className="text-sm font-bold">
            {handbrake.gui_present
              ? "HandBrake app found, but the CLI engine is missing. Install HandBrakeCLI."
              : "Complete onboarding: install HandBrakeCLI to enable transcoding."}
          </span>
        </Link>
      )}

      {ffmpeg?.available === false && (
        <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
          Trim, join and the other edits need ffmpeg. {ffmpeg.hint}
        </p>
      )}

      <Card className="border-slate-800 bg-slate-950/50">
        <CardHeader>
          <CardTitle className="text-base text-white">Jobs</CardTitle>
        </CardHeader>
        <CardContent>
          <JobList empty="No jobs yet. Choose a video above to start one." />
        </CardContent>
      </Card>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Fact
          testId="kpi-encoders"
          icon={Cpu}
          label="Running now"
          value={active}
          note={
            healthData?.system?.gpu?.model?.replace(/ \(UUID.*/, "") ??
            "Checking the GPU..."
          }
        />
        <Fact
          testId="kpi-jobs"
          icon={Activity}
          label="Finished"
          value={completed}
          note="Since the server started"
        />
        <Fact
          testId="kpi-tools"
          icon={HardDrive}
          label="Tools"
          value={healthData?.tool_count ?? "-"}
          note="Available to AI clients"
        />
        <Fact
          testId="kpi-server"
          icon={Zap}
          label="Server"
          value={healthData?.status === "ok" ? "Online" : "Offline"}
          note={healthData?.version ? `Version ${healthData.version}` : ""}
        />
      </div>
    </div>
  );
}

function Hero({
  ffmpegReady,
  children,
}: {
  ffmpegReady: boolean;
  children: React.ReactNode;
}) {
  const navigate = useNavigate();
  const [path, setPath] = useState("");
  const [picking, setPicking] = useState(false);
  const input = path.trim();

  const probe = useQuery({
    queryKey: ["probe", input],
    queryFn: () => probeFile(input),
    enabled: ffmpegReady && /\.\w+$/.test(input),
    retry: false,
  });

  return (
    <section
      data-testid="hero"
      className="rounded-xl border border-slate-800 bg-gradient-to-br from-blue-950/70 via-slate-950/60 to-slate-950/60 p-6 sm:p-10"
    >
      <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
        Choose a video, then what to do with it
      </h2>
      <p className="mt-2 max-w-2xl text-slate-300">
        HandBrake converts and compresses. ffmpeg cuts, joins and repackages
        without losing quality.
      </p>

      <div className="mt-6 flex max-w-3xl gap-2">
        <Input
          aria-label="Video file"
          data-testid="hero-input"
          value={path}
          placeholder="C:\Videos\movie.mkv"
          onChange={(e) => setPath(e.target.value)}
          className="h-12 border-slate-700 bg-slate-900 text-base text-slate-100"
        />
        <Button
          type="button"
          variant="outline"
          onClick={() => setPicking(true)}
          className="h-12 border-slate-700 bg-slate-900 px-5 text-slate-100"
        >
          <FolderOpen className="mr-2 h-4 w-4" />
          Browse
        </Button>
      </div>
      <p
        className={cn(
          "mt-2 min-h-5 text-sm",
          probe.isError ? "text-red-400" : "text-slate-300",
        )}
      >
        {probe.isFetching
          ? "Reading the file..."
          : probe.isError
            ? probe.error.message
            : probe.data
              ? describe(probe.data)
              : ""}
      </p>

      <div className="mt-4 flex flex-wrap gap-2">
        <Button
          type="button"
          data-testid="hero-convert"
          onClick={() => navigate("/transcode", { state: { input } })}
          className="h-11 bg-blue-600 px-6 text-white hover:bg-blue-500"
        >
          <Play className="mr-2 h-4 w-4" />
          Convert or compress
        </Button>
        {EDITS.map((e) => (
          <Button
            key={e.op}
            type="button"
            variant="outline"
            disabled={!ffmpegReady}
            data-testid={`hero-${e.op}`}
            onClick={() => navigate("/edit", { state: { input, op: e.op } })}
            className="h-11 border-slate-700 bg-slate-900/60 text-slate-100"
          >
            <e.icon className="mr-2 h-4 w-4" />
            {e.label}
          </Button>
        ))}
        <Button
          type="button"
          variant="ghost"
          onClick={() => navigate("/edit", { state: { input } })}
          className="h-11 text-slate-300"
        >
          All edits
        </Button>
      </div>

      <div className="mt-8 border-t border-slate-800 pt-4">{children}</div>

      <FileBrowser
        open={picking}
        mode="file"
        apiBase={API_BASE}
        onSelect={setPath}
        onClose={() => setPicking(false)}
      />
    </section>
  );
}

function Dot({ ok }: { ok: boolean | null }) {
  return (
    <span
      className={cn(
        "h-2 w-2 rounded-full",
        ok === null ? "bg-slate-500" : ok ? "bg-emerald-500" : "bg-red-500",
      )}
    />
  );
}

function Fact({
  testId,
  icon: Icon,
  label,
  value,
  note,
}: {
  testId: string;
  icon: LucideIcon;
  label: string;
  value: string | number;
  note: string;
}) {
  return (
    <div
      data-testid={testId}
      className="rounded-lg border border-slate-800 bg-slate-950/50 p-4"
    >
      <p className="flex items-center justify-between text-sm text-slate-300">
        {label}
        <Icon className="h-4 w-4 text-slate-500" />
      </p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-white">
        {value}
      </p>
      <p className="mt-1 truncate text-xs text-slate-400" title={note}>
        {note}
      </p>
    </div>
  );
}
