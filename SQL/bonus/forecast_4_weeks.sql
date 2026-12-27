-- Four-week weekday-seasonal-naive forecast, anchored to the final observed date.
-- A full calendar is generated first so dates with zero night orders remain in the baseline.
WITH calendar AS (
  SELECT CAST(d AS DATE) AS order_date
  FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) t(d)
), daily AS (
  SELECT c.order_date, EXTRACT(DOW FROM c.order_date) AS weekday,
         COUNT(o.order_id) AS night_orders
  FROM calendar c
  LEFT JOIN order_econ_final o
    ON o.order_date=c.order_date AND o.is_night
  GROUP BY c.order_date
), weekday_average AS (
  SELECT weekday, AVG(night_orders) AS forecast_orders
  FROM daily GROUP BY weekday
), future_dates AS (
  SELECT CAST(d AS DATE) AS forecast_date
  FROM generate_series(DATE '2026-11-23', DATE '2026-12-20', INTERVAL 1 DAY) t(d)
)
SELECT f.forecast_date, w.forecast_orders
FROM future_dates f
JOIN weekday_average w ON EXTRACT(DOW FROM f.forecast_date)=w.weekday
ORDER BY f.forecast_date;
