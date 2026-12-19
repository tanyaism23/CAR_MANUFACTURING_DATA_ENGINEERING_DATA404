SELECT batch_id,source_name,reconciliation,inserted,updated,deleted,quarantined,production,sales,revenue,
 CAST(approved_at AS VARCHAR) AS approved,
 CASE WHEN batch_id=MAX(batch_id) OVER () THEN 'Latest successful batch' ELSE 'Previous' END AS freshness
FROM ops.batch_audit
