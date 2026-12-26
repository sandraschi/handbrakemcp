import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AudioLines,
  Captions,
  Clapperboard,
  FileVideo,
  FolderOpen,
  Grid2X2,
  Image,
  Loader2,
  type LucideIcon,
  Merge,
  Package,
  Scissors,
  Volume2,
  X,
} from "lucide-react";
import { useState } from "react";
import { useLocation } from "react-router-dom";
import { cn } from "@/common/utils";
import { FileBrowser } from "@/components/FileBrowser";
import { JobList } from "@/components/JobList";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { API_BASE } from "@/lib/api";
import {
  describe,
  fileName,
  type PageState,
  type Probe,
  probeFile,
  runEdit,
} from "@/lib/media";

type Field = {
  name: string;
  label: string;
  kind: "time" | "number" | "select" | "track" | "check" | "file" | "files";
  hint?: string;
  options?: [value: string, label: string][];
  tracks?: "audio" | "subtitles";
};

type Operation = {
  id: string;
  label: string;
  icon: LucideIcon;
  about: string;
  action: string;
  fields: Field[];
};

const START: Field = {
  name: "start",
  label: "Start",
  kind: "time",
  hint: "0:01:30",
};

const OPERATIONS: Operation[] = [
  {
    id: "trim",
    label: "Trim",
    icon: Scissors,
    about: "Keep one part. Lossless and fast, but starts at a keyframe.",
    action: "Trim",
    fields: [
      START,
      { name: "end", label: "End", kind: "time", hint: "0:04:00" },
      {
        name: "precise",
        label: "Exact cut (re-encodes, slower)",
        kind: "check",
      },
    ],
  },
  {
    id: "join",
    label: "Join",
    icon: Merge,
    about:
      "Put files one after the other. They need the same codec, size, frame rate and audio.",
    action: "Join",
    fields: [{ name: "append", label: "Then these files", kind: "files" }],
  },
  {
    id: "remux",
    label: "Change container",
    icon: Package,
    about: "MKV to MP4 and back in seconds, without re-encoding.",
    action: "Change container",
    fields: [
      {
        name: "container",
        label: "New container",
        kind: "select",
        options: [
          ["mp4", "MP4"],
          ["mkv", "MKV"],
          ["mov", "MOV"],
          ["webm", "WebM"],
        ],
      },
    ],
  },
  {
    id: "extract_audio",
    label: "Extract audio",
    icon: AudioLines,
    about: "Save one audio track as its own file.",
    action: "Extract audio",
    fields: [
      { name: "track", label: "Track", kind: "track", tracks: "audio" },
      {
        name: "format",
        label: "Format",
        kind: "select",
        options: [
          ["copy", "Original (lossless)"],
          ["mp3", "MP3"],
          ["aac", "AAC"],
          ["opus", "Opus"],
          ["flac", "FLAC"],
          ["wav", "WAV"],
        ],
      },
    ],
  },
  {
    id: "normalize_audio",
    label: "Even out loudness",
    icon: Volume2,
    about: "Measure, then bring one track to a target loudness. Video is kept.",
    action: "Even out loudness",
    fields: [
      { name: "track", label: "Track", kind: "track", tracks: "audio" },
      {
        name: "loudness",
        label: "Target",
        kind: "select",
        options: [
          ["-16", "-16 LUFS (web, phones)"],
          ["-14", "-14 LUFS (louder)"],
          ["-23", "-23 LUFS (TV broadcast)"],
        ],
      },
    ],
  },
  {
    id: "extract_subtitles",
    label: "Save subtitles",
    icon: FileVideo,
    about: "Save a subtitle track as a file.",
    action: "Save subtitles",
    fields: [
      { name: "track", label: "Track", kind: "track", tracks: "subtitles" },
    ],
  },
  {
    id: "add_subtitles",
    label: "Add subtitles",
    icon: Captions,
    about:
      "Add an .srt, .ass or .vtt file as a track viewers can switch on and off.",
    action: "Add subtitles",
    fields: [
      { name: "subtitle_path", label: "Subtitle file", kind: "file" },
      {
        name: "language",
        label: "Language",
        kind: "select",
        options: [
          ["eng", "English"],
          ["deu", "German"],
          ["fra", "French"],
          ["spa", "Spanish"],
          ["ita", "Italian"],
          ["jpn", "Japanese"],
          ["und", "Other or unknown"],
        ],
      },
    ],
  },
  {
    id: "frame",
    label: "Still image",
    icon: Image,
    about: "Save one frame as a JPEG.",
    action: "Save image",
    fields: [{ ...START, label: "At" }],
  },
  {
    id: "contact_sheet",
    label: "Contact sheet",
    icon: Grid2X2,
    about: "A grid of frames spread over the whole video.",
    action: "Make contact sheet",
    fields: [
      { name: "columns", label: "Columns", kind: "number", hint: "4" },
      { name: "rows", label: "Rows", kind: "number", hint: "4" },
    ],
  },
  {
    id: "gif",
    label: "GIF",
    icon: Clapperboard,
    about: "A short animated GIF, 60 seconds at most.",
    action: "Make GIF",
    fields: [
      START,
      { name: "duration", label: "Length", kind: "time", hint: "5" },
      { name: "width", label: "Width in pixels", kind: "number", hint: "480" },
    ],
  },
];

const CONTROL =
  "flex h-10 w-full rounded-md border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100";

type Value = string | boolean | string[];

export function Edit() {
  const state = useLocation().state as PageState;
  const queryClient = useQueryClient();
  const [input, setInput] = useState(state?.input ?? "");
  const [opId, setOpId] = useState(state?.op ?? "trim");
  const [output, setOutput] = useState("");
  const [values, setValues] = useState<Record<string, Value>>({});
  const [picker, setPicker] = useState<string | null>(null);

  const op = OPERATIONS.find((o) => o.id === opId) ?? OPERATIONS[0];
  const set = (name: string, value: Value) =>
    setValues((v) => ({ ...v, [name]: value }));

  const probe = useQuery({
    queryKey: ["probe", input],
    queryFn: () => probeFile(input),
    enabled: /\.\w+$/.test(input.trim()),
    retry: false,
  });

  const request = () => {
    const body: Record<string, unknown> = {
      operation: op.id,
      input_path: input.trim(),
    };
    if (output.trim()) body.output_path = output.trim();
    for (const f of op.fields) {
      // Selects show their first option until touched, so send that.
      const v = values[f.name] ?? f.options?.[0][0];
      if (v === undefined || v === "" || v === false) continue;
      const numeric =
        f.kind === "number" || f.kind === "track" || f.name === "loudness";
      body[f.name] = numeric ? Number(v) : v;
    }
    return body;
  };

  const run = useMutation({
    mutationFn: () => runEdit(request()),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  });
  const preview = useMutation({
    mutationFn: () => runEdit({ ...request(), dry_run: true }),
  });
  const reset = () => {
    run.reset();
    preview.reset();
  };
  const problem = run.error ?? preview.error;
  const result = run.data ?? preview.data;

  const browse = (target: string, label: string) => (
    <Button
      type="button"
      variant="outline"
      onClick={() => setPicker(target)}
      aria-label={label}
    >
      <FolderOpen className="h-4 w-4" />
    </Button>
  );

  return (
    <div className="mx-auto max-w-5xl space-y-6" data-testid="edit-page">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-white">Edit</h2>
        <p className="mt-1 text-sm text-slate-400">
          Cut, join and repackage with ffmpeg. To change codec, resolution or
          file size, use Transcode.
        </p>
      </div>

      <Card className="border-slate-800 bg-slate-950/50">
        <CardContent className="space-y-6 pt-6">
          <div className="space-y-1.5">
            <Label htmlFor="edit-input" className="text-sm text-slate-300">
              File
            </Label>
            <div className="flex gap-2">
              <Input
                id="edit-input"
                value={input}
                placeholder="C:\Videos\talk.mkv"
                onChange={(e) => {
                  setInput(e.target.value);
                  reset();
                }}
                className="border-slate-700 bg-slate-900 text-slate-100"
              />
              {browse("input", "Browse for a file")}
            </div>
            <p
              className={cn(
                "min-h-5 text-sm",
                probe.isError ? "text-red-400" : "text-slate-400",
              )}
              data-testid="probe-line"
            >
              {probe.isFetching
                ? "Reading the file..."
                : probe.isError
                  ? probe.error.message
                  : probe.data
                    ? describe(probe.data)
                    : ""}
            </p>
          </div>

          <fieldset>
            <legend className="mb-2 text-sm text-slate-300">What to do</legend>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
              {OPERATIONS.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  aria-pressed={o.id === op.id}
                  onClick={() => {
                    setOpId(o.id);
                    setValues({});
                    setOutput("");
                    reset();
                  }}
                  className={cn(
                    "flex items-center gap-2 rounded-md border px-3 py-2.5 text-left text-sm transition-colors",
                    o.id === op.id
                      ? "border-blue-500 bg-blue-500/15 text-white"
                      : "border-slate-800 text-slate-300 hover:border-slate-600 hover:text-white",
                  )}
                >
                  <o.icon className="h-4 w-4 shrink-0" />
                  {o.label}
                </button>
              ))}
            </div>
            <p className="mt-3 text-sm text-slate-400">{op.about}</p>
          </fieldset>

          <div className="grid gap-4 sm:grid-cols-2">
            {op.fields.map((f) => (
              <FieldControl
                key={`${op.id}-${f.name}`}
                field={f}
                value={values[f.name]}
                probe={probe.data}
                onChange={(v) => {
                  set(f.name, v);
                  reset();
                }}
                browse={browse}
              />
            ))}
            <div className="space-y-1.5 sm:col-span-2">
              <Label htmlFor="edit-output" className="text-sm text-slate-300">
                Save as (optional)
              </Label>
              <Input
                id="edit-output"
                value={output}
                placeholder="A new name next to the original"
                onChange={(e) => {
                  setOutput(e.target.value);
                  reset();
                }}
                className="border-slate-700 bg-slate-900 text-slate-100"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              data-testid="edit-run"
              disabled={!input.trim() || run.isPending}
              onClick={() => {
                preview.reset();
                run.mutate();
              }}
              className="bg-blue-600 text-white hover:bg-blue-500"
            >
              {run.isPending ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <op.icon className="mr-2 h-4 w-4" />
              )}
              {op.action}
            </Button>
            <Button
              type="button"
              variant="ghost"
              disabled={!input.trim() || preview.isPending}
              onClick={() => {
                run.reset();
                preview.mutate();
              }}
            >
              Show the command
            </Button>
          </div>

          {problem && (
            <p
              role="alert"
              className="rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300"
            >
              {problem.message}
            </p>
          )}
          {result && !problem && (
            <output className="block space-y-2 rounded-md border border-slate-800 bg-slate-900/60 p-3 text-sm text-slate-300">
              <p className="break-all">
                {run.data ? "Writing" : "Would write"} {result.output_path}
              </p>
              {result.warnings.map((w) => (
                <p key={w} className="text-amber-300">
                  {w}
                </p>
              ))}
              {!run.data && (
                <pre className="overflow-x-auto whitespace-pre-wrap break-all font-mono text-xs text-slate-400">
                  {result.command.join("\n")}
                </pre>
              )}
            </output>
          )}
        </CardContent>
      </Card>

      <Card className="border-slate-800 bg-slate-950/50">
        <CardHeader>
          <CardTitle className="text-base text-white">Recent edits</CardTitle>
        </CardHeader>
        <CardContent>
          <JobList engine="ffmpeg" empty="Edits you start appear here." />
        </CardContent>
      </Card>

      <FileBrowser
        open={picker !== null}
        mode="file"
        apiBase={API_BASE}
        onSelect={(path) => {
          if (picker === "input") setInput(path);
          else if (picker === "append")
            set("append", [...((values.append as string[]) ?? []), path]);
          else if (picker) set(picker, path);
          reset();
          setPicker(null);
        }}
        onClose={() => setPicker(null)}
      />
    </div>
  );
}

function FieldControl({
  field: f,
  value,
  probe,
  onChange,
  browse,
}: {
  field: Field;
  value: Value | undefined;
  probe: Probe | undefined;
  onChange: (value: Value) => void;
  browse: (target: string, label: string) => React.ReactNode;
}) {
  const id = `edit-${f.name}`;
  const label = (
    <Label htmlFor={id} className="text-sm text-slate-300">
      {f.label}
    </Label>
  );

  if (f.kind === "check")
    return (
      <label className="flex items-center gap-2 text-sm text-slate-300 sm:col-span-2">
        <input
          type="checkbox"
          checked={value === true}
          onChange={(e) => onChange(e.target.checked)}
          className="h-4 w-4 accent-blue-500"
        />
        {f.label}
      </label>
    );

  if (f.kind === "files") {
    const files = (value as string[]) ?? [];
    return (
      <div className="space-y-2 sm:col-span-2">
        <span className="text-sm text-slate-300">{f.label}</span>
        <ol className="space-y-1">
          {files.map((path, i) => (
            <li
              // The same file may be joined twice, so the position is the identity.
              // biome-ignore lint/suspicious/noArrayIndexKey: see above
              key={i}
              className="flex items-center gap-2 rounded bg-slate-900 px-3 py-2 text-sm text-slate-200"
            >
              <span className="min-w-0 flex-1 truncate" title={path}>
                {fileName(path)}
              </span>
              <button
                type="button"
                aria-label={`Remove ${fileName(path)}`}
                onClick={() => onChange(files.filter((_, n) => n !== i))}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ol>
        {browse(f.name, "Add a file to join")}
      </div>
    );
  }

  if (f.kind === "select" || f.kind === "track") {
    const tracks = f.tracks ? probe?.[f.tracks] : undefined;
    const options: [string, string][] =
      f.kind === "select"
        ? (f.options ?? [])
        : (tracks ?? []).map((t) => [
            String(t.track),
            `${t.track}: ${t.language ?? "unknown language"}, ${t.codec}`,
          ]);
    return (
      <div className="space-y-1.5">
        {label}
        <select
          id={id}
          value={(value as string) ?? options[0]?.[0] ?? ""}
          disabled={options.length === 0}
          onChange={(e) => onChange(e.target.value)}
          className={cn(CONTROL, "disabled:opacity-60")}
        >
          {options.length === 0 && (
            <option value="">
              {probe ? "This file has none" : "Choose a file first"}
            </option>
          )}
          {options.map(([v, text]) => (
            <option key={v} value={v}>
              {text}
            </option>
          ))}
        </select>
      </div>
    );
  }

  return (
    <div className="space-y-1.5">
      {label}
      <div className="flex gap-2">
        <Input
          id={id}
          value={(value as string) ?? ""}
          placeholder={f.hint}
          inputMode={f.kind === "number" ? "numeric" : undefined}
          onChange={(e) =>
            onChange(
              f.kind === "number"
                ? e.target.value.replace(/\D/g, "")
                : e.target.value,
            )
          }
          className="border-slate-700 bg-slate-900 text-slate-100"
        />
        {f.kind === "file" && browse(f.name, `Browse for ${f.label}`)}
      </div>
    </div>
  );
}
