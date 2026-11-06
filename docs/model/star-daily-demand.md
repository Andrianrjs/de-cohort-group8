# Star schema: daily demand

The table the ML team asked for: units sold per product, per country, per day,
to forecast demand so sellers can stock up before the busy season.

## 1. Business process

**Selling products:** a customer's order is paid and its lines are shipped.
Each order line is one measurement event.

## 2. Grain

**One row per product, per delivery country, per day.**

## 3. Dimensions

| Dimension | Key | Attributes | Comes from |
| --- | --- | --- | --- |
| `dim_product` | `p_id` | product name, category id, current price, review count, average rating | `product`, and its reviews aggregated per product |
| `dim_country` | `country` | number of customers | the default delivery address: `customer_shipping` / `shipping_details` |
| `dim_date` | `date_day` | day of week, ISO week, month, quarter, year, is_weekend | generated calendar, first to last order day |

**Keys are the source identifiers** (decided in L05), not surrogate keys: there
is one source, and `p_id`, the country name and the date are stable. The grain
test is then a uniqueness test on `(p_id, country, order_date)`, the columns the
grain names.

**Country means the delivery country,** not the customer's billing country:
demand is forecast where the stock has to go. This is why the shipping tables
must be ingested from L03 onwards.

## 4. Facts

| Fact | Definition | Additive? |
| --- | --- | --- |
| `units_sold` | Sum of quantities on order lines | Yes, across every dimension |
| `revenue` | Sum of quantity × unit price paid, in EUR | Yes, across every dimension |
| `order_count` | Number of distinct orders containing the product | **No**: one order can contain several products, so summing across products double counts |

## Sketch

```mermaid
erDiagram
  FCT_DAILY_DEMAND }o--|| DIM_PRODUCT : "p_id"
  FCT_DAILY_DEMAND }o--o| DIM_COUNTRY : "country"
  FCT_DAILY_DEMAND }o--|| DIM_DATE : "order_date = date_day"

  FCT_DAILY_DEMAND {
    string p_id FK
    string country FK
    date order_date FK
    int units_sold
    numeric revenue
    int order_count
  }
  DIM_PRODUCT {
    string p_id PK
    string product_name
    int category_id
    numeric price
    int n_reviews
    numeric avg_rating
    boolean has_rating_above_four
  }
  DIM_COUNTRY {
    string country PK
    int n_customers
  }
  DIM_DATE {
    date date_day PK
    int year
    int quarter
    int month
    int iso_week
    int day_of_week
    boolean is_weekend
  }
```

## Open questions for L05, and what L05 decided

- **Which date?** Order date or shipping date. We use the order date: it is
  when demand happens. *L05: order date.*
- **Which orders count?** Cancelled or refunded orders must be excluded, and
  duplicate orders removed in silver first, or units sold will be overstated.
  *L05: twin orders are removed in `int_orders_deduplicated` (data dictionary
  #1). No table we ingest records a cancellation or refund, so none is
  excluded yet.*
- **Seller:** not a dimension at this grain until we confirm the order line
  records which seller sold the product.
- **Days with no sales:** the ML team will probably need a zero row for each
  product × country × day with no sales; the fact table as sketched only has
  rows where something sold. *L05: kept that way. Every product × country ×
  day would be 286 million rows, nearly all zero; the ML team fills the gaps
  when it reads.*
- **Orders with no known country** *(found in L05)*: 78 orders come from
  buyers newer than the address snapshot. They stay in the facts with
  `country` NULL, and a warning test reports them on every build.
