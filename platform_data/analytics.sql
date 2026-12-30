-- One row per Jakarta posting day and product. Refunds post on their own day.
-- AOV uses gross payments. A refund-only group has no defined AOV.
WITH facts AS (
 SELECT day, product,
        CASE WHEN event_type = 'payment' THEN amount_idr ELSE 0 END AS gross,
        CASE WHEN event_type = 'refund' THEN amount_idr ELSE 0 END AS returned,
        CASE WHEN event_type = 'payment' THEN 1 ELSE 0 END AS paid
 FROM events
)
SELECT day, product, SUM(paid) AS orders, SUM(gross) AS gross_idr,
       SUM(returned) AS refunds_idr, SUM(gross) - SUM(returned) AS net_idr,
       (SUM(gross) + SUM(paid) / 2) / NULLIF(SUM(paid), 0) AS aov_idr
FROM facts
GROUP BY day, product
ORDER BY day, product;
