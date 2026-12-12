# UPA-parsing

Run the four examples with Docker Engine and Docker Compose v2. From the repository root, start the database services and build the Python importer image:

```sh
docker compose up -d --wait
docker compose build importer
```

On Windows, use PowerShell with Docker Desktop or open a WSL terminal with Docker Engine. In WSL, run the commands in the same terminal and prefix `docker` with `sudo` if required. The first run downloads the images.

The Neo4j example uses `GraphDB/.PID_GTFS.zip`. If the cached feed is missing, download it from PID:

```sh
curl -fL https://data.pid.cz/PID_GTFS.zip -o GraphDB/.PID_GTFS.zip
```

Use `curl.exe` in Windows PowerShell. The other three importers use datasets checked into the repository.

```sh
docker compose run --rm importer DocumentDB/mongoDB_example.py
docker compose run --rm importer GraphDB/seed_bus_graph.py
docker compose run --rm importer 'Time Series DB/seed_influxdb.py'
docker compose run --rm importer 'Wide-col DB/import_invoices.py'
```

The MongoDB example sends raw MongoDB Query Language commands through PyMongo. It creates `upa.events`, inserts or replaces events by ID, and lists up to five sports events with their IDs and names.

The local services listen on `127.0.0.1`. Neo4j Browser is at `http://localhost:7474` (`neo4j` / `upa-neo4j-local`) and InfluxDB is at `http://localhost:8086` (`upa` / `upa-influx-local`). MongoDB listens on port `27017` and Cassandra on `9042`. The InfluxDB importer uses the checked-in sample and requires no Golemio API key.

Run `docker compose down` to stop the stack. Docker keeps the databases in named volumes so the imported data is available on the next start.

## InfluxDB buckets and queries

A bucket belongs to an organization and holds time-series data under a shared retention policy. Compose creates `bicycle_counts` in the `upa` organization on first startup. The importer writes the sample to the `bicycle_detections` measurement inside that bucket. A measurement groups related points, and a single bucket can hold several measurements.

Run the import with the optional upsert and query demonstration:

```sh
docker compose run --rm importer 'Time Series DB/seed_influxdb.py' --demo
```

The demo uses line protocol to write the same point twice in `bicycle_upsert_demo`, changing its bicycle count from 12 to 15. Point identity within a bucket is the measurement, the full set of tags, and the timestamp. A second write to that identity replaces overlapping fields and retains fields omitted from the second write. The demo uses Flux to read the final value and sum the imported bicycle counts for May 30, 2026 (UTC).

## Cassandra CQL examples

Cassandra Query Language (CQL) is the SQL-like language used by the Cassandra example. The Python importer creates the tables from [schema.cql](Wide-col%20DB/schema.cql) and seeds both tables from the invoice CSV. Running the importer again upserts the invoices.

After importing, run the examples directly in `cqlsh` from the repository root in Linux or WSL:

```sh
docker compose exec -T cassandra cqlsh < 'Wide-col DB/queries.cql'
docker compose exec -T cassandra cqlsh < 'Wide-col DB/write_demo.cql'
```

[queries.cql](Wide-col%20DB/queries.cql) reads actual invoices by ID or within one supplier and year partition. [write_demo.cql](Wide-col%20DB/write_demo.cql) inserts a synthetic invoice into both tables, reads its initial amount of 100.00 CZK, updates both copies to 125.00 CZK, and reads back the correction before deleting the demo rows.

## Local Python environment

To work on the Python scripts locally, create one `.venv` in the repository root for all four examples. The importer image uses the same `requirements.txt`.

In Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

In Linux or WSL:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```
