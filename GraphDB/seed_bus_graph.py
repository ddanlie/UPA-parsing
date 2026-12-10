"""Import Prague bus-stop connectivity from a PID GTFS ZIP into Neo4j."""

import argparse
import csv
import io
import os
from collections import defaultdict
from itertools import groupby, pairwise
from operator import itemgetter
from pathlib import Path
from zipfile import ZipFile

from neo4j import GraphDatabase


GRAPH_DIR = Path(__file__).resolve().parent
BATCH_SIZE = 1000

STOP_CONSTRAINT = """
CREATE CONSTRAINT pid_bus_stop_id IF NOT EXISTS
FOR (stop:PidBusStop) REQUIRE stop.stop_id IS UNIQUE
"""

UPSERT_STOPS = """
UNWIND $rows AS row
MERGE (stop:PidBusStop {stop_id: row.stop_id})
SET stop += row
"""

UPSERT_CONNECTIONS = """
UNWIND $rows AS row
MATCH (origin:PidBusStop {stop_id: row.origin})
MATCH (destination:PidBusStop {stop_id: row.destination})
MERGE (origin)-[connection:NEXT_STOP]->(destination)
SET connection.route_ids = row.route_ids, connection.routes = row.routes
"""

SHORTEST_PATH = """
MATCH (origin:PidBusStop {name: $origin}),
      (destination:PidBusStop {name: $destination})
WHERE origin <> destination
MATCH path = shortestPath((origin)-[:NEXT_STOP*]->(destination))
RETURN length(path) AS hops,
       [stop IN nodes(path) | stop.name] AS stops,
       [stop IN nodes(path) | stop.stop_id] AS stop_ids,
       [connection IN relationships(path) | connection.routes] AS routes
ORDER BY hops, stop_ids
LIMIT 1
"""


def read_csv(archive, name):
    with archive.open(name) as member:
        with io.TextIOWrapper(member, encoding="utf-8-sig", newline="") as text:
            yield from csv.DictReader(text)


def load_graph(gtfs_path):
    with ZipFile(gtfs_path) as archive:
        routes = {
            row["route_id"]: row["route_short_name"] or row["route_id"]
            for row in read_csv(archive, "routes.txt")
            if row["route_type"] == "3"
        }
        bus_trips = {
            row["trip_id"]: row["route_id"]
            for row in read_csv(archive, "trips.txt")
            if row["route_id"] in routes
        }
        stops = {
            row["stop_id"]: {
                "stop_id": row["stop_id"],
                "name": row["stop_name"],
                "latitude": float(row["stop_lat"]),
                "longitude": float(row["stop_lon"]),
                "fare_zone": row["zone_id"] or None,
                "zone_region_type": int(row["zone_region_type"]),
            }
            for row in read_csv(archive, "stops.txt")
            if row["location_type"] in ("", "0") and row["zone_region_type"] == "1"
        }
        if not bus_trips or not stops:
            raise ValueError("The GTFS archive contains no bus trips or no Prague stop records.")

        routes_by_pair = defaultdict(set)
        seen_bus_trips = set()
        for trip_id, rows in groupby(read_csv(archive, "stop_times.txt"), key=itemgetter("trip_id")):
            route_id = bus_trips.get(trip_id)
            if route_id is None:
                continue
            if trip_id in seen_bus_trips:
                raise ValueError("Expected PID stop_times.txt to group rows by trip_id.")
            seen_bus_trips.add(trip_id)
            ordered_stops = [
                row["stop_id"] for row in sorted(rows, key=lambda row: int(row["stop_sequence"]))
            ]
            # Check adjacency before filtering out stops beyond Prague.
            for origin, destination in pairwise(ordered_stops):
                if origin != destination and origin in stops and destination in stops:
                    routes_by_pair[origin, destination].add(route_id)

    if not routes_by_pair:
        raise ValueError("The GTFS archive contains no consecutive bus stops within Prague.")

    connections = [
        {
            "origin": origin,
            "destination": destination,
            "route_ids": sorted(route_ids),
            "routes": sorted({routes[route_id] for route_id in route_ids}),
        }
        for (origin, destination), route_ids in sorted(routes_by_pair.items())
    ]
    stop_ids = {stop_id for pair in routes_by_pair for stop_id in pair}
    return [stops[stop_id] for stop_id in sorted(stop_ids)], connections


def write_graph(tx, stops, connections):
    for query, rows in ((UPSERT_STOPS, stops), (UPSERT_CONNECTIONS, connections)):
        for start in range(0, len(rows), BATCH_SIZE):
            tx.run(query, rows=rows[start : start + BATCH_SIZE]).consume()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gtfs", type=Path, default=GRAPH_DIR / ".PID_GTFS.zip")
    parser.add_argument("--from", dest="origin", default="Bořislavka", help="Exact stop name")
    parser.add_argument("--to", dest="destination", default="Nádraží Veleslavín", help="Exact stop name")
    args = parser.parse_args()
    if not args.gtfs.is_file():
        parser.error(f"GTFS ZIP not found at {args.gtfs}. Pass --gtfs with the PID_GTFS.zip path.")
    if args.origin == args.destination:
        parser.error("Choose two different stop names.")

    password = os.getenv("NEO4J_PASSWORD")
    if not password:
        password_file = GRAPH_DIR / ".neo4j" / "password.txt"
        if not password_file.is_file():
            parser.error("Set NEO4J_PASSWORD to connect to Neo4j.")
        password = password_file.read_text(encoding="utf-8").strip()

    uri = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    user = os.getenv("NEO4J_USERNAME", "neo4j")
    database = os.getenv("NEO4J_DATABASE", "neo4j")
    stops, connections = load_graph(args.gtfs)
    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        with driver.session(database=database) as session:
            session.run(STOP_CONSTRAINT).consume()
            session.execute_write(write_graph, stops, connections)
            result = session.run(SHORTEST_PATH, origin=args.origin, destination=args.destination).single()

    print(f"Seeded {len(stops):,} stop records and {len(connections):,} directed connections.")
    if result is None:
        print(f"No directed path found from {args.origin} to {args.destination}.")
        return

    print(f"Shortest path: {result['hops']} hops")
    for (origin, destination), routes in zip(
        pairwise(result["stops"]), result["routes"], strict=True
    ):
        print(f"  {origin} -> {destination} (lines {', '.join(routes)})")


if __name__ == "__main__":
    main()
