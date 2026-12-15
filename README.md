# Shopify Product Catalog

A data-entry and spreadsheet cleanup project for Fieldline Supply, a fictional outdoor goods supplier. The project converts a messy supplier export into a Shopify product CSV for **50 products and 170 variants**. It includes variant SKUs, USD prices, single-location stock counts, and size, color, or capacity options.

## Project files

| File | Contents |
| --- | --- |
| [Supplier export](supplier_export.csv) | 177 source rows with inconsistent formatting, duplicate records, and incomplete fields. |
| [Shopify product import](shopify_products.csv) | 170 variant rows grouped under 50 product handles. |
| [Exceptions log](exceptions.csv) | Four duplicate records and three excluded records, with source CSV line numbers and reasons. |
| [Catalog builder](build_catalog.py) | A Python script that reproduces the import and exceptions log. |

## Before and after

| Field | Supplier export | Shopify import |
| --- | --- | --- |
| Product name | ` RIDGE TRAIL  TEE ` | `Ridge Trail Tee` |
| SKU | `fl - 001 - s - bk` | `FL-001-S-BK` |
| Size | ` small ` | `S` |
| Price | `$22.50` | `22.50` |
| Stock | `000` | `0` |

The product code becomes the handle. Product details appear on the first row for each handle, and each variant carries its own SKU, option values, price, and quantity. A blank stock count goes to the exceptions log. A recorded zero stays in the catalog. If two rows disagree about the same SKU or option combination, the script stops and identifies the source lines before writing the exports.

## Rebuild or preview

Run with Python 3.9 or later. The script uses the standard library.

```bash
python3 build_catalog.py supplier_export.csv output
```

The script writes both CSVs to `output/`. To check the product file in a single-location Shopify test store, open **Products → Import**, select `shopify_products.csv`, and review the preview. The sample records use draft status and are unpublished. Leave **Overwrite products with matching handles** unchecked for this demo. [Shopify import walkthrough](https://help.shopify.com/en/manual/products/import-export/import-products/)

For stores with multiple locations, Shopify uses a separate inventory CSV for location-level quantities. [Shopify product CSV format](https://help.shopify.com/en/manual/products/import-export/using-csv)
