import json
import os
import sys
from pathlib import Path

import httpx


def replay(client, tokens):
    lines = Path(__file__).with_name("events.jsonl").read_text(encoding="utf8").splitlines()
    results = []
    for number, line in enumerate(lines, 1):
        item = json.loads(line)
        headers = {"Authorization": "Bearer " + tokens[item["feed"]]}
        response = client.post("/events", headers=headers, json=item["event"])
        if number == 12 and response.status_code == 409:
            result = 409
        else:
            response.raise_for_status()
            result = response.json()["status"]
        print(number, response.status_code, result)
        results.append(result)
    return results


if __name__ == "__main__":
    tokens = {name: os.environ[name.upper() + "_TOKEN"] for name in ("alder_feed", "birch_feed")}
    with httpx.Client(base_url=sys.argv[1], timeout=30) as client:
        replay(client, tokens)
