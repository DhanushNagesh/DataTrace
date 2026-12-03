import type { Metadata } from "next";
import { Rule } from "@/components/rule";
import { RunStrip } from "@/components/run-strip";
import { Section } from "@/components/section";
import { StatTile } from "@/components/stat-tile";
import { getStatus, type BoardHealth, type PipelineStatus } from "@/lib/api";
import { age, count, dateTime, shortDay } from "@/lib/format";

export const metadata: Metadata = { title: "Pipeline status — DataTrace" };

// Rendered per request, because the verdict depends on the time. A cached render would be
// served to the first visitor after a quiet night still saying "fresh" about a run that never
// came. The API fetch itself stays cached for STATUS_REVALIDATE, so this costs no extra calls.
export const dynamic = "force-dynamic";

// Same thresholds as the dbt source freshness check on raw.loaded_runs
const LATE_HOURS = 26;
const STALE_HOURS = 50;

function freshness(runTs: string, now: Date) {
  const hours = (now.getTime() - new Date(runTs).getTime()) / 3_600_000;
  if (hours >= STALE_HOURS) return { word: "Stale", note: "No run in over two days. The pipeline is down." };
  if (hours >= LATE_HOURS) return { word: "Late", note: "Today's 06:00 run hasn't landed." };
  return { word: "Fresh", note: "The last scheduled run landed on time." };
}

const BOARD_STATUS: Record<BoardHealth["status"], string> = {
  stale: "Stale",
  failing: "Failing",
  not_attempted: "Dropped",
  ok: "OK",
};

export default async function StatusPage() {
  // The data can be up to a minute old (the fetch cache); the clock it's judged against is not
  const now = new Date();

  // A status page that 500s during an outage is no use, so an unreachable API is a state to
  // show rather than an error to throw.
  let status: PipelineStatus | null = null;
  try {
    status = await getStatus();
  } catch (error) {
    console.error("status: API unreachable", error);
  }

  if (!status?.latest_run) {
    return (
      <div className="space-y-10">
        <Rule label="Pipeline status" />
        <h1 className="font-display text-5xl leading-[1.05] sm:text-6xl">
          Status <em>unavailable.</em>
        </h1>
        <p className="max-w-2xl text-lg leading-relaxed text-ink-2">
          The API behind this site didn&apos;t answer, which usually means the database is
          unreachable. The rest of the site serves its last good copy until it comes back.
        </p>
      </div>
    );
  }

  const latest = status.latest_run;
  const fresh = freshness(latest.run_ts, now);
  const failedRuns = status.runs.filter((r) => r.status !== "ok").length;
  const boardsTotal = Object.values(status.board_counts).reduce((a, b) => a + (b ?? 0), 0);

  return (
    <div className="space-y-10">
      <Rule label="Pipeline status" />

      <div className="grid items-end gap-6 lg:grid-cols-[1.4fr_1fr]">
        <h1 className="font-display text-5xl leading-[1.05] sm:text-6xl">
          Data is
          <br />
          <em className={fresh.word === "Fresh" ? undefined : "text-accent"}>{fresh.word.toLowerCase()}.</em>
        </h1>
        <p className="text-lg leading-relaxed text-ink-2">
          {fresh.note} Last run {dateTime(latest.run_ts)}, loaded {dateTime(latest.loaded_at)}.
          Runs daily at 06:00 Pacific.
        </p>
      </div>

      <div className="grid gap-px border border-rule-soft bg-rule-soft sm:grid-cols-2 lg:grid-cols-4">
        <StatTile label="Last run" value={age(latest.run_ts)} hint={dateTime(latest.run_ts)} />
        <StatTile
          label="Boards answered"
          value={`${latest.boards_succeeded ?? "—"}/${latest.boards_attempted ?? "—"}`}
          hint={latest.boards_empty ? `${latest.boards_empty} returned no postings` : "In the last run"}
        />
        <StatTile label="Postings loaded" value={count(latest.postings_loaded)} hint="Raw rows, before the US filter" />
        <StatTile
          label="Runs with failures"
          value={`${failedRuns} of ${status.runs.length}`}
          hint="Last 30 days"
        />
      </div>

      <Section
        title="Last 30 days"
        note="One cell per day in Pacific time, oldest on the left. A partial run means some boards failed and the rest loaded. A failed board's postings stay open through the outage rather than reading as closed. Hover a cell for the boards it lost."
      >
        <RunStrip runs={status.runs} now={now} />
      </Section>

      <Section
        title="Boards needing attention"
        note={`Boards that failed their most recent attempt or were dropped from the config, of ${boardsTotal} tracked. A board is stale after three failures in a row. One that recovers drops off this list on its next good run.`}
      >
        {status.boards.length === 0 ? (
          <p className="label text-ink-2">Every board answered its last run.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-rule">
                  {["Board", "Status", "Last success", "Failures in a row", "Open postings", "Last error"].map((h) => (
                    <th key={h} className="label py-2 pr-4 font-normal text-ink-3">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {status.boards.map((b) => (
                  <tr key={b.board_name} className="border-b border-rule-soft align-top">
                    <td className="py-2 pr-4 font-mono text-xs">{b.board_name}</td>
                    <td className="py-2 pr-4">
                      <span
                        className={`label px-1.5 py-0.5 ${
                          b.status === "stale" ? "bg-accent text-on-accent" : "border border-rule"
                        }`}
                      >
                        {BOARD_STATUS[b.status]}
                      </span>
                    </td>
                    <td className="py-2 pr-4 text-ink-2">{b.last_success_at ? shortDay(b.last_success_at) : "Never"}</td>
                    <td className="py-2 pr-4 font-mono">{b.consecutive_failures}</td>
                    <td className="py-2 pr-4 font-mono">{count(b.open_postings)}</td>
                    <td className="max-w-xs truncate py-2 font-mono text-xs text-ink-3" title={b.last_error ?? undefined}>
                      {b.last_error ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  );
}
