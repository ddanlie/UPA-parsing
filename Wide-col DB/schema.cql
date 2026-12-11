-- Create keyspace for the dataset
CREATE KEYSPACE IF NOT EXISTS dataset WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 1};

-- Create table for canonical row
CREATE TABLE IF NOT EXISTS dataset.invoices_by_id (
    ac_ag text PRIMARY KEY,
    supplier_key text,
    payment_year int,
    ktg_naz_upr text,
    nazev_esu text,
    ico_esu text,
    ac_esu text,
    zkr_typ text,
    vs text,
    c_mena decimal,
    mena_zkr text,
    c_dok decimal,
    dat_uup date,
    dat_vyst date,
    dat_spl date,
    dat_uhr date,
    pol text,
    nazev_kry text,
    c_kry decimal,
    ac_sml text
);

-- Create table for invoices by supplier and year
CREATE TABLE IF NOT EXISTS dataset.invoices_by_supplier_year (
    supplier_key text,
    payment_year int,
    dat_uhr date,
    ac_ag text,
    ktg_naz_upr text,
    nazev_esu text,
    ico_esu text,
    ac_esu text,
    zkr_typ text,
    vs text,
    c_mena decimal,
    mena_zkr text,
    c_dok decimal,
    dat_uup date,
    dat_vyst date,
    dat_spl date,
    pol text,
    nazev_kry text,
    c_kry decimal,
    ac_sml text,
    PRIMARY KEY ((supplier_key, payment_year), dat_uhr, ac_ag)
) WITH CLUSTERING ORDER BY (dat_uhr DESC, ac_ag ASC);
