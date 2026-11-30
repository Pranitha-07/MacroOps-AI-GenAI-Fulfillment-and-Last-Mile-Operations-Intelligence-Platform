# Data validation

Source: synthetic CSVs in `data/`, orders dated 1 to 30 September 2026.

| File | Rows | Columns | Nulls | Duplicate rows | Key ranges |
|---|---|---|---|---|---|
| orders.csv | 100,000 | 10 | 0 | 0 | items 1-17, value 80-2744, delay 0-37.3 min, 100 stores |
| picking.csv | 25,000 | 7 | 0 | 0 | pick 2.0-33.8 min, missing items 0-3, 1,200 pickers |
| delivery.csv | 25,000 | 7 | 0 | 0 | distance 0.5-15 km, assignment delay 1.5-21.6 min, 1,800 riders |
| inventory.csv | 40,000 | 7 | 0 | 0 | variance -18 to 18, accuracy 0-100% |
| workforce.csv | 10,000 | 6 | 0 | 0 | completed 25-75, pending 0-17 |

## Checks that passed
- `delivery_delay_minutes` and `sla_breached` agree with `actual_delivery_time - promised_time`.
- `stock_variance = physical_stock - system_stock` on every row.
- `items_picked + items_missing = item_count` for picked orders.
- Every picking and delivery `order_id` exists in orders, and both files cover the same 25,000 orders.
- `(store_id, sku_id)` is unique in inventory.

## Findings and how they are handled
| Finding | Handling |
|---|---|
| About 90% of orders breach the SLA (very imbalanced) | Reported as is. The model is judged on ROC-AUC and specificity, and uses the base rate as threshold. |
| Cancelled (1,795) and Failed (756) orders still carry delivery times and breach flags | Counted in order volume; excluded from breach rate, delay and model training. |
| `delivery.delivery_time` differs from `orders.actual_delivery_time` (mean gap about 12.5 min) | SLA always uses the orders file. `delivery_time` is not used. |
| Rider assignment is often before picking ends | Treated as parallel work, not an error. |
| Only 3 stockout rows out of 40,000 | Stockout KPIs are near zero; this feature adds almost nothing to the model. |
| 13 picked orders have zero items picked | Kept: all items were missing, which is a valid event. |
| `employee_id` repeats (2,456 ids for 10,000 rows), sometimes across stores and shifts | Each row treated as a work record; per-store totals are used. |
| 10,971 SKU rows (27%) have variance above 10 units | Reported; includes the stockout rows. |
| Only 25% of orders have picking and delivery rows | Cause analysis and the in-flight model use that subset. |
| Inventory and workforce have no date column | Date filters do not apply to them. |

## Cleaning rules applied (`backend/data_loader.py`)
Dates parsed with mixed formats; duplicate or null keys dropped; negative values clipped to 0 (except stock variance). Large values were inspected and kept because they are plausible operations events. No rows were removed from the current files by these rules.
