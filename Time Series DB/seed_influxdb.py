"""Import the sampled Golemio bicycle detections into local InfluxDB."""

import json
from argparse import ArgumentParser
from datetime import datetime
from itertools import batched
from os import environ
from pathlib import Path

from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS


DIRECTORY = Path(__file__).resolve().parent
SOURCE = DIRECTORY / "bicycle_counts_2026-03-01_to_2026-05-30_sample.jsonl"

DETECTIONS_QUERY = """
from(bucket: bucketName)
  |> range(start: 2026-05-30T00:00:00Z, stop: 2026-05-31T00:00:00Z)
  |> filter(fn: (r) => r._measurement == "bicycle_detections" and r._field == "bicycle_count")
  |> group()
  |> sum()
"""

UPSERT_QUERY = """
from(bucket: bucketName)
  |> range(start: 2026-05-30T21:30:00Z, stop: 2026-05-30T21:30:01Z)
  |> filter(fn: (r) => r._measurement == "bicycle_upsert_demo" and
      r.direction_id == "demo" and r._field == "bicycle_count")
"""


def detection_point(row):
    return (
        Point("bicycle_detections")
        .tag("direction_id", row["id"])
        .tag("location_id", row["locations_id"])
        .time(datetime.fromisoformat(row["measured_from"]))
        .field("bicycle_count", row["value"])
        .field("pedestrian_count", row["value_pedestrians"])
        .field("measurement_count", row["measurement_count"])
        .field("measured_to", row["measured_to"])
    )


def run_demo(client, writer, bucket):
    # Two writes with the same measurement, tags, and timestamp target one point.
    # The second write replaces bicycle_count in the demo measurement.
    writer.write(bucket=bucket, write_precision=WritePrecision.S,
                 record="bicycle_upsert_demo,direction_id=demo bicycle_count=12i 1780176600")
    writer.write(bucket=bucket, write_precision=WritePrecision.S,
                 record="bicycle_upsert_demo,direction_id=demo bicycle_count=15i 1780176600")

    query = client.query_api()
    params = {"bucketName": bucket}
    for record in query.query_stream(UPSERT_QUERY, params=params):
        print(f"Demo point at {record.get_time().isoformat()}: bicycle_count={record.get_value()}")
    for record in query.query_stream(DETECTIONS_QUERY, params=params):
        print(f"Sample bicycle count for 2026-05-30 (UTC): {record.get_value():,}")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Also demonstrate a line protocol upsert and Flux queries.")
    args = parser.parse_args()

    settings = ("INFLUXDB_V2_URL", "INFLUXDB_V2_TOKEN", "INFLUXDB_V2_ORG", "INFLUXDB_BUCKET")
    config = {key: environ[key] for key in settings if key in environ}
    env_file = DIRECTORY / ".env"
    if len(config) < len(settings) and env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                key, _, value = line.partition("=")
                config.setdefault(key.strip(), value.strip())
    missing = [key for key in settings if not config.get(key)]
    if missing:
        raise SystemExit(f"Set the following InfluxDB settings in the environment or {env_file}: {', '.join(missing)}")

    bucket = config["INFLUXDB_BUCKET"]
    total = 0
    with InfluxDBClient(
        url=config["INFLUXDB_V2_URL"],
        token=config["INFLUXDB_V2_TOKEN"],
        org=config["INFLUXDB_V2_ORG"],
        timeout=30_000,
    ) as client, SOURCE.open(encoding="utf-8") as source:
        with client.write_api(write_options=SYNCHRONOUS) as writer:
            for batch in batched(source, 5_000):
                writer.write(bucket=bucket, record=[detection_point(json.loads(line)) for line in batch])
                total += len(batch)
            print(f"Wrote {total:,} detections to {bucket}.")
            if args.demo:
                run_demo(client, writer, bucket)


if __name__ == "__main__":
    main()
