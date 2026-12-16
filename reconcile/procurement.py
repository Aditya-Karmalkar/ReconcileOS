import csv
import io
from collections import defaultdict
from decimal import Decimal

from pydantic import BaseModel, Field
from typing import Literal

from .db import allocations, pos, receipts, records, vendors
from .rules import key, money, utilization

class VendorRow(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    tax_id: str = Field(min_length=2, max_length=60)
    bank: str = Field(pattern=r"^(\d{4})?$")
    status: Literal["APPROVED","PROHIBITED"]

class PurchaseRow(BaseModel):
    reference: str = Field(min_length=2, max_length=80)
    vendor_tax_id: str
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    status: Literal["OPEN","CLOSED","CANCELLED"]
    sku: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=220)
    unit: str = Field(min_length=1, max_length=30)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    unit_price: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    tax_rate: Decimal | None = Field(default=None,ge=0,le=100,decimal_places=4)

class ReceiptRow(BaseModel):
    reference: str = Field(min_length=2, max_length=80)
    po_reference: str
    sku: str
    status: Literal["POSTED","DRAFT"]
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=4)

MODELS = {"vendors":VendorRow, "pos":PurchaseRow, "receipts":ReceiptRow}

def parse_csv(kind, content):
    if len(content) > 400_000:
        raise ValueError("CSV must be smaller than 400 KB.")
    model = MODELS[kind]
    reader = csv.DictReader(io.StringIO(content), strict=True)
    columns = reader.fieldnames or []
    required = {name for name,field in model.model_fields.items() if field.is_required()}
    if not required <= set(columns) <= set(model.model_fields) or len(columns)!=len(set(columns)):
        raise ValueError("Expected columns: " + ", ".join(model.model_fields))
    valid, errors = [], []
    for index, raw in enumerate(reader, 2):
        if index > 1001:
            raise ValueError("Import at most 1,000 rows at a time.")
        try:
            valid.append(model.model_validate({name:((value or "").strip() or None) if name=="tax_rate"
                                               else (value or "").strip() for name,value in raw.items() if name})
                         .model_dump(mode="json"))
        except ValueError:
            errors.append({"row":index,"message":"Invalid or missing column value."})
    if not valid and not errors:
        raise ValueError("CSV has no data rows.")
    return valid, errors

def prepare_import(s, tenant, kind, rows):
    existing_vendors = {key(row["data"]["tax_id"]):row["id"] for row in records(s, vendors, tenant)}
    existing_pos = {key(row["data"]["reference"]):row for row in records(s,pos,tenant)}
    identities = set()
    result = []
    if kind == "vendors":
        for row in rows:
            identity = key(row["tax_id"])
            if not identity or identity in identities or identity in existing_vendors:
                raise ValueError("Vendor tax identifiers must be unique. Bank details require a separate verification process.")
            identities.add(identity)
            result.append({"data":row})
    elif kind == "pos":
        from .rules import valid_date
        grouped = defaultdict(list)
        for row in rows:
            grouped[key(row["reference"])].append(row)
        for reference, group in grouped.items():
            first = group[0]
            master = existing_vendors.get(key(first["vendor_tax_id"]))
            header = ("reference","vendor_tax_id","currency","date","status")
            if (not reference or reference in existing_pos or not master or not valid_date(first["date"])
                or any(any(row[k] != first[k] for k in header) for row in group)):
                raise ValueError("POs require a new reference, existing vendor and consistent headers.")
            lines = [{field:row[field] for field in ("sku","description","unit","quantity","unit_price")}
                     for row in group]
            for line, row in zip(lines,group,strict=True):
                if row.get("tax_rate") not in (None,""):
                    line["tax_rate"] = row["tax_rate"]
            skus = {key(line["sku"]) for line in lines}
            if len(skus) != len(lines) or "" in skus:
                raise ValueError("PO lines must have unique SKUs.")
            result.append({"vendor":master,"data":{**{k:first[k] for k in header if k != "vendor_tax_id"},"lines":lines}})
    else:
        existing = {(key(row["data"]["reference"]),row["po"],key(row["data"]["sku"]))
                    for row in records(s,receipts,tenant)}
        for row in rows:
            po = existing_pos.get(key(row["po_reference"]))
            identity = (key(row["reference"]),po["id"] if po else "",key(row["sku"]))
            if (not identity[0] or not po or identity in existing or identity in identities
                or not any(key(line["sku"]) == identity[2] for line in po["data"]["lines"])):
                raise ValueError("Receipts require a new receipt line and an existing PO SKU.")
            identities.add(identity)
            result.append({"po":po["id"],"data":row})
    return result

def balances(s, tenant):
    ledger = records(s, allocations, tenant)
    receiving = records(s, receipts, tenant)
    used = utilization(ledger)
    orders = records(s, pos, tenant)
    for po in orders:
        for line in po["data"]["lines"]:
            qty, net = used[(po["id"],line["sku"])]
            ordered = Decimal(line["quantity"])
            received = sum((Decimal(row["data"]["quantity"]) for row in receiving
                            if row["po"] == po["id"] and row["data"]["status"] == "POSTED"
                            and key(row["data"]["sku"]) == key(line["sku"])), Decimal(0))
            authorized = ordered * Decimal(line["unit_price"])
            line.update(received=str(received), allocated_quantity=str(qty), allocated_net=str(net),
                        authorized_net=str(authorized), remaining_quantity=str(ordered-qty),
                        remaining_net=str(authorized-net))
            if "tax_rate" in line:
                line["authorized_tax"] = str(money(authorized*Decimal(line["tax_rate"])/100))
        po["allocations"] = [row for row in ledger if row["po"] == po["id"]]
    return orders

