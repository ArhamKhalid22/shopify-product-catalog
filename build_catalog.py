"""Convert the sample supplier CSV to a Shopify product import and exception log."""

import argparse
import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path


SOURCE_COLUMNS = (
    "Product code", "Name", "Supplier", "Department", "Item SKU",
    "Size", "Colour", "Unit price", "Stock",
)
SHOPIFY_COLUMNS = (
    "Title", "URL handle", "Vendor", "Type", "Published on online store",
    "Status", "SKU", "Option1 name", "Option1 value", "Option2 name",
    "Option2 value", "Price", "Inventory tracker", "Inventory quantity",
    "Continue selling when out of stock", "Requires shipping", "Fulfillment service",
)
TYPES = {
    "tshirt": ("T-Shirts", "Size", "Color"),
    "sweatshirt": ("Sweatshirts", "Size", "Color"),
    "cap": ("Caps", "Color", ""),
    "bag": ("Bags", "Color", ""),
    "bottle": ("Bottles", "Capacity", ""),
}
SIZES = {"s": "S", "small": "S", "m": "M", "medium": "M", "l": "L", "large": "L"}


@dataclass(frozen=True)
class Variant:
    sku: str
    title: str
    vendor: str
    product_type: str
    option_names: tuple[str, str]
    option_values: tuple[str, str]
    price: Decimal
    stock: int

    @property
    def product_details(self):
        return self.title, self.vendor, self.product_type, self.option_names


def normalize(row):
    if None in row or None in row.values():
        raise ValueError("Wrong number of fields")
    values = {column: " ".join(value.split()) for column, value in row.items()}
    for column in ("Product code", "Name", "Supplier", "Department", "Item SKU"):
        if not values[column]:
            raise ValueError(f"Missing {column}")

    handle = values["Product code"].lower()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", handle):
        raise ValueError("Invalid product code")
    sku = re.sub(r"\s*-\s*", "-", values["Item SKU"]).upper()
    if not re.fullmatch(r"[A-Z0-9]+(?:-[A-Z0-9]+)*", sku):
        raise ValueError("Invalid SKU")

    type_key = re.sub(r"[ -]", "", values["Department"].lower())
    if type_key not in TYPES:
        raise ValueError("Unknown department")
    product_type, option1, option2 = TYPES[type_key]
    raw_size = values["Size"].lower()
    color = values["Colour"].title().replace("Grey", "Gray")
    if option1 == "Capacity":
        match = re.fullmatch(r"([1-9][0-9]*)\s*ml", raw_size)
        if not match or color:
            raise ValueError("Expected a capacity in mL and an empty colour")
        options = f"{match[1]} mL", ""
    elif option1 == "Color":
        if not color or raw_size:
            raise ValueError("Expected a colour and an empty size")
        options = color, ""
    else:
        if raw_size not in SIZES or not color:
            raise ValueError("Expected a size of S, M, or L and a colour")
        options = SIZES[raw_size], color

    price = re.sub(r"^(?:USD|\$)\s*", "", values["Unit price"], flags=re.I)
    if not re.fullmatch(r"[0-9]+(?:[.,][0-9]{1,2})?", price):
        raise ValueError("Invalid USD price")
    stock = values["Stock"].lower().removesuffix(" units")
    if not re.fullmatch(r"[0-9]+", stock):
        raise ValueError("Stock must be a nonnegative whole number")

    return handle, Variant(
        sku, values["Name"].title(), values["Supplier"].title(),
        product_type, (option1, option2), options,
        Decimal(price.replace(",", ".")), int(stock),
    )


def prepare_catalog(source):
    products = defaultdict(list)
    seen_skus = {}
    seen_options = {}
    exceptions = []
    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        if reader.fieldnames != list(SOURCE_COLUMNS):
            raise ValueError("Supplier CSV headers must match supplier_export.csv")
        for row in reader:
            line = reader.line_num
            try:
                handle, variant = normalize(row)
            except ValueError as error:
                exceptions.append((line, row.get("Product code"), row.get("Item SKU"), "Excluded", str(error)))
                continue

            previous = seen_skus.get(variant.sku)
            if previous:
                prior_handle, prior_variant, prior_line = previous
                if (handle, variant) != (prior_handle, prior_variant):
                    raise ValueError(f"Conflicting SKU {variant.sku} on lines {prior_line} and {line}")
                exceptions.append((line, handle, variant.sku, "Duplicate", f"Matches line {prior_line}"))
                continue

            option_key = handle, variant.option_values
            if option_key in seen_options:
                raise ValueError(f"Conflicting variant options on lines {seen_options[option_key]} and {line}")
            if products[handle] and products[handle][0].product_details != variant.product_details:
                raise ValueError(f"Inconsistent product details for {handle} on line {line}")
            products[handle].append(variant)
            seen_skus[variant.sku] = handle, variant, line
            seen_options[option_key] = line

    if not products:
        raise ValueError("No valid variants found")
    return products, exceptions


def shopify_rows(products):
    for handle, variants in sorted(products.items()):
        for index, variant in enumerate(variants):
            first = index == 0
            option1, option2 = variant.option_names
            value1, value2 = variant.option_values
            yield (
                variant.title if first else "", handle, variant.vendor if first else "",
                variant.product_type if first else "", "false" if first else "", "draft" if first else "",
                variant.sku, option1 if first else "", value1, option2 if first else "", value2,
                f"{variant.price:.2f}", "shopify", variant.stock, "deny", "true", "manual",
            )


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Supplier CSV")
    parser.add_argument("output_dir", type=Path, help="Directory for the import and exception files")
    args = parser.parse_args()
    try:
        products, exceptions = prepare_catalog(args.source)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        write_csv(args.output_dir / "shopify_products.csv", SHOPIFY_COLUMNS, shopify_rows(products))
        write_csv(
            args.output_dir / "exceptions.csv",
            ("Source line", "Product code", "SKU", "Action", "Reason"), exceptions,
        )
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Could not build catalog. {error}\n")

    variants = sum(len(items) for items in products.values())
    print(f"{len(products)} products, {variants} variants, {len(exceptions)} exceptions")


if __name__ == "__main__":
    main()
