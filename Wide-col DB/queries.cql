-- Invoices paid to supplier ico:00014915 during 2023
SELECT ac_ag, dat_uhr, nazev_esu, ico_esu, c_dok, mena_zkr
FROM dataset.invoices_by_supplier_year
WHERE supplier_key = 'ico:00014915'
  AND payment_year = 2023
  AND dat_uhr >= '2023-01-01'
  AND dat_uhr < '2024-01-01';

-- Lookup invoice by ac_ag identifier
SELECT ac_ag, nazev_esu, ico_esu, dat_uhr, c_dok, mena_zkr, pol, nazev_kry
FROM dataset.invoices_by_id
WHERE ac_ag = '112102520';
