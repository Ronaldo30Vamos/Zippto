-- Zippto Night Owl: core DuckDB model
-- Run from repository root. The processed files are the audited, supplied cleaned inputs.
CREATE OR REPLACE TABLE orders AS SELECT * FROM read_csv_auto('data/processed/orders_cleaned.csv', header=true);
CREATE OR REPLACE TABLE customers AS SELECT * FROM read_csv_auto('data/processed/customers_cleaned.csv', header=true);
CREATE OR REPLACE TABLE stores AS SELECT * FROM read_csv_auto('data/processed/stores_cleaned.csv', header=true);
CREATE OR REPLACE TABLE experiment_assignment AS SELECT * FROM read_csv_auto('data/processed/experiment_cleaned.csv', header=true);
CREATE OR REPLACE TABLE rider_cost_by_hour AS
SELECT CAST(hour AS INTEGER) AS order_hour, CAST(rider_cost_per_order AS DOUBLE) AS rider_cost
FROM read_csv_auto('data/processed/cost_rider_by_hour.csv', header=true);
CREATE OR REPLACE TABLE cost_params AS
SELECT gross_margin_on_goods AS gross_margin,
       packaging_cost_per_order AS packaging_per_order,
       night_store_cost_per_store_per_night_inr AS night_store_cost_per_night
FROM read_json('data/processed/cost_sheet.json');

-- Refund IDs have an -R suffix; attach them to the original delivered order.
CREATE OR REPLACE TABLE refund_by_order AS
SELECT original_order_id AS order_id, SUM(-CAST(gmv AS DOUBLE)) AS refund_amount
FROM orders WHERE status='REFUNDED'
GROUP BY original_order_id;

CREATE OR REPLACE TABLE orders_clean AS
SELECT o.*,
       COALESCE(r.refund_amount,0) AS refund_amount,
       CAST(o.created_at_ist AS DATE) AS order_date,
       EXTRACT(HOUR FROM CAST(o.created_at_ist AS TIMESTAMP))::INTEGER AS order_hour,
       EXTRACT(HOUR FROM CAST(o.created_at_ist AS TIMESTAMP))::INTEGER < 4 AS is_night,
       CAST(o.created_at_ist AS TIMESTAMP) >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
       (DATE_DIFF('day', DATE '2026-08-03', CAST(o.created_at_ist AS DATE)) // 7 + 1)::INTEGER AS week_no
FROM orders o
LEFT JOIN refund_by_order r ON r.order_id=o.order_id
WHERE o.status <> 'REFUNDED' AND NOT o.is_test;

CREATE OR REPLACE TABLE night_dates AS
SELECT CAST(d AS DATE) AS night_date
FROM generate_series(DATE '2026-09-28',
  (SELECT MAX(order_date) FROM orders_clean WHERE since_launch), INTERVAL 1 DAY) t(d);

CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id,s.city,n.night_date,p.night_store_cost_per_night AS night_cost,
       COUNT(o.order_id) AS delivered_night_orders
FROM stores s CROSS JOIN night_dates n
CROSS JOIN (SELECT night_store_cost_per_night FROM cost_params) p
LEFT JOIN orders_clean o
  ON o.store_id=s.store_id AND o.order_date=n.night_date AND o.is_night
 AND o.status='DELIVERED' AND o.since_launch
WHERE s.night_enabled
GROUP BY s.store_id,s.city,n.night_date,p.night_store_cost_per_night;

CREATE OR REPLACE TABLE city_empty_night_cost AS
WITH empty_cost AS (
  SELECT city, COALESCE(SUM(night_cost) FILTER (WHERE delivered_night_orders=0),0) AS empty_cost
  FROM store_nights GROUP BY city
), night_orders AS (
  SELECT city,COUNT(*) AS night_orders FROM orders_clean
  WHERE is_night AND since_launch AND status='DELIVERED' GROUP BY city
)
SELECT e.city,e.empty_cost,n.night_orders,
       CASE WHEN n.night_orders>0 THEN e.empty_cost/n.night_orders ELSE 0 END AS empty_cost_per_night_order
FROM empty_cost e LEFT JOIN night_orders n USING(city);

CREATE OR REPLACE TABLE order_econ AS
SELECT o.order_id,o.customer_id,o.city,o.store_id,o.order_date,o.order_hour,o.week_no,o.is_night,
       CASE WHEN o.order_hour<4 THEN 'Night 00-04'
            WHEN o.order_hour<10 THEN 'Early 04-10'
            WHEN o.order_hour<16 THEN 'Midday 10-16'
            WHEN o.order_hour<22 THEN 'Evening 16-22'
            ELSE 'Late 22-24' END AS hour_band,
       o.gmv,o.discount,o.delivery_fee,o.promised_minutes,o.delivered_minutes,
       o.delivered_minutes<=o.promised_minutes AS on_time,
       p.gross_margin*(o.gmv-o.discount) AS goods_margin,
       p.gross_margin*(o.gmv-o.discount)+o.delivery_fee AS net_revenue,
       r.rider_cost,p.packaging_per_order AS packaging_cost,
       CASE WHEN o.is_night THEN
          COALESCE(sn.night_cost/NULLIF(sn.delivered_night_orders,0),0)+COALESCE(e.empty_cost_per_night_order,0)
          ELSE 0 END AS night_store_cost,
       o.refund_amount,
       p.gross_margin*(o.gmv-o.discount)+o.delivery_fee-r.rider_cost-p.packaging_per_order-
          CASE WHEN o.is_night THEN
            COALESCE(sn.night_cost/NULLIF(sn.delivered_night_orders,0),0)+COALESCE(e.empty_cost_per_night_order,0)
            ELSE 0 END AS margin_before_refund
FROM orders_clean o
CROSS JOIN cost_params p
JOIN rider_cost_by_hour r USING(order_hour)
LEFT JOIN store_nights sn ON o.is_night AND sn.store_id=o.store_id AND sn.night_date=o.order_date
LEFT JOIN city_empty_night_cost e ON o.is_night AND e.city=o.city
WHERE o.status='DELIVERED' AND o.since_launch;

CREATE OR REPLACE TABLE order_econ_final AS
SELECT *, margin_before_refund-refund_amount AS margin_after_refund
FROM order_econ;
