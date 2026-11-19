# Official administrative units

`rwanda_admin_units_nisr.csv`: all 14,837 villages (imidugudu) of Rwanda with
their official 9-digit codes, in the format of `manage.py import_geography`.

* **Source:** National Institute of Statistics of Rwanda (NISR), microdata
  catalogue 69, *Comprehensive Food Security and Vulnerability Analysis and
  Nutrition Survey 2012*, data file F5, variable V2045 "Village code (v_code)":
  https://microdata.statistics.gov.rw/index.php/catalog/69/datafile/F5/V2045
  (retrieved 2026-11-19).
* **Code structure:** province (1 digit) + district (2) + sector (2) + cell (2)
  + village (2); e.g. `101090205` = Umurimo village, Nyarugenge district (101),
  sector 10109, cell 1010902.
* **Checks performed:** 14,837 villages, 2,148 cells, 416 sectors and 30
  districts, which matches the official totals. The number of sectors under
  each district code matches each district's known sector count (all 30).
* **Province and district names** were added from the known structure.
* **Sector and cell names are NOT in this source.** They are imported as
  "Sector <code> (name pending)" / "Cell <code> (name pending)" and must be
  renamed from an official NISR/MINALOC list through the geography services
  (each rename is recorded with its legal reference).
* **Currency:** the list dates from the 2012 survey codebook. Any boundary or
  naming changes since then must be applied through the geography services
  before a pilot.
