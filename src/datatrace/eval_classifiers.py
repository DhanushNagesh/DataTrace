"""Blind evaluation of the role_family, seniority and US-location classifiers.

`datatrace-eval sample` draws the labeling set from local Postgres. `datatrace-eval score` runs
the real dbt macros (compiled by dbt, never re-implemented here) over the labeled rows and writes
docs/eval_classifiers.md. Both refuse to run against anything but a local database.

The sample is stratified on the pipeline's own prediction, with engineering and product
oversampled, so raw counts over-represent those classes. Every row carries the inverse of its
stratum's sampling rate, and precision, recall and accuracy are computed on weighted counts so
they estimate the population of open postings rather than the sample. Confidence intervals
resample companies, not rows: postings from one company share title conventions, so rows are
not independent and a row-level bootstrap would understate the uncertainty.
"""

import argparse
import csv
import datetime as dt
import os
import random
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DBT_DIR = ROOT / "dbt"
EVAL_DIR = ROOT / "eval"
TODO_CSV = EVAL_DIR / "role_labels_todo.csv"
LABELS_CSV = EVAL_DIR / "role_labels.csv"
MANIFEST_CSV = EVAL_DIR / "sample_manifest.csv"
REPORT_MD = ROOT / "docs" / "eval_classifiers.md"
LOCAL_URL = "postgresql://datatrace:datatrace@localhost:5432/datatrace"

SEED = 20261128
COMPANY_CAP = 5
DEV_SHARE = 1 / 3
BOOTSTRAP_REPS = 2000

ROLE_FAMILIES = [
    "engineering",
    "product",
    "data_engineering",
    "data_science_ml",
    "data_analytics",
    "sales_success",
    "marketing",
    "design",
    "corporate",
    "operations_support",
    "healthcare",
    "hospitality_fitness",
    "other",
]
SENIORITIES = [
    "intern",
    "entry",
    "mid",
    "senior",
    "manager",
    "staff_plus",
    "director_plus",
    "unspecified",
]
SUBFAMILIES = [
    "backend",
    "frontend",
    "fullstack",
    "mobile",
    "infra_platform",
    "security",
    "ml",
    "embedded",
    "other",
]

# Rows per predicted role family among open US postings. Engineering and product are where the
# project is heading, so they get far more than their share; small families get enough to see
# whether the bucket is mostly right, not enough for a tight number.
ROLE_QUOTA = {
    "engineering": 80,
    "product": 50,
    "sales_success": 25,
    "data_science_ml": 20,
    "data_analytics": 15,
    "data_engineering": 15,
    "operations_support": 15,
    "corporate": 12,
    "marketing": 12,
    "design": 10,
    "other": 10,
    "healthcare": 3,
    "hospitality_fitness": 3,
}
# Postings the US gate rejected. Without these, recall of the gate can't be measured at all.
NON_US_QUOTA = 45

TODO_COLUMNS = [
    "eval_id",
    "company",
    "title",
    "department",
    "location",
    "url",
    "role_family",
    "engineering_subfamily",
    "seniority",
    "is_us",
    "notes",
]
MANIFEST_COLUMNS = [
    "eval_id",
    "posting_key",
    "split",
    "slice",
    "stratum",
    "weight",
    "pipeline_us_gate",
]

OPEN_US_SQL = """
select f.posting_key, f.source, r.company_name as company, f.title, f.department, f.location,
       f.url, f.role_family, true as pipeline_us_gate
from marts.fct_job_postings f
join marts.rpt_postings r using (posting_key)
where f.is_active is not false and not f.is_stale
"""

STAGING_MODELS = [
    "stg_greenhouse__postings",
    "stg_lever__postings",
    "stg_ashby__postings",
    "stg_smartrecruiters__postings",
    "stg_rippling__postings",
    "stg_remoteok__postings",
]

# Postings in their board's latest run that the US gate rejected. Same "latest run" rule as
# is_active in fct_job_postings, so these are the open postings the site never shows.
NON_US_TEMPLATE = """
with obs as (
    {union}
),
latest as (
    select source, board, max(observed_at) as observed_at
    from staging.stg_board_runs group by 1, 2
)
select distinct on (o.posting_key)
    o.posting_key, o.source, o.company, o.title, o.department, o.location, o.url,
    {{{{ role_family('o.title', 'o.department') }}}} as role_family, false as pipeline_us_gate
from obs o
join latest l
    on l.source = o.source and l.board is not distinct from o.board
    and l.observed_at = o.observed_at
where not o.gate and {{{{ not_retired_board('o.source', 'o.board') }}}}
order by o.posting_key
"""
NON_US_BRANCH = (
    "select posting_key, source, board, company, title, department, location, url, "
    "is_us or is_remote_anywhere as gate, observed_at from staging.{model}"
)

PREDICT_TEMPLATE = """
select eval_id,
    {{ role_family('title', 'department') }} as role_family,
    {{ seniority('title') }} as seniority,
    {{ is_us_location('location') }} or {{ is_generic_remote('location') }} as us_string
from eval_rows
"""


def connect() -> psycopg.Connection:
    load_dotenv(ROOT / ".env")
    url = os.environ.get("DATABASE_URL", LOCAL_URL)
    host = urlparse(url).hostname
    if host not in ("localhost", "127.0.0.1", "::1"):
        sys.exit(
            f"refusing to run against {host}: the eval only uses local Docker Postgres"
        )
    return psycopg.connect(url)


def compile_sql(template: str) -> str:
    """Renders SQL through dbt so the project's own macros produce it."""
    from dbt.cli.main import dbtRunner

    result = dbtRunner().invoke(
        [
            "--log-level",
            "none",
            "compile",
            "--project-dir",
            str(DBT_DIR),
            "--profiles-dir",
            str(DBT_DIR),
            "--inline",
            template,
        ]
    )
    if not result.success:
        raise RuntimeError(f"dbt compile failed: {result.exception}")
    return result.result.results[0].node.compiled_code


def fetch(conn: psycopg.Connection, sql: str) -> list[dict]:
    with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        return cur.execute(sql).fetchall()


def allocate(total: int, sizes: dict[str, int]) -> dict[str, int]:
    """Splits total across strata in proportion to size, at least one each where rows exist."""
    total = min(total, sum(sizes.values()))
    alloc = {k: 1 for k, n in sizes.items() if n}
    remaining = total - sum(alloc.values())
    pool = sum(sizes.values())
    shares = {k: remaining * n / pool for k, n in sizes.items() if n}
    for k, share in shares.items():
        alloc[k] += int(share)
    leftover = total - sum(alloc.values())
    for k in sorted(shares, key=lambda k: shares[k] - int(shares[k]), reverse=True)[
        :leftover
    ]:
        alloc[k] += 1
    return {k: min(v, sizes[k]) for k, v in alloc.items()}


def draw(rows, quota, stratum_of, rng, company_counts, taken_keys):
    """Takes rows in random order until each stratum's quota fills, at most COMPANY_CAP per company.

    Whatever a stratum can't fill because its companies hit the cap is topped up from the
    other strata in the same group, so the group still gets its rows.
    """
    rows = [r for r in rows if r["posting_key"] not in taken_keys]
    rng.shuffle(rows)
    taken, filled = [], Counter()

    def take(row):
        taken.append(row)
        taken_keys.add(row["posting_key"])
        company_counts[row["company"]] += 1

    for row in rows:
        s = stratum_of(row)
        if filled[s] < quota.get(s, 0) and company_counts[row["company"]] < COMPANY_CAP:
            take(row)
            filled[s] += 1
    for row in rows:
        if len(taken) >= sum(quota.values()):
            break
        if (
            row["posting_key"] not in taken_keys
            and company_counts[row["company"]] < COMPANY_CAP
        ):
            take(row)
    return taken


def sample(conn: psycopg.Connection) -> None:
    rng = random.Random(SEED)
    company_counts, taken_keys = Counter(), set()

    # Rejected postings are drawn first: the small sources (Lever, SmartRecruiters, Rippling)
    # have few companies, and the positives would otherwise use up their cap.
    union = "\n    union all\n    ".join(
        NON_US_BRANCH.format(model=m) for m in STAGING_MODELS
    )
    non_us = fetch(conn, compile_sql(NON_US_TEMPLATE.format(union=union)))
    neg_sizes = Counter(r["source"] for r in non_us)
    neg = draw(
        non_us,
        allocate(NON_US_QUOTA, neg_sizes),
        lambda r: r["source"],
        rng,
        company_counts,
        taken_keys,
    )

    # Then product and engineering, so the families that matter most get first pick of companies.
    open_us = fetch(conn, OPEN_US_SQL)
    by_stratum = Counter((r["role_family"], r["source"]) for r in open_us)
    pos = []
    for family in ["product", "engineering"] + [
        f
        for f in sorted(ROLE_QUOTA, key=ROLE_QUOTA.get, reverse=True)
        if f not in ("product", "engineering")
    ]:
        rows_f = [r for r in open_us if r["role_family"] == family]
        sizes = Counter(r["source"] for r in rows_f)
        pos += draw(
            rows_f,
            allocate(ROLE_QUOTA[family], sizes),
            lambda r: r["source"],
            rng,
            company_counts,
            taken_keys,
        )

    pos_n = Counter((r["role_family"], r["source"]) for r in pos)
    neg_n = Counter(r["source"] for r in neg)
    rows = []
    for r in pos:
        s = (r["role_family"], r["source"])
        rows.append(
            {
                **r,
                "slice": "us_gate",
                "stratum": "/".join(s),
                "weight": by_stratum[s] / pos_n[s],
            }
        )
    for r in neg:
        rows.append(
            {
                **r,
                "slice": "non_us_gate",
                "stratum": r["source"],
                "weight": neg_sizes[r["source"]] / neg_n[r["source"]],
            }
        )

    # Split by company: shuffle companies, put them in dev until dev holds a third of the rows.
    companies = sorted({r["company"] for r in rows})
    rng.shuffle(companies)
    rows_per_company = Counter(r["company"] for r in rows)
    dev, dev_rows = set(), 0
    for c in companies:
        if dev_rows >= DEV_SHARE * len(rows):
            break
        dev.add(c)
        dev_rows += rows_per_company[c]

    rng.shuffle(rows)
    EVAL_DIR.mkdir(exist_ok=True)
    with (
        TODO_CSV.open("w", newline="") as todo,
        MANIFEST_CSV.open("w", newline="") as man,
    ):
        tw = csv.DictWriter(todo, TODO_COLUMNS)
        mw = csv.DictWriter(man, MANIFEST_COLUMNS)
        tw.writeheader()
        mw.writeheader()
        for i, r in enumerate(rows, 1):
            eval_id = f"e{i:03d}"
            tw.writerow(
                {"eval_id": eval_id, **{k: r[k] or "" for k in TODO_COLUMNS[1:6]}}
            )
            mw.writerow(
                {
                    "eval_id": eval_id,
                    "posting_key": r["posting_key"],
                    "split": "dev" if r["company"] in dev else "heldout",
                    "slice": r["slice"],
                    "stratum": r["stratum"],
                    "weight": f"{r['weight']:.4f}",
                    "pipeline_us_gate": str(r["pipeline_us_gate"]).lower(),
                }
            )
    print(
        f"{len(rows)} rows ({len(pos)} open US, {len(neg)} rejected by the US gate), "
        f"{len(companies)} companies, {len(dev)} in dev holding {dev_rows} rows"
    )


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def load_labeled() -> list[dict]:
    if not LABELS_CSV.exists():
        return []
    manifest = {r["eval_id"]: r for r in read_csv(MANIFEST_CSV)}
    rows, errors = [], []
    for r in read_csv(LABELS_CSV):
        label = {
            k: (r.get(k) or "").strip().lower()
            for k in ("role_family", "seniority", "is_us", "engineering_subfamily")
        }
        if not (label["role_family"] and label["seniority"] and label["is_us"]):
            continue
        for key, allowed in (
            ("role_family", ROLE_FAMILIES),
            ("seniority", SENIORITIES),
            ("is_us", ["true", "false"]),
        ):
            if label[key] not in allowed:
                errors.append(f"{r['eval_id']}: {key}={label[key]!r} not in {allowed}")
        sub = label["engineering_subfamily"]
        if sub and sub not in SUBFAMILIES:
            errors.append(
                f"{r['eval_id']}: engineering_subfamily={sub!r} not in {SUBFAMILIES}"
            )
        m = manifest[r["eval_id"]]
        rows.append(
            {
                **r,
                "split": m["split"],
                "slice": m["slice"],
                "weight": float(m["weight"]),
                "pipeline_us_gate": m["pipeline_us_gate"] == "true",
                "true_role": label["role_family"],
                "true_seniority": label["seniority"],
                "true_us": label["is_us"] == "true",
            }
        )
    if errors:
        sys.exit("label errors:\n" + "\n".join(errors))
    return rows


def predict(conn: psycopg.Connection, rows: list[dict]) -> None:
    sql = compile_sql(PREDICT_TEMPLATE)
    with conn.cursor() as cur:
        cur.execute(
            "create temp table eval_rows (eval_id text, title text, department text, location text)"
            " on commit drop"
        )
        with cur.copy("copy eval_rows from stdin") as copy:
            for r in rows:
                copy.write_row(
                    [
                        r["eval_id"],
                        r["title"] or None,
                        r["department"] or None,
                        r["location"] or None,
                    ]
                )
        preds = {e: (rf, sen, us) for e, rf, sen, us in cur.execute(sql).fetchall()}
    conn.rollback()
    for r in rows:
        r["pred_role"], r["pred_seniority"], r["pred_us_string"] = preds[r["eval_id"]]


def weighted_counts(rows, truth, pred):
    w = defaultdict(float)
    for r in rows:
        w[(r[truth], r[pred])] += r["weight"]
    return w


def class_metrics(rows, truth, pred, classes):
    w = weighted_counts(rows, truth, pred)
    out = {}
    for c in classes:
        tp = w[(c, c)]
        predicted = sum(v for (t, p), v in w.items() if p == c)
        actual = sum(v for (t, p), v in w.items() if t == c)
        out[f"precision:{c}"] = tp / predicted if predicted else None
        out[f"recall:{c}"] = tp / actual if actual else None
    total = sum(w.values())
    out["accuracy"] = (
        sum(v for (t, p), v in w.items() if t == p) / total if total else None
    )
    return out


def bootstrap(rows, stat, reps=BOOTSTRAP_REPS):
    """Percentile 95% CI for every key stat() returns, resampling whole companies."""
    by_company = defaultdict(list)
    for r in rows:
        by_company[r["company"]].append(r)
    companies = list(by_company)
    rng = random.Random(SEED)
    draws = defaultdict(list)
    for _ in range(reps):
        resampled = [
            r for c in rng.choices(companies, k=len(companies)) for r in by_company[c]
        ]
        for k, v in stat(resampled).items():
            if v is not None:
                draws[k].append(v)
    ci = {}
    for k, vs in draws.items():
        vs.sort()
        ci[k] = (vs[int(0.025 * len(vs))], vs[min(len(vs) - 1, int(0.975 * len(vs)))])
    return ci


def pct(v):
    return "n/a" if v is None else f"{100 * v:.0f}%"


def with_ci(point, ci):
    if point is None:
        return "n/a"
    if ci is None:
        return pct(point)
    return f"{pct(point)} ({pct(ci[0])}–{pct(ci[1])})"


def metric_table(rows, truth, pred, classes):
    stat = lambda rs: class_metrics(rs, truth, pred, classes)
    point, ci = stat(rows), bootstrap(rows, stat)
    support = Counter(r[truth] for r in rows)
    predicted = Counter(r[pred] for r in rows)
    lines = [
        "| Class | Support (labeled) | Predicted | Precision (95% CI) | Recall (95% CI) |",
        "|---|---:|---:|---|---|",
    ]
    for c in classes:
        if not support[c] and not predicted[c]:
            continue
        lines.append(
            f"| {c} | {support[c]} | {predicted[c]} "
            f"| {with_ci(point[f'precision:{c}'], ci.get(f'precision:{c}'))} "
            f"| {with_ci(point[f'recall:{c}'], ci.get(f'recall:{c}'))} |"
        )
    acc = with_ci(point["accuracy"], ci.get("accuracy"))
    return "\n".join(lines), acc


def confusion_table(rows, classes):
    counts = Counter((r["true_role"], r["pred_role"]) for r in rows)
    present = [c for c in classes if any(c in k for k in counts)]
    abbrev = {c: c.replace("_", " ")[:12] for c in present}
    lines = [
        "| labeled \\ predicted | " + " | ".join(abbrev[c] for c in present) + " |",
        "|---|" + "---:|" * len(present),
    ]
    for t in present:
        cells = [str(counts[(t, p)] or "·") for p in present]
        lines.append(f"| **{abbrev[t]}** | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def us_metrics(rows, pred):
    def stat(rs):
        tp = sum(r["weight"] for r in rs if r["true_us"] and r[pred])
        fp = sum(r["weight"] for r in rs if not r["true_us"] and r[pred])
        fn = sum(r["weight"] for r in rs if r["true_us"] and not r[pred])
        return {
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
        }

    point, ci = stat(rows), bootstrap(rows, stat)
    raw = Counter((r["true_us"], bool(r[pred])) for r in rows)
    return (
        f"{with_ci(point['precision'], ci.get('precision'))} "
        f"| {with_ci(point['recall'], ci.get('recall'))} "
        f"| {raw[(True, True)]} / {raw[(False, True)]} / {raw[(True, False)]}"
    )


def top_confusions(rows, truth, pred, n=8):
    misses = Counter((r[truth], r[pred]) for r in rows if r[truth] != r[pred])
    return misses.most_common(n)


def split_section(name, rows, show_examples):
    role_rows = [r for r in rows if r["slice"] == "us_gate"]
    companies = len({r["company"] for r in rows})
    out = [
        f"## {name}",
        "",
        (
            f"{len(rows)} labeled rows from {companies} companies; "
            f"{len(role_rows)} are open US postings and score role and seniority."
        ),
        "",
    ]
    if not role_rows:
        return out + ["Nothing labeled in this split yet.", ""]

    table, acc = metric_table(role_rows, "true_role", "pred_role", ROLE_FAMILIES)
    out += [
        "### role_family",
        "",
        f"Weighted accuracy: **{acc}**",
        "",
        table,
        "",
        "Confusion matrix (raw labeled counts, rows are the human label):",
        "",
        confusion_table(role_rows, ROLE_FAMILIES),
        "",
    ]

    table, acc = metric_table(
        role_rows, "true_seniority", "pred_seniority", SENIORITIES
    )
    out += ["### seniority", "", f"Weighted accuracy: **{acc}**", "", table, ""]

    out += [
        "### US location",
        "",
        (
            "`pipeline gate` is the staging flag (`is_us or is_remote_anywhere`), captured when "
            "the sample was drawn; it uses the structured country fields where a source has them. "
            "`string macros` is `is_us_location(location) or is_generic_remote(location)` on the "
            "location text alone, run live."
        ),
        "",
        "| Prediction | Precision (95% CI) | Recall (95% CI) | TP / FP / FN (raw) |",
        "|---|---|---|---|",
        f"| pipeline gate | {us_metrics(rows, 'pipeline_us_gate')} |",
        f"| string macros | {us_metrics(rows, 'pred_us_string')} |",
        "",
    ]

    out += ["### Biggest confusions", ""]
    for label, truth, pred in (
        ("role_family", "true_role", "pred_role"),
        ("seniority", "true_seniority", "pred_seniority"),
    ):
        misses = top_confusions(role_rows, truth, pred)
        if not misses:
            out.append(f"- {label}: no misses.")
            continue
        for (t, p), k in misses:
            line = f"- {label}: labeled `{t}`, predicted `{p}`: {k}"
            if show_examples:
                titles = [
                    r["title"] for r in role_rows if r[truth] == t and r[pred] == p
                ][:3]
                line += " (" + "; ".join(f'"{x}"' for x in titles) + ")"
            out.append(line)
    out.append("")
    return out


def macros_commit() -> str:
    try:
        return subprocess.run(
            ["git", "log", "-1", "--format=%h %cs", "--", "dbt/macros"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def score(conn: psycopg.Connection) -> None:
    sample_rows = read_csv(MANIFEST_CSV)
    rows = load_labeled()
    if rows:
        predict(conn, rows)
    dev = [r for r in rows if r["split"] == "dev"]
    heldout = [r for r in rows if r["split"] == "heldout"]
    by_split = Counter(r["split"] for r in sample_rows)

    out = [
        "<!-- generated by `uv run datatrace-eval score`, do not edit -->",
        "# Classifier evaluation",
        "",
        (
            f"Generated {dt.datetime.now(dt.UTC).date().isoformat()} with `uv run datatrace-eval score` against "
            f"local Docker Postgres. Macros at commit `{macros_commit()}`. Labeling rules are in "
            "[eval/labeling_guide.md](../eval/labeling_guide.md)."
        ),
        "",
        (
            f"Sample: {len(sample_rows)} postings ({by_split['dev']} dev, {by_split['heldout']} "
            f"held-out, split by company). Labeled so far: {len(rows)} "
            f"({len(dev)} dev, {len(heldout)} held-out)."
        ),
        "",
        (
            "Precision, recall and accuracy are computed on counts weighted by each row's inverse "
            "sampling rate, so they estimate open postings as a whole rather than this oversampled "
            "sample. Support and the confusion matrix are raw labeled counts. CIs are 95% percentile "
            f"intervals from {BOOTSTRAP_REPS} bootstrap resamples of companies."
        ),
        "",
    ]
    if not rows:
        out += [
            "No labeled rows yet. Fill `eval/role_labels.csv` (see the guide) and rerun.",
            "",
        ]
    else:
        out += split_section("Dev", dev, show_examples=True)
        out += split_section("Held-out", heldout, show_examples=False)
    out += [
        "## Notes",
        "",
        (
            "- This is a small set. A class with 10 labeled rows that scores 90% has a CI running "
            "from roughly 60% to 100%: it says the bucket is mostly right, not that it is 90% right. "
            "Only engineering, product and the overall accuracy have enough rows for a number worth "
            "quoting, and even those are good to about ±10 points on held-out."
        ),
        (
            "- The held-out split holds about two thirds of the rows. Quote held-out numbers; dev "
            "numbers are what the macros were looked at against, and will flatter them once "
            "anything is tuned."
        ),
        (
            "- Recall for small families is the weakest number here: a family's misses are spread "
            "across postings predicted as other families, which were sampled at different rates, so "
            "one miss in a lightly sampled stratum carries a large weight."
        ),
        (
            "- Dev confusions list example titles; held-out lists counts only, so the held-out misses "
            "can't be read and patched."
        ),
        (
            "- Seniority is scored against the level the title states, which is all the macro reads. "
            "It says nothing about whether the posting's real level matches."
        ),
        (
            "- The company cap (5 per company) and the stratum weights don't fully cancel: big boards "
            "are under-represented within their strata."
        ),
        "",
    ]
    REPORT_MD.write_text("\n".join(out))
    print(f"wrote {REPORT_MD.relative_to(ROOT)} ({len(rows)} labeled rows)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Classifier eval against hand labels")
    parser.add_argument("command", choices=["sample", "score"])
    parser.add_argument(
        "--force", action="store_true", help="overwrite an existing sample"
    )
    args = parser.parse_args(argv)
    with connect() as conn:
        if args.command == "sample":
            if TODO_CSV.exists() and not args.force:
                sys.exit(f"{TODO_CSV.relative_to(ROOT)} exists; --force redraws it")
            sample(conn)
        else:
            score(conn)
    return 0


if __name__ == "__main__":
    sys.exit(main())
