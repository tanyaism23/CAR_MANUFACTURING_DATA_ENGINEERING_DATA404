# Bronze profiling notes

Run `sql/bronze/profiling.sql` in Athena against the `autopulse_bronze`
database after creating tables, checking the files and creating the views.
The query reports:

- blank and invalid 17-character VINs per source and load date;
- duplicate master keys, inspection IDs, or repeated CDC event keys;
- orphan vehicle-to-model, production-to-vehicle/plant,
  inspection-to-production, and sales-to-vehicle/dealer references.

All source values remain strings in Bronze. This profile checks source
quality without converting or repairing values; typed validation belongs in
Silver.

## Slide summary for the supplied release

The checked-in release has master data, production, and sales files across
DAY1-DAY3, but no standalone inspection file. The existing source profile and
design notes report no malformed VINs, duplicate events, or unmatched
reference keys in the pinned sample. The inspection attributes in the CDC
production files are not treated as an inspection-detail feed. Therefore
inspection-specific VIN and orphan counts are unavailable until the source
owner provides inspection records.

For a live slide, run the profiling query after Bronze files are checked and
quote the result by `check_name`, `source`, and `load_date`. Keep the query
result with the run evidence; do not present an unexecuted SQL result as a
measured count.
