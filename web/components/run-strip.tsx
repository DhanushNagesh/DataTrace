import type { PipelineRun } from "@/lib/api";
import { count } from "@/lib/format";

const DAYS = 30;
const TZ = "America/Los_Angeles";

type Cell = { day: string; runs: PipelineRun[]; status: PipelineRun["status"] | "none" | "pending" };

// YYYY-MM-DD in the pipeline's timezone; en-CA happens to format dates that way
const laDay = (date: Date) => date.toLocaleDateString("en-CA", { timeZone: TZ });

const SEVERITY: Record<PipelineRun["status"], number> = { ok: 0, unknown: 1, partial: 2, failed: 3 };

// One cell per calendar day, not per run, so a day the ingest never ran shows up as a gap. The
// run table only has rows for runs that wrote a manifest, so a Lambda that died before writing
// one is otherwise invisible here.
function cells(runs: PipelineRun[], now: Date): Cell[] {
  const byDay = new Map<string, PipelineRun[]>();
  for (const run of runs) {
    const day = laDay(new Date(run.run_ts));
    byDay.set(day, [...(byDay.get(day) ?? []), run]);
  }

  const today = laDay(now);
  return Array.from({ length: DAYS }, (_, i) => {
    const day = laDay(new Date(now.getTime() - (DAYS - 1 - i) * 86_400_000));
    const dayRuns = byDay.get(day) ?? [];
    if (!dayRuns.length) return { day, runs: dayRuns, status: day === today ? "pending" : "none" };
    // A manual re-run on a bad day shouldn't paint over the failure
    const worst = dayRuns.reduce((a, b) => (SEVERITY[b.status] > SEVERITY[a.status] ? b : a));
    return { day, runs: dayRuns, status: worst.status };
  });
}

const STYLE: Record<Cell["status"], string> = {
  ok: "bg-ink-3",
  unknown: "border border-ink-3",
  partial: "bg-[repeating-linear-gradient(135deg,var(--accent)_0_3px,var(--paper)_3px_6px)] border border-accent",
  failed: "bg-accent",
  none: "border border-dashed border-ink-3",
  pending: "border border-dashed border-rule-soft",
};

const LABEL: Record<Cell["status"], string> = {
  ok: "Every board answered",
  unknown: "No board detail",
  partial: "Some boards failed",
  failed: "Every board failed",
  none: "No run",
  pending: "Not run yet today",
};

const dayLabel = (day: string) =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric" });

function describe(cell: Cell) {
  const parts = [dayLabel(cell.day), LABEL[cell.status]];
  for (const run of cell.runs) {
    if (run.boards_attempted != null) {
      parts.push(`${run.boards_succeeded}/${run.boards_attempted} boards, ${count(run.postings_loaded)} postings`);
    }
    if (run.failed_boards?.length) parts.push(`failed: ${run.failed_boards.join(", ")}`);
  }
  return parts.join(" · ");
}

export function RunStrip({ runs, now }: { runs: PipelineRun[]; now: Date }) {
  const strip = cells(runs, now);
  const shown = (["ok", "partial", "failed", "none"] as const).filter(
    (s) => s === "ok" || strip.some((c) => c.status === s),
  );

  return (
    <div>
      <ol className="grid grid-cols-[repeat(30,minmax(0,1fr))] gap-[3px]" aria-label="Daily runs, oldest first">
        {strip.map((cell) => (
          <li key={cell.day} title={describe(cell)} aria-label={describe(cell)} className={`h-10 ${STYLE[cell.status]}`} />
        ))}
      </ol>
      <div className="mt-2 flex justify-between">
        <span className="label text-ink-3">{dayLabel(strip[0].day)}</span>
        <span className="label text-ink-3">Today</span>
      </div>
      <ul className="mt-4 flex flex-wrap gap-x-6 gap-y-2">
        {shown.map((s) => (
          <li key={s} className="label flex items-center gap-2 text-ink-2">
            <span className={`inline-block h-3 w-3 ${STYLE[s]}`} />
            {LABEL[s]}
          </li>
        ))}
      </ul>
    </div>
  );
}
