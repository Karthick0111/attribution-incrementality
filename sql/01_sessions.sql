-- One row per session: the touchpoint table every attribution model and the
-- incrementality analysis is built on.
--
-- channel      : same channel_group() as ga4-ecommerce-funnel (P1), including
--                the 'Self-referral' bucket for the store's own domain.
-- orders/revenue: reconciled orders from P1 (08_orders_reconciliation.sql):
--                deduplicated on transaction_id, recovering the id from the
--                raw event param when ecommerce.transaction_id is unusable,
--                dropping purchase events with no id at all. Each order is
--                assigned to the session of its first purchase event.
CREATE TEMP FUNCTION channel_group(src STRING, med STRING) AS (
  CASE
    WHEN src IS NULL AND med IS NULL THEN '(not recorded)'
    WHEN src IN ('<Other>', '(data deleted)') OR med IN ('<Other>', '(data deleted)')
      THEN 'Obfuscated in sample'
    WHEN src = '(direct)' AND LOWER(med) IN ('(none)', '(not set)') THEN 'Direct'
    WHEN LOWER(med) = 'organic' THEN 'Organic Search'
    WHEN REGEXP_CONTAINS(LOWER(med), r'^(cpc|ppc|paidsearch)$') THEN 'Paid Search'
    WHEN REGEXP_CONTAINS(LOWER(med), r'^(display|cpm|banner)$') THEN 'Display'
    WHEN LOWER(med) = 'referral'
     AND REGEXP_CONTAINS(LOWER(src), r'(^|\.)googlemerchandisestore\.com$')
      THEN 'Self-referral'
    WHEN LOWER(med) = 'referral' THEN 'Referral'
    WHEN REGEXP_CONTAINS(LOWER(med), r'^e[-_ ]?mail$') THEN 'Email'
    WHEN LOWER(med) = 'affiliate' THEN 'Affiliates'
    ELSE 'Unassigned'
  END
);

WITH ev AS (
  SELECT
    user_pseudo_id,
    (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS ga_session_id,
    event_name,
    event_timestamp,
    PARSE_DATE('%Y%m%d', event_date) AS event_day,
    device.category AS device,
    geo.country AS country,
    geo.region AS region,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'source') AS src,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'medium') AS med,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'campaign') AS campaign,
    ecommerce.transaction_id AS txn_id,
    (SELECT COALESCE(value.string_value, CAST(value.int_value AS STRING))
       FROM UNNEST(event_params) WHERE key = 'transaction_id') AS param_id,
    ecommerce.purchase_revenue_in_usd AS revenue_usd
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN @start_suffix AND @end_suffix
),
sessions AS (
  SELECT
    user_pseudo_id,
    ga_session_id,
    MIN(event_timestamp) AS start_ts,
    MIN(event_day) AS session_date,
    ANY_VALUE(device) AS device,
    ANY_VALUE(country) AS country,
    ANY_VALUE(region) AS region,
    ARRAY_AGG(
      IF(src IS NOT NULL OR med IS NOT NULL, STRUCT(src, med, campaign), NULL)
      IGNORE NULLS ORDER BY event_timestamp LIMIT 1
    )[SAFE_OFFSET(0)] AS sm
  FROM ev
  WHERE ga_session_id IS NOT NULL
  GROUP BY user_pseudo_id, ga_session_id
),
orders AS (
  SELECT
    reconciled_id,
    ARRAY_AGG(STRUCT(user_pseudo_id, ga_session_id) ORDER BY event_timestamp LIMIT 1)[OFFSET(0)] AS s,
    MAX(revenue_usd) AS revenue_usd
  FROM (
    SELECT *,
      CASE
        WHEN txn_id NOT IN ('(not set)', '') THEN txn_id
        WHEN param_id IS NOT NULL AND param_id != '(not set)' THEN param_id
      END AS reconciled_id
    FROM ev
    WHERE event_name = 'purchase' AND ga_session_id IS NOT NULL
  )
  WHERE reconciled_id IS NOT NULL
  GROUP BY reconciled_id
),
session_orders AS (
  SELECT s.user_pseudo_id, s.ga_session_id, COUNT(*) AS orders, SUM(revenue_usd) AS revenue_usd
  FROM orders
  GROUP BY 1, 2
)
SELECT
  se.user_pseudo_id,
  se.ga_session_id,
  se.start_ts,
  se.session_date,
  se.device,
  se.country,
  se.region,
  channel_group(se.sm.src, se.sm.med) AS channel,
  se.sm.campaign AS campaign,
  IFNULL(so.orders, 0) AS orders,
  IFNULL(so.revenue_usd, 0) AS revenue_usd
FROM sessions AS se
LEFT JOIN session_orders AS so
  ON so.user_pseudo_id = se.user_pseudo_id AND so.ga_session_id = se.ga_session_id
