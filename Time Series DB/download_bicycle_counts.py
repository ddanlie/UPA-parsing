"""Download Golemio bicycle counts for March 1 through May 30, 2026, inclusive."""

import gzip
import json
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


DIRECTORY = Path(__file__).resolve().parent
ENDPOINT = "https://api.golemio.cz/v2/bicyclecounters/detections"
OUTPUT = DIRECTORY / "bicycle_counts_2026-03-01_to_2026-05-30.jsonl"
PRAGUE = ZoneInfo("Europe/Prague")
START = datetime(2026, 3, 1, tzinfo=PRAGUE).astimezone(timezone.utc)
END = datetime(2026, 5, 31, tzinfo=PRAGUE).astimezone(timezone.utc)
PAGE_SIZE = 10_000


def retry_delay(header, attempt):
    if header:
        if header.isdigit():
            return int(header)
        return max(0, parsedate_to_datetime(header).timestamp() - time.time())
    return max(8, 2 ** attempt)


def fetch_page(key, offset):
    params = {
        "from": START.isoformat(),
        "to": END.isoformat(),
        "aggregate": "false",
        "limit": PAGE_SIZE,
        "offset": offset,
    }
    request = Request(f"{ENDPOINT}?{urlencode(params)}", headers={"Accept-Encoding": "gzip"})
    request.add_unredirected_header("X-Access-Token", key)
    for attempt in range(6):
        # The default quota is 20 requests per 8 seconds, including retries.
        time.sleep(0.5)
        try:
            with urlopen(request, timeout=90) as response:
                body = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                rows = json.loads(body)
                if not isinstance(rows, list):
                    raise ValueError("Expected a JSON array of bicycle detections")
                return rows
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 5:
                raise
            time.sleep(retry_delay(error.headers.get("Retry-After"), attempt))
        except (URLError, TimeoutError):
            if attempt == 5:
                raise
            time.sleep(retry_delay(None, attempt))


def download():
    key = (DIRECTORY / "api_key.txt").read_text(encoding="utf-8-sig").strip()
    if not key or len(key.splitlines()) != 1:
        raise ValueError("api_key.txt must contain one Golemio API key")

    offset = 0
    count = 0
    # Keep the previous seed file usable until all pages have been downloaded.
    with TemporaryDirectory(dir=DIRECTORY) as temp_dir:
        temporary = Path(temp_dir) / OUTPUT.name
        with temporary.open("w", encoding="utf-8") as output:
            while True:
                rows = fetch_page(key, offset)
                for row in rows:
                    # Exclude intervals beginning at midnight after the last requested day.
                    timestamp = datetime.fromisoformat(row["measured_from"].replace("Z", "+00:00"))
                    if START <= timestamp < END:
                        output.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                        count += 1
                offset += len(rows)
                print(f"Received {offset:,} detections", flush=True)
                if len(rows) < PAGE_SIZE:
                    break
        temporary.replace(OUTPUT)
    print(f"Saved {count:,} detections to {OUTPUT.name}")


if __name__ == "__main__":
    try:
        download()
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"Download failed: {error}") from None
