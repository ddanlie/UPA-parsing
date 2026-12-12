-- Run after schema.cql or the CSV importer. Use a synthetic invoice in its own supplier partition.

-- Seed the invoice in both tables. INSERT upserts the columns listed in the statement.
BEGIN BATCH
    INSERT INTO dataset.invoices_by_id
        (ac_ag, supplier_key, payment_year, dat_uhr, nazev_esu, c_dok, mena_zkr)
    VALUES ('demo-invoice-001', 'demo:supplier', 2023, '2023-09-06', 'Demo supplier', 100.00, 'CZK');

    INSERT INTO dataset.invoices_by_supplier_year
        (supplier_key, payment_year, dat_uhr, ac_ag, nazev_esu, c_dok, mena_zkr)
    VALUES ('demo:supplier', 2023, '2023-09-06', 'demo-invoice-001', 'Demo supplier', 100.00, 'CZK');
APPLY BATCH;

-- Read the initial amount by invoice ID.
SELECT ac_ag, c_dok, mena_zkr
FROM dataset.invoices_by_id
WHERE ac_ag = 'demo-invoice-001';

-- Correct the amount in both copies. The WHERE clause supplies each table's full primary key.
BEGIN BATCH
    UPDATE dataset.invoices_by_id SET c_dok = 125.00
    WHERE ac_ag = 'demo-invoice-001';

    UPDATE dataset.invoices_by_supplier_year SET c_dok = 125.00
    WHERE supplier_key = 'demo:supplier' AND payment_year = 2023
      AND dat_uhr = '2023-09-06' AND ac_ag = 'demo-invoice-001';
APPLY BATCH;

-- Read the corrected amount by invoice ID and by supplier and payment-date range.
SELECT ac_ag, c_dok, mena_zkr
FROM dataset.invoices_by_id
WHERE ac_ag = 'demo-invoice-001';

SELECT ac_ag, dat_uhr, c_dok, mena_zkr
FROM dataset.invoices_by_supplier_year
WHERE supplier_key = 'demo:supplier' AND payment_year = 2023
  AND dat_uhr >= '2023-09-01' AND dat_uhr < '2023-10-01';

-- Remove the demo row from both tables after displaying the query results.
BEGIN BATCH
    DELETE FROM dataset.invoices_by_id
    WHERE ac_ag = 'demo-invoice-001';

    DELETE FROM dataset.invoices_by_supplier_year
    WHERE supplier_key = 'demo:supplier' AND payment_year = 2023
      AND dat_uhr = '2023-09-06' AND ac_ag = 'demo-invoice-001';
APPLY BATCH;
