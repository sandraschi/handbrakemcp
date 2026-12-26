import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { cn } from "@/common/utils";
import { Progress } from "@/components/ui/progress";
import { cancelJob, fetchJobs, fileName, type Job } from "@/lib/media";

const STATUS: Record<Job["status"], { label: string; tone: string }> = {
  queued: { label: "Waiting", tone: "text-slate-300" },
  processing: { label: "Running", tone: "text-blue-300" },
  completed: { label: "Done", tone: "text-emerald-400" },
  failed: { label: "Failed", tone: "text-red-400" },
  cancelled: { label: "Cancelled", tone: "text-slate-400" },
};

/** Jobs of both engines, running ones first. `engine` narrows it to one. */
export function JobList({
  engine,
  limit = 8,
  empty,
}: {
  engine?: Job["engine"];
  limit?: number;
  empty: string;
}) {
  const queryClient = useQueryClient();
  const { data = [], isError } = useQuery({
    queryKey: ["jobs"],
    queryFn: fetchJobs,
    refetchInterval: 1500,
  });
  const cancel = useMutation({
    mutationFn: cancelJob,
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  });
  const jobs = data
    .filter((j) => !engine || j.engine === engine)
    .slice(0, limit);

  if (isError)
    return (
      <p className="text-sm text-red-400">
        The job list is unavailable because the backend does not answer.
      </p>
    );
  if (jobs.length === 0)
    return <p className="text-sm text-slate-400">{empty}</p>;

  return (
    <ul className="divide-y divide-slate-800" data-testid="job-list">
      {jobs.map((job) => {
        const active = job.status === "processing" || job.status === "queued";
        return (
          <li key={job.job_id} className="py-3 first:pt-0 last:pb-0">
            <div className="flex items-center gap-3">
              <div className="min-w-0 flex-1">
                <p
                  className="truncate text-sm font-medium text-slate-100"
                  title={job.output}
                >
                  {fileName(job.output)}
                </p>
                <p className="truncate text-xs text-slate-400">
                  {job.preset}, from {fileName(job.input)}
                </p>
              </div>
              <span
                className={cn(
                  "shrink-0 text-xs font-medium tabular-nums",
                  STATUS[job.status].tone,
                )}
              >
                {STATUS[job.status].label}
                {job.status === "processing" && job.progress > 0
                  ? ` ${Math.round(job.progress)}%`
                  : ""}
              </span>
              {active && (
                <button
                  type="button"
                  onClick={() => cancel.mutate(job.job_id)}
                  disabled={cancel.isPending}
                  aria-label={`Cancel ${fileName(job.output)}`}
                  title="Cancel"
                  className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white disabled:opacity-50"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
            {job.status === "processing" && (
              <Progress
                value={job.progress}
                className="mt-2 h-1.5 bg-slate-800"
                indicatorClassName="bg-blue-500"
              />
            )}
            {job.error && (
              <p className="mt-1 break-words text-xs text-red-400">
                {job.error}
              </p>
            )}
          </li>
        );
      })}
    </ul>
  );
}
