from collections.abc import Iterator

from datatrace.http import get_json

BASE_URL = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs"


def fetch(session, board: str) -> Iterator[dict]:
    # content=true includes the HTML description, pay_transparency=true adds pay_input_ranges;
    # the endpoint is not paginated
    params = {"content": "true", "pay_transparency": "true"}
    data = get_json(session, BASE_URL.format(board=board), params=params)
    yield from data["jobs"]
