-- Databricks SQL. Expected row counts are 3, 2 and 2.
SELECT 'bronze' AS layer, COUNT(*) AS row_count FROM portfolio.docs.bronze
UNION ALL SELECT 'silver', COUNT(*) FROM portfolio.docs.silver
UNION ALL SELECT 'gold', COUNT(*) FROM portfolio.docs.gold;

SELECT category, documents, source_rows
FROM portfolio.docs.gold
WHERE batch_id = 'batch-001' ORDER BY category;
