from collections.abc import Iterator

from datatrace.http import get_json, get_many

LIST_URL = "https://ats.rippling.com/api/v2/board/{board}/jobs"
# The v2 detail route started returning 404 for every job on 2026-11-17. v1 serves
# the same payload the public job page renders (uuid, employmentType, payRangeDetails...).
DETAIL_URL = "https://ats.rippling.com/api/v1/board/{board}/jobs/{job_id}"
PAGE_SIZE = 100


def fetch(session, board: str) -> Iterator[dict]:
    url = LIST_URL.format(board=board)
    items, page_no = [], 0
    while True:
        page = get_json(session, url, params={"page": page_no, "pageSize": PAGE_SIZE})
        items.extend(page["items"])
        page_no += 1
        if page_no >= page["totalPages"]:
            break
    # The list repeats a job once per location, so merge those before fetching details
    locations: dict[str, list] = {}
    for item in items:
        locations.setdefault(item["id"], []).extend(item["locations"])
    urls = [DETAIL_URL.format(board=board, job_id=job_id) for job_id in locations]
    found = 0
    for job_id, detail in zip(locations, get_many(session, urls)):
        if detail is not None:
            found += 1
            # Only the list carries structured locations with country codes
            yield {**detail, "locations": locations[job_id]}
    # A 404 means one posting closed mid-run; all of them 404ing means the endpoint moved.
    # ValueError lands it in the manifest's "failed" map instead of writing 0 rows.
    if locations and not found:
        raise ValueError(
            f"rippling/{board}: all {len(locations)} detail fetches returned 404"
        )
