-- One row per Jakarta posting day. Integer gross AOV rounded half up.
WITH daily AS (
 SELECT day, COUNT(*) FILTER (WHERE event_type='payment') AS orders,
        SUM(CASE WHEN event_type='payment' THEN amount_idr ELSE 0 END) AS gross_idr,
        SUM(CASE WHEN event_type='refund' THEN amount_idr ELSE 0 END) AS refunds_idr
 FROM events GROUP BY day
)
SELECT *, gross_idr-refunds_idr AS net_idr,
       (gross_idr + orders/2) / NULLIF(orders, 0) AS aov_idr
FROM daily ORDER BY day;
