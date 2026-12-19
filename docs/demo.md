> Current deployed architecture and verified results are documented in [the EC2 deployment report](../reports/deployment.md). Earlier Redshift and QuickSight material below describes the original implementation. The running instance is t3.small.

# Five-minute demonstration

1. Open reports/AutoPulse360.html locally. Show Day 1, the two unfinished orders and unavailable first-pass result. The offline scorecard uses the supplied data and local SQL.
2. Select Day 2. Explain the two newly completed VINs, corrected PO00006, corrected discount on INV00005 and cancelled INV00008. Select Day 3 and reconcile the extra two invoices minus one cancellation.
3. Select Replay. Seven inputs were recognized and zero additional changes applied. In reports/reconciliation.json compare gross, discount and net by invoice date and currency in minor units.
4. In the AWS console use the configured region. Show the private Bronze manifest, a Catalog Iceberg table, and the successful Step Functions execution. Open the Athena workgroup and inspect the query ID in the [verification report](../reports/deployment.md). In the selected Silver database, run the following if live queries are authorized.

```sql
SELECT status, is_deleted, COUNT(*) AS orders, COUNT(first_pass_flag) AS inspected
FROM production GROUP BY status, is_deleted;

SELECT currency, COUNT(*) AS active_lines, SUM(gross_amount) AS gross,
       SUM(discount_amount) AS discounts, SUM(net_sales_amount) AS net
FROM sales WHERE NOT is_deleted GROUP BY currency;
```

5. Show the diagram, warehouse/star.sql and the three-sheet QuickSight definition. State the account restriction before presenting. Do not describe the local report as a live QuickSight dashboard. To repeat the AWS verification use the commands in the [deployment guide](deployment.md).

## Twenty judge questions

1. **Why three layers?** Bronze preserves evidence, Silver holds validated current records and Gold serves the business grain.
2. **Why Iceberg?** It supports keyed changes and snapshot history over S3 with catalog integration.
3. **Why two fact keys?** One order may involve multiple VINs. Invoice lines identify separate financial events.
4. **Why retain incomplete orders?** A later completion needs the original start and standard hours.
5. **Why 15 sales?** Fourteen plus two new lines minus a cancellation. An update adds no line.
6. **How are retries safe?** Conditional uploads, version comparison, deterministic keys and checkpoints.
7. **How are late events handled?** An older change cannot replace a newer version. Equal-version conflicts fail.
8. **What happens on deletion?** Bronze stays unchanged, Silver marks deletion and Gold removes the active fact.
9. **Why unknown dimensions?** A missing reference should not discard a valid financial event. Later joins restore the key.
10. **Why five dimensions?** Vehicle, date, plant, dealer and defect answer the required slices without splitting model or calendar roles.
11. **Why use three dates?** Start, completion and invoice dates represent different business milestones.
12. **Why is quality coverage low?** Only four surviving orders have inspection values. No Day 1 inspection feed was supplied.
13. **Is NONE the same as UNKNOWN?** NONE confirms zero defects. UNKNOWN means no evidence.
14. **Can defects exceed 100 per 100 vehicles?** Yes. Five defects across four inspected vehicles yield 125 per 100.
15. **Why does cycle time exceed work hours?** Elapsed time includes waiting and off-shift periods.
16. **How is revenue protected?** Decimal arithmetic, signed amounts, invoice-date controls and transaction assertions.
17. **Why is aging a proxy?** Completion and invoice dates cannot reveal physical moves or stock transfers.
18. **When does reporting refresh?** Only after verification and checkpoint publication, with configured dataset IDs.
19. **How are costs controlled?** Disabled schedules, small workers, limited scan size, short retention and private serverless capacity in full mode.
20. **What actually ran?** Local PySpark processed S3 Iceberg data. AWS Catalog, Lambda, Step Functions and Athena verified the batches. The local star was tested. Managed Glue, Redshift and QuickSight remain unverified.
