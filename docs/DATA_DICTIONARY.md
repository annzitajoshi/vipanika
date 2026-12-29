# CSV Data Dictionary (Aligned with Section 20.2 & 21)

All templates are located in `data/import_templates/` (headers only) and served by `GET /api/v1/import/templates/{dataset_type}/download`.

| Order | File | Required Columns | Optional Columns | Notes |
| ---: | --- | --- | --- | --- |
| 1 | `business.csv` | `business_code`, `business_name`, `sector`, `location`, `timezone`, `currency`, `opening_days` | `opening_hours`, `region` | Updates active business profile |
| 2 | `suppliers.csv` | `supplier_code`, `name` | `phone`, `email`, `lead_time_days`, `payment_terms` | Optional; auto-created if referenced in purchases |
| 3 | `products.csv` | `sku`, `name`, `category`, `unit`, `cost_price`, `selling_price`, `reorder_level`, `lead_time_days`, `expiry_tracked` | `brand`, `barcode`, `safety_stock`, `shelf_life_days` | `expiry_tracked`: `true/false/yes/no/1/0` |
| 4 | `customers.csv` | `customer_code`, `display_name`, `segment`, `created_at` | `phone`, `email`, `contact_preference` | Use fictional/masked data only |
| 5 | `inventory_opening.csv` | `sku`, `opening_quantity`, `as_of_date`, `unit_cost` | `batch_code`, `expiry_date` | Posts `opening` `InventoryMovement` rows |
| 6 | `purchases.csv` | `purchase_id`, `supplier_code`, `purchased_at`, `status` | `received_at`, `invoice_no`, `notes` | `status`: `draft \| received \| cancelled` |
| 7 | `purchase_items.csv` | `purchase_id`, `sku`, `quantity_received`, `unit_cost` | `batch_code`, `expiry_date` | Adds stock ONLY when parent purchase is `received` |
| 8 | `sales.csv` | `sale_id`, `sold_at`, `customer_code`, `payment_mode`, `status`, `discount_total`, `tax_total` | `invoice_no`, `due_date`, `notes` | `payment_mode`: `cash \| upi \| card \| credit \| split` |
| 9 | `sale_items.csv` | `sale_id`, `sku`, `quantity`, `unit_price`, `discount_amount`, `unit_cost_snapshot` | `tax_amount` | Deducts stock & creates credit charge if `payment_mode=credit` |
| 10 | `inventory_adjustments.csv` | `adjustment_id`, `sku`, `quantity_delta`, `reason`, `occurred_at` | `movement_type`, `unit_cost` | Negative delta allowed for damage/shrinkage |
| 11 | `stock_batches.csv` | `batch_code`, `sku`, `quantity_remaining`, `received_at`, `expiry_date`, `unit_cost` | `quantity_received` | Drives FEFO deduction & near-expiry alerts |
| 12 | `credit_payments.csv` | `payment_id`, `sale_id`, `customer_code`, `amount`, `paid_at` | `payment_mode`, `notes` | Reduces customer credit balance |
| 13 | `expenses.csv` | `expense_id`, `category`, `amount`, `occurred_at`, `note` | — | Operating expenses kept separate from COGS |
| 14 | `business_events.csv` | `event_id`, `name`, `start_date`, `end_date`, `category`, `uplift_assumption` | `event_type`, `region`, `notes` | `uplift_assumption`: decimal fraction (e.g. `0.35` = +35%) |
