-- Acceptance criterion 11: passwords, card data and addresses never reach
-- silver or gold (GDPR, docs/architecture.md). Lists any column in the two
-- datasets dbt writes whose name is one of those bronze columns. Staging only
-- selects what it needs, so this fails the day someone adds one by mistake.
--
-- Reads metadata, not models, so dbt would run it first, before the datasets
-- exist on a clean project. These refs make it run after every mart:
-- depends_on: {{ ref('fct_order_items') }}, {{ ref('fct_daily_demand') }}
-- depends_on: {{ ref('dim_product') }}, {{ ref('dim_country') }}, {{ ref('dim_date') }}

{% set forbidden = [
    'pwd', 'password', 'card_no', 'cvv', 'expiry_date', 'billing_address',
    'fname', 'lname', 'email', 'phone', 'street_address', 'city', 'state', 'zip'
] %}

{% for layer in ['silver', 'gold'] %}
SELECT table_schema, table_name, column_name
FROM `{{ target.project }}`.`{{ target.dataset }}_{{ layer }}`.INFORMATION_SCHEMA.COLUMNS
WHERE LOWER(column_name) IN ('{{ forbidden | join("', '") }}')
{% if not loop.last %}UNION ALL{% endif %}
{% endfor %}
