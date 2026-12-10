"""Import the sampled Golemio bicycle detections into local InfluxDB."""

import json
from datetime import datetime
from itertools import batched
from os import environ
from pathlib import Path

from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS


DIRECTORY = Path(__file__).resolve().parent
SOURCE = DIRECTORY / "bicycle_counts_2026-03-01_to_2026-05-30_sample.jsonl"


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


def main():
    lines = (DIRECTORY / ".env").read_text(encoding="utf-8").splitlines()
    config = dict(line.split("=", 1) for line in lines if line.strip() and not line.lstrip().startswith("#"))
    bucket = config["INFLUXDB_BUCKET"]
    total = 0
    with InfluxDBClient(
        url=environ.get("INFLUXDB_V2_URL", config["INFLUXDB_V2_URL"]),
        token=config["INFLUXDB_V2_TOKEN"],
        org=config["INFLUXDB_V2_ORG"],
        timeout=30_000,
    ) as client, SOURCE.open(encoding="utf-8") as source:
        with client.write_api(write_options=SYNCHRONOUS) as writer:
            for batch in batched(source, 5_000):
                writer.write(bucket=bucket, record=[detection_point(json.loads(line)) for line in batch])
                total += len(batch)
    print(f"Wrote {total:,} detections to {bucket}.")


if __name__ == "__main__":
    main()
