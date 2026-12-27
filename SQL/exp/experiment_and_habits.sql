-- Experiment and customer habits; run after 00_build_core.sql.
CREATE OR REPLACE TABLE experiment_user_metrics AS
SELECT e.customer_id,e.experiment_group,
       COUNT(o.order_id) AS night_orders,
       COUNT(o.order_id)>0 AS night_converter,
       COALESCE(SUM(o.margin_before_refund),0) AS night_contribution_pre_refund,
       COALESCE(SUM(o.margin_after_refund),0) AS night_contribution_post_refund,
       AVG(o.gmv) AS night_aov
FROM experiment_assignment e
LEFT JOIN order_econ_final o
  ON o.customer_id=e.customer_id AND o.is_night
GROUP BY e.customer_id,e.experiment_group;

-- Weekly order frequency. Denominator is all users assigned to each arm, not active users.
CREATE OR REPLACE TABLE experiment_weekly AS
WITH assigned AS (
  SELECT experiment_group,COUNT(*) AS assigned_users
  FROM experiment_assignment GROUP BY experiment_group
), counts AS (
  SELECT e.experiment_group,o.week_no,COUNT(*) AS night_orders
  FROM order_econ_final o JOIN experiment_assignment e USING(customer_id)
  WHERE o.is_night GROUP BY e.experiment_group,o.week_no
)
SELECT c.week_no,c.experiment_group,a.assigned_users,c.night_orders,
       c.night_orders*1.0/a.assigned_users AS orders_per_assigned_user
FROM counts c JOIN assigned a USING(experiment_group);

-- Night users vs non-night users: compare daytime orders after launch.
CREATE OR REPLACE TABLE customer_habits AS
WITH counts AS (
 SELECT customer_id,
        COUNT(*) FILTER (WHERE is_night) AS night_orders,
        COUNT(*) FILTER (WHERE NOT is_night) AS day_orders
 FROM order_econ_final GROUP BY customer_id
)
SELECT e.customer_id,COALESCE(c.night_orders,0) AS night_orders,
       COALESCE(c.day_orders,0) AS day_orders,
       COALESCE(c.night_orders,0)>0 AS night_user
FROM experiment_assignment e LEFT JOIN counts c USING(customer_id);
