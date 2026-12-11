# Wide-column

## 1. Identifikace zdroje a datové sady

### 1.1 Identifikace zdroje

**Název datové sady:** Přijaté faktury MHMP 2023.

**Katalog:** [Národní katalog otevřených dat pro hlavní město Prahu](https://data.gov.cz/datov%C3%A9-sady?poskytovatel=https%3A%2F%2Frpp-opendata.egon.gov.cz%2Fodrpp%2Fzdroj%2Forg%C3%A1n-ve%C5%99ejn%C3%A9-moci%2F00064581).

### 1.2 Zvolená distribuce

Použita je distribuce [Přijaté faktury 2023 csv](https://opendata-storage.praha.eu/UCT_cerpani_rozpoctu/prijate_faktury/Zdroje/2023/Prijate_faktury_MHMP_2023.csv) s oddělovačem `;` v UTF-8. Importer čte její místní kopii `Prijate_faktury_MHMP_2023.csv`, takže používá stejnou ověřenou verzi i po případné aktualizaci souboru na serveru. Soubor má 17 478 řádků dat.

### 1.3 Struktura dat

Sloupce zahrnují identifikátory a texty (`ac_ag`, `nazev_esu`, `ico_esu`, `vs`), tři částky (`c_mena`, `c_dok`, `c_kry`) a čtyři data (`dat_uup`, `dat_vyst`, `dat_spl`, `dat_uhr`). Kódy a IČO zůstávají textem kvůli nulám na začátku, částky se převádějí na `decimal` a data z `DD.MM.YYYY` na `date`.

`ac_ag` je povinný a unikátní identifikátor faktury, protože dodavatelé se opakují. IČO (`ico_esu`) umožňuje případné propojení s registrem organizací, například ARES, jehož data zde nejsou přidána. V datech u 46 faktur chybí IČO. V těchto případech se použije normalizovaný název jako méně spolehlivý náhradní klíč.

## 2. Zvolený typ NoSQL databáze a produkt

Použitý typ je **wide-column NoSQL** a produkt **Apache Cassandra**

## 3. Odůvodnění vhodnosti databáze

Hlavní čtecí vzor je výpis faktur konkrétního dodavatele za rok, případně jinak omezený datem úhrady. Apache Cassandra dovoluje tabulky modelovat podle tohoto dotazu:

- `invoices_by_id` je kanonická tabulka s primárním klíčem `ac_ag`, která slouží k UPSERTu a zjištění původního klíče druhé tabulky.
- `invoices_by_supplier_year` je denormalizovaná čtecí kopie. Partition key `(supplier_key, payment_year)` popisuje faktury dodavatele a roku, zatímco clustering columns `(dat_uhr, ac_ag)` řadí záznamy podle data a odlišují faktury se stejným datem.

Úplný partition key a rozsah data umožní číst jednu partition bez sekundárního indexu či `ALLOW FILTERING`. ApacheCassandra se hodí pro předvídatelné opakované dotazy a horizontální dělení zápisů. Faktury nejsou proměnlivé vnořené dokumenty, neobsahují víceskokové vztahy a jejich datum z nich nedělá pravidelnou časovou řadu. Naopak libovolné ad-hoc dotazy a souhrny přes všechny dodavatele nejsou pro tento model vhodné.

Katalog uvádí měsíční publikaci, ale ne frekvenci čtení, proto návrh předpokládá dotazy podle dodavatele a roku. Poskytovatel může vydat opravy, které je třeba reflektovat. Agregace ani cache se nepředpočítávají. Pro produkční víceuzlový cluster by se místo `SimpleStrategy` použila `NetworkTopologyStrategy` s vhodným replikačním faktorem.

## 4. Algoritmus importu a aktualizace

Importer [import_invoices.py](import_invoices.py) načte lokální CSV soubor `Prijate_faktury_MHMP_2023.csv` a ověří hlavičku a povinná pole. Následně převede typy a odvodí klíče.

### 4.1 Počáteční naplnění prázdné databáze

1. Importer vytvoří keyspace a potřebné tabulky pomocí DDL ze `schema.cql`.
2. Pro každý řádek vyhledá `ac_ag` v `invoices_by_id`.
3. Zapíše fakturu do obou tabulek pomocí `INSERT`, což v Apache Cassandra představuje zároveň in `UPSERT`.

### 4.2 Pozdější doplnění a změněné záznamy

1. Podle `ac_ag` se načte původní klíč `(supplier_key, payment_year, dat_uhr)`.
2. Nová nebo opravená data se zapíší pomocí `UPSERT`. Pokud se ale změnil klíč dotazovací tabulky, odstraní se jen starý řádek a poté se zapíše nový.
3. Databáze se nemaže ani znovu celá nenaplňuje.

## 5. Ukázkový CQL dotaz a jeho zpracování

Hlavní dotaz je také v [queries.cql](queries.cql):

```sql
SELECT ac_ag, dat_uhr, nazev_esu, ico_esu, c_dok, mena_zkr
FROM dataset.invoices_by_supplier_year
WHERE supplier_key = 'ico:00014915'
  AND payment_year = 2023
  AND dat_uhr >= '2023-01-01'
  AND dat_uhr < '2024-01-01';
```

Dotaz určuje dodavatele, rok a období úhrady. Apache Cassandra podle dodavatele a roku najde odpovídající skupinu faktur (partition) a v ní vybere jen záznamy z uvedeného období, místo aby procházela celou databázi. Druhý dotaz v `queries.cql` vyhledá konkrétní fakturu podle `ac_ag`.
