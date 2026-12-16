import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from rapidfuzz.fuzz import ratio

D = Decimal
ZERO = D("0")

def money(value):
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)

def key(value):
    return re.sub(r"[^a-z0-9]", "", (value or "").casefold())

def valid_date(value):
    try:
        date.fromisoformat(value or "")
        return True
    except ValueError:
        return False

def compare_dates(a, b):
    if not valid_date(a) or not valid_date(b):
        return 9999
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)

def choose_vendor(inv, vendors, check):
    name, tax = key(inv["vendor"]), key(inv["tax_id"])
    named = [v for v in vendors if name and name == key(v["data"]["name"])]
    registered = [v for v in vendors if tax and tax == key(v["data"]["tax_id"])]
    if len(named) == 1 and named == registered:
        vendor = named[0]
        data = vendor["data"]
        check("VENDOR_STATUS", data["status"] == "APPROVED", "BLOCKED",
              "Verify vendor approval status.", "APPROVED", data["status"])
        if inv["bank"] is not None or "bank" in inv["evidence"]:
            check("BANK_DETAILS", bool(inv["bank"]) and inv["bank"] == data.get("bank"), "REVIEW_REQUIRED",
                  "Verify the bank details through an independent trusted channel.",
                  data.get("bank"), inv["bank"])
        return vendor
    hints = sorted(((ratio(name, key(v["data"]["name"])), v["data"]["name"]) for v in vendors),
                   reverse=True)
    hint = hints[0][1] if hints and hints[0][0] >= 70 else None
    if any(v["data"]["status"] != "APPROVED" for v in named + registered):
        check("PROHIBITED_VENDOR", False, "BLOCKED", "Resolve the prohibited vendor identity.")
    elif named or registered or hint:
        check("VENDOR_IDENTITY", False, "REVIEW_REQUIRED", "Verify the vendor name and tax ID independently.",
              hint or (named or registered)[0]["data"]["name"], inv["vendor"])
    else:
        check("VENDOR_UNKNOWN", False, "ON_HOLD", "Confirm the vendor against the approved master.")
    return None

def utilization(allocations):
    used = defaultdict(lambda: [ZERO, ZERO])
    for row in allocations:
        qty_net = used[(row["po"], row["line"])]
        qty_net[0] += D(row["quantity"])
        qty_net[1] += D(row["net"])
    return used

def candidates_for(inv, orders, used):
    rows = []
    invoice_skus = {key(line["sku"]) for line in inv["lines"] if line["sku"]}
    for po in orders:
        data = po["data"]
        if data["status"] != "OPEN":
            continue
        lines = {key(line["sku"]):line for line in data["lines"]}
        overlap = invoice_skus & lines.keys()
        score_sku = int(45 * len(overlap) / max(1, len(invoice_skus)))
        description = max((ratio(key(i["description"]),key(p["description"])) for i in inv["lines"]
                           for p in data["lines"]), default=0)
        quantities = bool(overlap) and all(
            D(i["quantity"]) <= D(lines[key(i["sku"])]["quantity"]) - used[(po["id"],lines[key(i["sku"])]["sku"])][0]
            for i in inv["lines"] if i["quantity"] and key(i["sku"]) in overlap)
        remaining = sum((D(line["quantity"])*D(line["unit_price"])-used[(po["id"],line["sku"])][1]
                         for line in data["lines"]), ZERO)
        basis = {
            "SKU overlap":score_sku, "Description similarity":int(description * .15),
            "Currency":15 if inv["currency"] == data["currency"] else 0,
            "Open quantity":10 if quantities else 0,
            "Remaining net value":10 if inv["subtotal"] is not None and remaining >= D(inv["subtotal"]) else 0,
            "Order date":5 if valid_date(inv["date"]) and valid_date(data["date"]) and data["date"] <= inv["date"] else 0,
        }
        rows.append({"id":po["id"],"reference":data["reference"],"score":sum(basis.values()),"basis":basis,
                     "remaining_net":str(remaining)})
    return sorted(rows, key=lambda row:(-row["score"], row["reference"]))[:10]

def fingerprint(inv):
    def decimal(value):
        return str(D(value).normalize()) if value is not None else ""
    return sorted((key(line["sku"]),key(line["unit"]),decimal(line["quantity"]),
                   decimal(line["unit_price"]),decimal(line["net"])) for line in inv["lines"])

def apply_charge_defaults(invoice, policy):
    fields = ("subtotal","tax","gross")
    evidence = invoice["evidence"]
    issues = invoice.get("extraction_issues", {})
    missing = [field for field in ("freight","other") if invoice[field] is None and field not in issues]
    if not policy["data"].get("allow_omitted_zero_charges") or not missing or not invoice["approval_evidence"]:
        return
    if any(invoice[field] is None or field not in evidence or field in issues for field in fields):
        return
    evidence_fields = ("quantity","unit_price","discount","net")
    if not invoice["lines"] or any(line[field] is None or f"lines.{index}.{field}" not in evidence
                                     for index,line in enumerate(invoice["lines"]) for field in evidence_fields):
        return
    if (sum((D(line["net"]) for line in invoice["lines"]),ZERO) != D(invoice["subtotal"])
        or any(money(D(line["quantity"])*D(line["unit_price"])-D(line["discount"])) != D(line["net"])
               for line in invoice["lines"])):
        return
    known_charges = sum(D(invoice[field] or "0") for field in ("freight","other"))
    if D(invoice["gross"]) != D(invoice["subtotal"]) + D(invoice["tax"]) + known_charges:
        return
    for field in missing:
        invoice[field] = "0.00"
        evidence[field] = {"page":evidence["gross"]["page"],"box":None,"method":"policy_zero_after_reconciliation",
                           "text":"Gross equals subtotal plus tax and all printed charges. Policy permits an omitted zero charge.",
                           "references":list(fields)+[name for name in ("freight","other") if name not in missing]}

def evaluate(inv, vendor_records, orders, receipts, allocated, prior, attempts, policy, confirmed=None):
    findings, entries = [], []
    p = policy["data"]
    tolerance = D(p["tolerance"])

    def check(code, ok, severity, action, expected=None, actual=None, variance=None, line=None):
        findings.append({"code":code,"status":"PASS" if ok else "FAIL","severity":severity,
                         "action":None if ok else action,
                         "expected":str(expected) if expected is not None else None,
                         "actual":str(actual) if actual is not None else None,
                         "variance":str(variance) if variance is not None else None,"line":line})

    if attempts:
        check("DUPLICATE_FILE", False, "BLOCKED", "Compare the original upload and recorded decision.",
              attempts[0]["id"])
    if inv["kind"] != "invoice":
        check("UNSUPPORTED_DOCUMENT", False, "ON_HOLD", "Upload one supported invoice per PDF.",
              "invoice", inv["kind"])
    required = ("number","date","vendor","tax_id","currency","subtotal","freight","other","tax","gross")
    missing = [field for field in required if inv[field] is None or field not in inv["evidence"]]
    issues = inv.get("extraction_issues",{})
    if not inv["lines"]:
        issues = {**issues,"lines":"No line-item structure was verified in this document."}
    if inv["date"] and not valid_date(inv["date"]):
        issues = {**issues,"date":"The invoice date format is unsupported or the date is invalid."}
    for field in sorted(set(missing) | issues.keys()):
        check("FIELD_"+field.upper(),False,"ON_HOLD","Upload a corrected invoice with an unambiguous "+field.replace("_"," ")+".",
              "A verified source value",inv.get(field))
        source = inv["evidence"].get(field)
        findings[-1].update(field=field,explanation=issues.get(field,"This field was not found in a supported source layout."),
                            source=source,method=source.get("method") if source else "not_found")
    line_fields = ("sku","description","unit","quantity","unit_price","discount","rate","tax","net","gross")
    for index,line_item in enumerate(inv["lines"]):
        for field in line_fields:
            path = f"lines.{index}.{field}"
            if line_item[field] is None or path not in inv["evidence"]:
                check("ITEM_"+field.upper(),False,"ON_HOLD","Supply the missing line-item "+field.replace("_"," ")+".",
                      "A verified line-item value",line_item[field],line=line_item["sku"])
                findings[-1].update(field=path,explanation="This item field lacks independent source evidence.",
                                    source=inv["evidence"].get(path),method="not_found")
    sufficient = (not missing and bool(inv["lines"]) and key(inv["number"])
                  and valid_date(inv["date"]) and inv["approval_evidence"] and not issues)
    check("VERIFIED_FIELDS", bool(sufficient), "ON_HOLD", "Supply a readable invoice with verified fields.",
          "Verified identity, dates, amounts and line items", ", ".join(missing) or inv["provider"])
    vendor = choose_vendor(inv, vendor_records, check)
    if vendor is None and findings[-1]["code"]!="PROHIBITED_VENDOR":
        findings[-1]["explanation"] = ("The supplier name or tax ID is missing from the document." if not inv["vendor"] or not inv["tax_id"] else
                                        "The supplier name and tax ID do not identify a unique approved master record.")
    if vendor and inv["number"]:
        for original in prior:
            other = original["extraction"]
            if key(other["number"]) == key(inv["number"]):
                check("DUPLICATE_IDENTITY", False, "BLOCKED", "Inspect the earlier invoice with this vendor and number.",
                      original["id"], inv["number"])
                continue
            if (inv["gross"] is not None and other["gross"] is not None and inv["lines"]
                and inv["currency"] == other["currency"] and D(inv["gross"]) == D(other["gross"])
                and compare_dates(inv["date"], other["date"]) <= 2
                and fingerprint(inv) == fingerprint(other)
                and (not inv["po"] or not other["po"] or key(inv["po"]) == key(other["po"]))):
                check("SUSPECTED_DUPLICATE", False, "REVIEW_REQUIRED",
                      "Compare matching line items, currency, gross amount and invoice date before processing.",
                      original["id"], inv["number"])

    vendor_orders = [po for po in orders if vendor and po["vendor"] == vendor["id"]]
    used = utilization(allocated)
    candidates = candidates_for(inv, vendor_orders, used)
    exact = [po for po in vendor_orders if inv["po"] and key(inv["po"]) == key(po["data"]["reference"])]
    selected = next((po for po in vendor_orders if po["id"] == confirmed), None) if confirmed else None
    po = selected or (exact[0] if len(exact) == 1 else None)
    check("PO_REFERENCE", po is not None, "REVIEW_REQUIRED", "Confirm a purchase order candidate.",
          "A unique vendor PO", inv["po"])
    if not po:
        findings[-1]["explanation"] = ("PO lookup is blocked until the vendor is verified." if not vendor else
                                       "No unique purchase order matches the printed reference for this vendor.")
    if po:
        status = po["data"]["status"]
        check("PO_STATUS", status == "OPEN", "BLOCKED" if status == "CANCELLED" else "ON_HOLD",
              "Ask procurement to confirm the purchase order status.", "OPEN", status)

    if inv["currency"]:
        expected = po["data"]["currency"] if po else p["currency"]
        check("CURRENCY", inv["currency"] == expected == p["currency"], "REVIEW_REQUIRED",
              "Resolve invoice, PO and policy currency differences.", expected, inv["currency"])
    if not sufficient:
        return complete(findings, entries, candidates, vendor, po)

    amounts = {field:D(inv[field]) for field in ("subtotal","freight","other","tax","gross")}
    check("NONNEGATIVE_TOTALS", min(amounts.values()) >= ZERO, "BLOCKED", "Review negative amounts as a credit note.")
    check("APPROVAL_CAP", amounts["gross"] <= D(p["approval_cap"]), "REVIEW_REQUIRED",
          "Escalate the invoice to finance.", p["approval_cap"], amounts["gross"])
    if po:
        freight_limit = D(po["data"].get("freight", "0"))
        # Charges are disabled unless cumulative charge allocation is supported.
        check("FREIGHT", amounts["freight"] == ZERO, "REVIEW_REQUIRED",
              "Ask the supplier for a corrected invoice or procurement authorization.",
              ZERO, amounts["freight"], amounts["freight"])
        check("OTHER_CHARGES", amounts["other"] == ZERO, "REVIEW_REQUIRED",
              "Ask procurement to review additional charges.", ZERO, amounts["other"], amounts["other"])
        if freight_limit:
            check("AUTHORIZED_CHARGE_LEDGER", False, "REVIEW_REQUIRED", "Review this PO's freight authorization.")
    calculated_net, calculated_tax = ZERO, ZERO
    po_lines = {key(line["sku"]):line for line in po["data"]["lines"]} if po else {}
    claims = defaultdict(lambda: [ZERO, ZERO])
    tax_rates = set()
    for index, line in enumerate(inv["lines"]):
        label = line["sku"] or str(index + 1)
        fields = ("sku","description","unit","quantity","unit_price","discount","rate","tax","net","gross")
        complete_line = all(line[field] is not None and f"lines.{index}.{field}" in inv["evidence"] for field in fields)
        check("LINE_EVIDENCE", complete_line, "ON_HOLD", "Supply complete line-item evidence.", line=label)
        if not complete_line:
            continue
        qty, unit, discount, rate, tax, net, gross = (D(line[field]) for field in fields[3:])
        check("LINE_DOMAIN", qty > ZERO and min(unit,discount,rate,tax,net,gross) >= ZERO and rate <= D("100"),
              "BLOCKED", "Correct invalid quantities, rates or amounts.", line=label)
        check("DISCOUNT", discount == ZERO, "REVIEW_REQUIRED", "Verify the line discount with procurement.",
              ZERO, discount, discount, label)
        expected_net = money(qty * unit - discount)
        expected_tax = money(expected_net * rate / D("100"))
        tax_rates.add(rate)
        calculated_net += expected_net
        calculated_tax += expected_tax
        for code, expected, actual in (("LINE_NET",expected_net,net),("LINE_TAX",expected_tax,tax),
                                       ("LINE_GROSS",money(expected_net + expected_tax),gross)):
            check(code, abs(actual - expected) <= tolerance, "REVIEW_REQUIRED", "Correct the line arithmetic.",
                  expected, actual, actual-expected, label)
        if not po:
            continue
        authorized = po_lines.get(key(line["sku"]))
        if not authorized:
            check("PO_LINE", False, "REVIEW_REQUIRED", "Confirm the PO line for this SKU.", line=label)
            continue
        check("UNIT_OF_MEASURE", key(line["unit"]) == key(authorized["unit"]), "REVIEW_REQUIRED",
              "Verify the invoice and PO units.", authorized["unit"], line["unit"], line=label)
        price = D(authorized["unit_price"])
        variance = qty * (unit - price)
        threshold = min(abs(qty*price*D(p["price_percent"])/D("100")), D(p["price_cap"]))
        check("UNIT_PRICE", abs(variance) <= threshold, "REVIEW_REQUIRED", "Escalate the unit price difference.",
              price, unit, variance, label)
        if "tax_rate" in authorized:
            expected_rate = D(authorized["tax_rate"])
            check("PO_TAX_RATE",rate==expected_rate,"REVIEW_REQUIRED","Reconcile the invoice and PO tax rates.",
                  expected_rate,rate,rate-expected_rate,label)
        claims[authorized["sku"]][0] += qty
        claims[authorized["sku"]][1] += max(expected_net, net)

    charges = amounts["freight"] + amounts["other"]
    if charges and len(tax_rates) == 1:
        calculated_tax += money(charges * next(iter(tax_rates)) / D("100"))
    for code, expected, actual in (("SUBTOTAL",calculated_net,amounts["subtotal"]),
                                   ("TAX_TOTAL",calculated_tax,amounts["tax"]),
                                   ("GRAND_TOTAL",money(calculated_net+charges+calculated_tax),amounts["gross"])):
        check(code, abs(actual - expected) <= tolerance, "REVIEW_REQUIRED", "Request corrected invoice totals.",
              expected, actual, actual-expected)

    for sku, (quantity, net) in claims.items():
        authorized = po_lines[key(sku)]
        ordered, price = D(authorized["quantity"]), D(authorized["unit_price"])
        earlier_qty, earlier_net = used[(po["id"], sku)]
        received = sum((D(row["data"]["quantity"]) for row in receipts
                        if row["po"] == po["id"] and key(row["data"]["sku"]) == key(sku)
                        and row["data"]["status"] == "POSTED"), ZERO)
        ordered_left, received_left, net_left = ordered-earlier_qty, received-earlier_qty, ordered*price-earlier_net
        check("PO_QUANTITY", quantity <= ordered_left, "BLOCKED", "Reduce quantity to the remaining PO capacity.",
              ordered_left, quantity, quantity-ordered_left, sku)
        check("PO_NET_VALUE", net <= net_left, "BLOCKED", "Reduce the net invoice amount or amend the PO.",
              net_left, net, net-net_left, sku)
        check("GOODS_RECEIPT", quantity <= received_left, "ON_HOLD", "Request a posted goods receipt from procurement.",
              received_left, quantity, quantity-received_left, sku)
        entries.append({"po":po["id"],"line":sku,"quantity":str(quantity),"net":str(net)})
    return complete(findings, entries, candidates, vendor, po)

def complete(findings, entries, candidates, vendor, po):
    failed = [rule for rule in findings if rule["status"] == "FAIL"]
    outcome = next((severity for severity in ("BLOCKED","ON_HOLD","REVIEW_REQUIRED")
                    if any(rule["severity"] == severity for rule in failed)), "APPROVED")
    return {"outcome":outcome,"rules":findings,"reason_codes":list(dict.fromkeys(rule["code"] for rule in failed)),
            "actions":list(dict.fromkeys(rule["action"] for rule in failed)),
            "vendor_id":vendor["id"] if vendor else None,"po_id":po["id"] if po else None,
            "candidates":candidates,"entries":entries if outcome == "APPROVED" else []}

