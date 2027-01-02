CREATE OR REPLACE VIEW silver_promas."Outstanding" AS
SELECT o.*
FROM bronze_promas."Outstanding" AS o
WHERE o.as_of_date = (
    SELECT MAX(as_of_date)
    FROM bronze_promas."Outstanding"
);
