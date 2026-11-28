#!/usr/bin/env bash
# Durations of recent pipeline runs and ingest invokes, for the run-time numbers in the README.
# Read-only and free: Step Functions ListExecutions and CloudWatch Logs FilterLogEvents.
#   infra/check_runs.sh [days]
set -euo pipefail

export AWS_PROFILE="${AWS_PROFILE:-datatrace}"
REGION="${AWS_REGION:-us-east-2}"
DAYS="${1:-14}"
SINCE_MS=$(( ($(date +%s) - DAYS * 86400) * 1000 ))

SM_ARN="$(aws stepfunctions list-state-machines --region "$REGION" \
  --query "stateMachines[?name=='datatrace-pipeline'].stateMachineArn | [0]" --output text)"

aws stepfunctions list-executions --region "$REGION" --state-machine-arn "$SM_ARN" \
  --max-results 100 --output json | python3 -c '
import datetime as dt, json, statistics, sys
days = int(sys.argv[1])
cutoff = dt.datetime.now(dt.UTC) - dt.timedelta(days=days)
runs = [e for e in json.load(sys.stdin)["executions"]
        if e.get("stopDate") and dt.datetime.fromisoformat(e["startDate"]) >= cutoff]
ok = [(dt.datetime.fromisoformat(e["stopDate"]) - dt.datetime.fromisoformat(e["startDate"])).total_seconds()
      for e in runs if e["status"] == "SUCCEEDED"]
failed = sum(e["status"] != "SUCCEEDED" for e in runs)
print(f"pipeline, last {days} days: {len(ok)} succeeded, {failed} not; "
      f"median {statistics.median(ok):.0f}s, min {min(ok):.0f}s, max {max(ok):.0f}s")
' "$DAYS"

aws logs filter-log-events --region "$REGION" --log-group-name /aws/lambda/datatrace-ingest \
  --filter-pattern '"REPORT RequestId"' --start-time "$SINCE_MS" \
  --query 'events[].message' --output json | python3 -c '
import json, re, statistics, sys
# Sub-10s invokes are test calls with a single source, not daily runs.
d = [float(m.group(1)) / 1000 for e in json.load(sys.stdin)
     if (m := re.search(r"\tDuration: ([0-9.]+) ms", e))]
d = [x for x in d if x > 10]
print(f"ingest invokes: {len(d)}; median {statistics.median(d):.0f}s, max {max(d):.0f}s")
'
