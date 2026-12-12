import csv
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation
from os import environ
from pathlib import Path


CSV_PATH = Path(__file__).with_name("Prijate_faktury_MHMP_2023.csv")
SCHEMA_PATH = Path(__file__).with_name("schema.cql")

SOURCE_COLUMNS = """
ktg_naz_upr ac_ag nazev_esu ico_esu ac_esu zkr_typ vs c_mena
mena_zkr c_dok dat_uup dat_vyst dat_spl dat_uhr pol nazev_kry c_kry ac_sml
""".split()
DATE_COLUMNS = ("dat_uup", "dat_vyst", "dat_spl", "dat_uhr")
AMOUNT_COLUMNS = ("c_mena", "c_dok", "c_kry")
TEXT_COLUMNS = ("ktg_naz_upr", "ac_ag", "nazev_esu", "zkr_typ", "mena_zkr")
ID_COLUMNS = ["ac_ag", "supplier_key", "payment_year"] \
    + [column for column in SOURCE_COLUMNS if column != "ac_ag"]
LOOKUP_COLUMNS = ["supplier_key", "payment_year", "dat_uhr", "ac_ag"] \
    + [column for column in SOURCE_COLUMNS if column not in {"ac_ag", "dat_uhr"}]


# Get text field from row
def get_text(row, field):
    value = row[field]
    if not value:
        raise ValueError(f"Required field {field!r} is empty")
    return value


# Parse and validate invoices from the csv file
def parse_invoices(source):
    reader = csv.DictReader(source, delimiter=";")
    if reader.fieldnames is None:
        raise ValueError("CSV has no header")

    # Load and normalize headers
    headers = []
    for name in reader.fieldnames:
        if name and name.strip():
            headers.append(name.strip())

    # Validate expected columns
    if len(headers) != len(set(headers)) or set(headers) != set(SOURCE_COLUMNS):
        raise ValueError("CSV schema does not match the dataset")

    invoices = []
    seen_ids = set()
    for raw in reader:
        # Convert line into invoice dictionary
        invoice = {}
        for name, value in raw.items():
            if name and name.strip():
                invoice[name.strip()] = (value or "").strip() or None
        if not any(invoice.values()):
            continue

        try:
            # Check text fields
            for field in TEXT_COLUMNS:
                get_text(invoice, field)
            if invoice["ac_ag"] in seen_ids:
                raise ValueError(f"Duplicate ac_ag {invoice['ac_ag']!r}")

            # Parse dates and decimal values
            dates = {
                field: datetime.strptime(get_text(invoice, field), "%d.%m.%Y").date()
                for field in DATE_COLUMNS
            }
            amounts = {
                field: Decimal(get_text(invoice, field))
                for field in AMOUNT_COLUMNS
            }
            invoice.update(dates)
            invoice.update(amounts)

            # Use ICO or normalized name
            if invoice["ico_esu"]:
                invoice["supplier_key"] = f"ico:{invoice['ico_esu']}"
            else:
                name = " ".join(
                    unicodedata.normalize("NFKC", get_text(invoice, "nazev_esu")).split()
                ).casefold()
                invoice["supplier_key"] = f"name:{name}"
            invoice["payment_year"] = dates["dat_uhr"].year

        except (InvalidOperation, ValueError) as error:
            raise ValueError(f"CSV parse error: {error}")

        seen_ids.add(invoice["ac_ag"])
        invoices.append(invoice)

    # Input is empty
    if not invoices:
        raise ValueError("CSV is empty")
    return invoices


# Execute the schema statements
def execute_schema(session):
    for statement in SCHEMA_PATH.read_text(encoding="utf-8").split(";"):
        statement = statement.strip()
        if statement:
            session.execute(statement, timeout=60)


# Import invoices into Cassandra
def import_to_cassandra(session, invoices):
    # Read the previous query key
    select_existing = session.prepare(
        "SELECT supplier_key, payment_year, dat_uhr "
        "FROM dataset.invoices_by_id "
        "WHERE ac_ag = ?"
    )
    # Delete the old lookup entry if the key changes
    delete_old_lookup = session.prepare(
        "DELETE FROM dataset.invoices_by_supplier_year "
        "WHERE supplier_key = ? AND payment_year = ? AND dat_uhr = ? AND ac_ag = ?"
    )

    # Build inserts
    def prepare_insert(table, columns):
        placeholders = ", ".join("?" for _ in columns)
        return session.prepare(f"INSERT INTO dataset.{table} ({', '.join(columns)}) VALUES ({placeholders})")

    # Order of inserts
    upsert_by_id = prepare_insert("invoices_by_id", ID_COLUMNS)
    upsert_by_supplier_year = prepare_insert("invoices_by_supplier_year", LOOKUP_COLUMNS)

    new_count = 0
    existing_count = 0
    new_key_count = 0
    for invoice in invoices:
        # Compare the old and current keys
        old = session.execute(select_existing, (invoice["ac_ag"],)).one()
        if old is None:
            new_count += 1
        else:
            existing_count += 1
            old_key = (old.supplier_key, old.payment_year, old.dat_uhr)
            new_key = (invoice["supplier_key"], invoice["payment_year"], invoice["dat_uhr"])
            if old_key != new_key:
                session.execute(delete_old_lookup, (*old_key, invoice["ac_ag"]))
                new_key_count += 1

        # Insert or update the invoice in both tables
        session.execute(upsert_by_id, [invoice[column] for column in ID_COLUMNS])
        session.execute(upsert_by_supplier_year, [invoice[column] for column in LOOKUP_COLUMNS])

    return new_count, existing_count, new_key_count


def main():
    invoices = []
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as source:
        invoices = parse_invoices(source)

    # Setup local Cassandra listener
    from cassandra.cluster import Cluster
    cluster = Cluster([environ.get("CASSANDRA_HOST", "127.0.0.1")], port=9042)
    try:
        session = cluster.connect()
        try:
            # Create the tables and import invoices
            execute_schema(session)
            new_count, existing_count, new_key_count = import_to_cassandra(session, invoices)

        # Cleanup
        finally:
            session.shutdown()
    finally:
        cluster.shutdown()

    print(f"Imported {len(invoices)} invoices: {new_count} new, {existing_count} already present, {new_key_count} lookup keys changed.")


if __name__ == "__main__":
    main()
