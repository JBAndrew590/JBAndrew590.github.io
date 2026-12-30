-- One row per purchase day. Aggregate refunds before joining to avoid fan-out.
WITH returned AS (
  SELECT payment_id, SUM(amount_idr) AS total
  FROM events WHERE event_type = 'refund' GROUP BY payment_id
)
SELECT p.day, COUNT(*) AS orders, SUM(p.amount_idr) AS gross_idr,
       SUM(COALESCE(r.total, 0)) AS refunds_idr,
       SUM(p.amount_idr - COALESCE(r.total, 0)) AS net_idr
FROM events p LEFT JOIN returned r ON p.event_id = r.payment_id
WHERE p.event_type = 'payment' GROUP BY p.day ORDER BY p.day;
