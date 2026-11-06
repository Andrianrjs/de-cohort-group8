-- One row per address. Reads bronze.shipping_details only.
--
-- Fixes (data dictionary #16): the table is mostly personal data. Only
-- address_id and country are selected; street_address, city, state, zip and
-- phone never leave bronze (L10). country is already clean: 6 values, no blanks.

SELECT
    address_id,
    country
FROM {{ source('bronze', 'shipping_details') }}
