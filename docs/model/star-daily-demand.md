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
| `dim_product` | `product_key` | product name, category, current price | `product` (+ its category) |
| `dim_country` | `country_key` | country code, country name, region | the delivery address: `customer_shipping` / `shipping_details` |
| `dim_date` | `date_key` | date, day of week, week, month, quarter, year, is_weekend | generated calendar |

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
  FCT_DAILY_DEMAND }o--|| DIM_PRODUCT : "product_key"
  FCT_DAILY_DEMAND }o--|| DIM_COUNTRY : "country_key"
  FCT_DAILY_DEMAND }o--|| DIM_DATE : "date_key"

  FCT_DAILY_DEMAND {
    int date_key FK
    int product_key FK
    int country_key FK
    int units_sold
    numeric revenue
    int order_count
  }
  DIM_PRODUCT {
    int product_key PK
    string product_name
    string category
    numeric current_price
  }
  DIM_COUNTRY {
    int country_key PK
    string country_code
    string country_name
  }
  DIM_DATE {
    int date_key PK
    date date
    int year
    int month
    int week
    boolean is_weekend
  }
```

## Open questions for L05

- **Which date?** Order date or shipping date. We use the order date: it is
  when demand happens.
- **Which orders count?** Cancelled or refunded orders must be excluded, and
  duplicate orders removed in silver first, or units sold will be overstated.
- **Seller:** not a dimension at this grain until we confirm the order line
  records which seller sold the product.
- **Days with no sales:** the ML team will probably need a zero row for each
  product × country × day with no sales; the fact table as sketched only has
  rows where something sold.
