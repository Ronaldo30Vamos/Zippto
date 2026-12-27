-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT count(*) AS delivered_orders FROM orders WHERE status = 'DELIVERED';


-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
-- Delivered orders only. A refund is counted against the city and period of its
-- original order (refund_amount sits on the order row; see 06_build_orders.sql).
SELECT
    rank() OVER (ORDER BY sum(gmv - refund_amount) DESC) AS rank,
    city,
    round(sum(gmv), 2)                AS gmv,
    round(sum(refund_amount), 2)      AS refunds,
    round(sum(gmv - refund_amount), 2) AS net_gmv
FROM orders
WHERE status = 'DELIVERED' AND since_launch
GROUP BY city
ORDER BY rank;

-- Q3: Share of orders since launch that are night orders (%).
-- Delivered orders only; night = placed 00:00 to 03:59 IST.
SELECT
    count(*) FILTER (WHERE is_night)               AS night_orders,
    count(*)                                       AS all_orders,
    round(100.0 * count(*) FILTER (WHERE is_night) / count(*), 2) AS night_share_pct
FROM orders
WHERE status = 'DELIVERED' AND since_launch;

-- Q4: Average order value (GMV) of night orders and of day orders since launch.
SELECT
    CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
    count(*)             AS orders,
    round(avg(gmv), 2)   AS aov_gmv
FROM orders
WHERE status = 'DELIVERED' AND since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q5: On-time % (delivered within the promised minutes), night and day, since launch.
-- On time = delivered_minutes <= promised_minutes. Delivered orders only,
-- because cancelled orders have no delivery time.
SELECT
    CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
    count(*)                                         AS orders,
    count(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders,
    round(100.0 * count(*) FILTER (WHERE delivered_minutes <= promised_minutes) / count(*), 2) AS on_time_pct
FROM orders
WHERE status = 'DELIVERED' AND since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q6: Contribution margin per order, night and day, since launch.
-- Definition from questions.md: net revenue after discounts, minus rider cost,
-- packaging and night store cost (including store-nights with no orders).
-- Refunds are NOT part of this definition, so margin_per_order is before refunds.
-- The after-refund figure is shown next to it because it is what the CFO sees.
-- Build-up and decisions: sql/unit_economics/.
SELECT
    CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
    count(*)                                  AS orders,
    round(avg(margin_before_refund), 2)       AS margin_per_order,
    round(avg(margin_after_refund), 2)        AS margin_per_order_after_refunds
FROM order_econ
GROUP BY is_night
ORDER BY is_night DESC;

-- Q7: Which city has the most negative contribution margin per night order?
-- Same margin as Q6 (before refunds), night orders only, ranked worst first.
SELECT
    rank() OVER (ORDER BY avg(margin_before_refund)) AS worst_rank,
    city,
    count(*)                            AS night_orders,
    round(avg(margin_before_refund), 2) AS margin_per_night_order,
    round(avg(margin_after_refund), 2)  AS margin_per_night_order_after_refunds
FROM order_econ
WHERE is_night
GROUP BY city
ORDER BY worst_rank;

-- Q8: Night repeat rate: of customers with at least one night order since launch,
-- what % placed 2 or more? Delivered night orders only.
WITH per_customer AS (
    SELECT customer_id, count(*) AS night_orders
    FROM orders
    WHERE status = 'DELIVERED' AND since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    count(*)                                   AS night_customers,
    count(*) FILTER (WHERE night_orders >= 2)  AS repeat_customers,
    round(100.0 * count(*) FILTER (WHERE night_orders >= 2) / count(*), 2) AS night_repeat_rate_pct
FROM per_customer;

-- Q9: Refund rate (refunded GMV as % of GMV), night and day, since launch.
-- Refund counted in the period of its original order; delivered orders only.
SELECT
    CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
    round(sum(gmv), 2)                              AS gmv,
    round(sum(refund_amount), 2)                    AS refunded_gmv,
    round(100.0 * sum(refund_amount) / sum(gmv), 2) AS refund_rate_pct
FROM orders
WHERE status = 'DELIVERED' AND since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q10: How many duplicate order rows did you remove?
-- Computed straight from the raw file: every row beyond the first for an order_id
-- is a duplicate. This is independent of the cleaning pipeline, and the runner checks
-- it equals the 3,702 rows removed in cleaning step 03 (outputs/dq_log.csv).
-- {raw_dir} is filled in by pipeline/run_economics.py.
SELECT
    count(*)                       AS raw_rows,
    count(DISTINCT order_id)       AS distinct_order_ids,
    count(*) - count(DISTINCT order_id) AS duplicate_rows_removed
FROM read_csv('{raw_dir}/orders.csv', all_varchar = true, header = true);


-- Q11: How many raw rows have timestamps stamped in UTC?
-- UTC timestamps end in "Z" (ISO format); app timestamps have no zone marker.
-- Counted on the raw file before any cleaning, duplicates included.
-- {raw_dir} is filled in by pipeline/run_economics.py.
SELECT
    count(*) FILTER (WHERE created_at LIKE '%Z')           AS utc_rows,
    count(*) FILTER (WHERE source_system = 'legacy_pos')   AS legacy_pos_rows
FROM read_csv('{raw_dir}/orders.csv', all_varchar = true, header = true);

-- Q12: Experiment. Night orders per ASSIGNED user since launch, free-delivery
-- group vs control group, and the % lift.
-- The denominator is every assigned user (experiment_assignment), including the
-- many who never ordered at night, because the offer was given to all of them.
-- Dividing by only the users who ordered would hide the effect on how many
-- people order at all. Night orders = delivered, placed 00:00 to 03:59 IST.
-- Significance and confidence intervals are in outputs/experiment.md (the experiment).
WITH per_user AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        count(o.order_id) AS night_orders
    FROM experiment_assignment AS e
    LEFT JOIN orders AS o
           ON o.customer_id = e.customer_id
          AND o.is_night
          AND o.since_launch
          AND o.status = 'DELIVERED'
    GROUP BY e.customer_id, e.experiment_group
),
by_group AS (
    SELECT
        experiment_group,
        count(*)                          AS assigned_users,
        sum(night_orders)                 AS night_orders,
        sum(night_orders) * 1.0 / count(*) AS night_orders_per_user
    FROM per_user
    GROUP BY experiment_group
)
SELECT
    max(CASE WHEN experiment_group = 'free_delivery' THEN assigned_users END)        AS free_users,
    max(CASE WHEN experiment_group = 'control'       THEN assigned_users END)        AS control_users,
    max(CASE WHEN experiment_group = 'free_delivery' THEN night_orders END)          AS free_night_orders,
    max(CASE WHEN experiment_group = 'control'       THEN night_orders END)          AS control_night_orders,
    printf('%.4f', max(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END)) AS free_per_user,
    printf('%.4f', max(CASE WHEN experiment_group = 'control'       THEN night_orders_per_user END)) AS control_per_user,
    round(100.0 * (max(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END)
                 / max(CASE WHEN experiment_group = 'control'       THEN night_orders_per_user END) - 1), 2) AS lift_pct
FROM by_group;