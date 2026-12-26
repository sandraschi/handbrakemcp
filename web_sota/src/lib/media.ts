import { API_BASE } from "@/lib/api";

export type Job = {
  job_id: string;
  engine: "handbrake" | "ffmpeg";
  input: string;
  output: string;
  preset: string;
  status: "queued" | "processing" | "completed" | "failed" | "cancelled";
  progress: number;
  error: string | null;
};

export type Probe = {
  path: string;
  duration_seconds: number | null;
  size_bytes: number | null;
  video: {
    codec: string;
    width: number;
    height: number;
    fps: number | null;
    hdr: string | null;
  }[];
  audio: {
    track: number;
    codec: string;
    language: string | null;
    channels: number | null;
  }[];
  subtitles: {
    track: number;
    codec: string;
    language: string | null;
    format: string;
  }[];
};

/** Passed through router state, so file names stay out of the address bar. */
export type PageState = { input?: string; op?: string } | null;

async function post<T>(path: string, body: unknown): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await resp.json();
  if (!resp.ok || data.status === "error") {
    throw new Error(data.message ?? `The backend answered ${resp.status}`);
  }
  return data;
}

export const probeFile = (path: string) =>
  post<Probe>("/api/ffmpeg/probe", { input_path: path });

export const runEdit = (body: Record<string, unknown>) =>
  post<{
    output_path: string;
    warnings: string[];
    command: string[];
    job_id?: string;
  }>("/api/ffmpeg/run", body);

export const cancelJob = (id: string) =>
  post(`/api/jobs/${encodeURIComponent(id)}/cancel`, {});

export async function fetchJobs(): Promise<Job[]> {
  const resp = await fetch(`${API_BASE}/api/jobs`);
  const data = await resp.json();
  return Array.isArray(data.jobs) ? data.jobs : [];
}

export const fileName = (path: string) => path.split(/[/\\]/).pop() ?? path;

export function formatTime(seconds: number): string {
  const s = Math.round(seconds);
  const parts = [Math.floor(s / 3600), Math.floor((s % 3600) / 60), s % 60];
  if (parts[0] === 0) parts.shift();
  return parts
    .map((n, i) => (i ? String(n).padStart(2, "0") : String(n)))
    .join(":");
}

/** "H264 1920x1080, 25 fps, 1:24:10, 2 audio, 1 subtitle, 4.2 GB" */
export function describe(p: Probe): string {
  const v = p.video[0];
  const facts: string[] = [];
  if (v) facts.push(`${v.codec.toUpperCase()} ${v.width}x${v.height}`);
  if (v?.fps && p.duration_seconds) facts.push(`${v.fps} fps`);
  if (v?.hdr) facts.push(v.hdr);
  if (p.duration_seconds) facts.push(formatTime(p.duration_seconds));
  if (p.audio.length) facts.push(`${p.audio.length} audio`);
  if (p.subtitles.length)
    facts.push(
      `${p.subtitles.length} subtitle${p.subtitles.length > 1 ? "s" : ""}`,
    );
  if (p.size_bytes)
    facts.push(
      p.size_bytes >= 1e9
        ? `${(p.size_bytes / 1e9).toFixed(1)} GB`
        : `${(p.size_bytes / 1e6).toFixed(1)} MB`,
    );
  return facts.join(", ");
}
