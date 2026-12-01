"""Blind evaluation of role dedup (the dedup_title macro behind fct_roles.role_key).

`datatrace-eval-dedup sample` draws title pairs from local Postgres into eval/dedup_labels_todo.csv:
pairs the pipeline merged into one role, and same-company pairs it kept apart whose normalized
titles differ by one word. The two kinds are shuffled together and the todo file doesn't say which
is which, so the labeler judges each pair on its own. `datatrace-eval-dedup score` reads the
labeled copy, eval/dedup_labels.csv, and prints merge precision and a missed-merge estimate.

Merged pairs are stratified: exact-title repeats (the same title in several cities) and pairs that
only match after normalization, which are rarer but are what the macro's rules decide. Each row
carries its stratum's inverse sampling rate so precision estimates all merged groups.
"""

import argparse
import csv
import random
import sys

from datatrace.eval_classifiers import EVAL_DIR, compile_sql, connect, fetch, wilson

TODO_CSV = EVAL_DIR / "dedup_labels_todo.csv"
LABELS_CSV = EVAL_DIR / "dedup_labels.csv"
MANIFEST_CSV = EVAL_DIR / "dedup_manifest.csv"

SEED = 20261130
QUOTA = {"exact": 70, "normalized": 30, "near_miss": 50}
TODO_COLUMNS = [
    "eval_id",
    "company",
    "title_a",
    "location_a",
    "title_b",
    "location_b",
    "url_a",
    "url_b",
    "same_role",
    "notes",
]
MANIFEST_COLUMNS = ["eval_id", "kind", "weight", "posting_key_a", "posting_key_b"]

# Two open postings from each role that has more than one. Prefer two different raw titles, so a
# normalized merge shows the titles the macro equated rather than two identical ones.
MERGED_SQL = """
with open as (
    select f.*, c.company_name
    from {{ ref('fct_job_postings') }} f
    join {{ ref('dim_companies') }} c using (company_key)
    where {{ is_open_posting('f') }}
),
ranked as (
    select *, row_number() over (
        partition by role_key, lower(trim(title)) order by md5(posting_key)
    ) as nth_in_title
    from open
),
pairs as (
    select distinct on (a.role_key)
        a.role_key, a.company_name as company,
        a.posting_key as posting_key_a, a.title as title_a, a.location as location_a, a.url as url_a,
        b.posting_key as posting_key_b, b.title as title_b, b.location as location_b, b.url as url_b,
        lower(trim(a.title)) <> lower(trim(b.title)) as titles_differ
    from ranked a
    join ranked b on b.role_key = a.role_key and b.posting_key > a.posting_key
    order by a.role_key, (lower(trim(a.title)) <> lower(trim(b.title))) desc,
        a.nth_in_title + b.nth_in_title, md5(a.posting_key || b.posting_key)
)
select *, case when titles_differ then 'normalized' else 'exact' end as kind from pairs
"""

# Same company, both open, normalized titles one word apart (one word swapped, added or dropped).
# This is where a missed merge would sit if the macro were too strict.
NEAR_MISS_SQL = """
with roles as (
    select distinct on (f.role_key)
        f.role_key, f.company_key, c.company_name, f.dedup_title,
        string_to_array(f.dedup_title, ' ') as words,
        f.posting_key, f.title, f.location, f.url
    from {{ ref('fct_job_postings') }} f
    join {{ ref('dim_companies') }} c using (company_key)
    where {{ is_open_posting('f') }}
    order by f.role_key, md5(f.posting_key)
)
select
    a.company_name as company,
    a.posting_key as posting_key_a, a.title as title_a, a.location as location_a, a.url as url_a,
    b.posting_key as posting_key_b, b.title as title_b, b.location as location_b, b.url as url_b,
    'near_miss' as kind
from roles a
join roles b on b.company_key = a.company_key and b.dedup_title > a.dedup_title
where abs(cardinality(a.words) - cardinality(b.words)) <= 1
  and (select count(*) from (select unnest(a.words) except all select unnest(b.words)) x)
    + (select count(*) from (select unnest(b.words) except all select unnest(a.words)) x)
    = case when cardinality(a.words) = cardinality(b.words) then 2 else 1 end
"""


def sample(force: bool) -> None:
    if TODO_CSV.exists() and not force:
        sys.exit(
            f"{TODO_CSV} exists; pass --force to redraw (not once labeling has started)"
        )
    rng = random.Random(SEED)
    with connect() as conn:
        pools = {"exact": [], "normalized": []}
        for r in fetch(conn, compile_sql(MERGED_SQL)):
            pools[r["kind"]].append(r)
        pools["near_miss"] = fetch(conn, compile_sql(NEAR_MISS_SQL))

    rows = []
    for kind, quota in QUOTA.items():
        pool = sorted(
            pools[kind], key=lambda r: r["posting_key_a"] + r["posting_key_b"]
        )
        drawn = rng.sample(pool, min(quota, len(pool)))
        for r in drawn:
            rows.append({**r, "kind": kind, "weight": len(pool) / len(drawn)})
        print(f"{kind}: {len(drawn)} of {len(pool)}")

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
            eval_id = f"d{i:03d}"
            # Pair order is shuffled too, so the merged title isn't always on the left
            a, b = ("a", "b") if rng.random() < 0.5 else ("b", "a")
            tw.writerow(
                {
                    "eval_id": eval_id,
                    "company": r["company"],
                    "title_a": r[f"title_{a}"],
                    "location_a": r[f"location_{a}"] or "",
                    "title_b": r[f"title_{b}"],
                    "location_b": r[f"location_{b}"] or "",
                    "url_a": r[f"url_{a}"] or "",
                    "url_b": r[f"url_{b}"] or "",
                }
            )
            mw.writerow(
                {
                    "eval_id": eval_id,
                    "kind": r["kind"],
                    "weight": f"{r['weight']:.4f}",
                    "posting_key_a": r["posting_key_a"],
                    "posting_key_b": r["posting_key_b"],
                }
            )


def read_csv(path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def score() -> None:
    if not LABELS_CSV.exists():
        sys.exit(
            f"no {LABELS_CSV}: copy {TODO_CSV.name} to it and fill same_role (y/n)"
        )
    manifest = {r["eval_id"]: r for r in read_csv(MANIFEST_CSV)}
    labeled = [
        {**manifest[r["eval_id"]], "same": r["same_role"].strip().lower() == "y"}
        for r in read_csv(LABELS_CSV)
        if r["same_role"].strip().lower() in ("y", "n")
    ]
    merged = [r for r in labeled if r["kind"] != "near_miss"]
    near = [r for r in labeled if r["kind"] == "near_miss"]
    print(f"labeled: {len(merged)} merged pairs, {len(near)} near-miss pairs")

    if merged:
        w = sum(float(r["weight"]) for r in merged)
        precision = sum(float(r["weight"]) for r in merged if r["same"]) / w
        k = sum(r["same"] for r in merged)
        lo, hi = wilson(k, len(merged))
        print(
            f"merge precision (weighted): {precision:.1%}; raw {k}/{len(merged)}, "
            f"Wilson 95% {lo:.1%}-{hi:.1%}"
        )
        for kind in ("exact", "normalized"):
            rows = [r for r in merged if r["kind"] == kind]
            if rows:
                print(
                    f"  {kind}: {sum(r['same'] for r in rows)}/{len(rows)} correct merges"
                )
    if near:
        k = sum(r["same"] for r in near)
        lo, hi = wilson(k, len(near))
        population = float(near[0]["weight"]) * QUOTA["near_miss"]
        print(
            f"near misses that are really one role: {k}/{len(near)} "
            f"(Wilson 95% {lo:.1%}-{hi:.1%}), about {k / len(near) * population:.0f} "
            f"missed merges among {population:.0f} one-word-apart pairs"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--force", action="store_true")
    sub.add_parser("score")
    args = parser.parse_args()
    sample(args.force) if args.cmd == "sample" else score()


if __name__ == "__main__":
    main()
