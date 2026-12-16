import csv
import json
from decimal import Decimal as D
from pathlib import Path

import pymupdf

OUT = Path(__file__).parent / "generated"
VENDORS = [
    {"name":"Aster Foundry","tax_id":"DEMO-ASTER","bank":"1402","status":"APPROVED"},
    {"name":"Juniper Components","tax_id":"DEMO-JUNIPER","bank":"9814","status":"APPROVED"},
    {"name":"Cobalt Fabrication","tax_id":"DEMO-COBALT","bank":"3705","status":"APPROVED"},
    {"name":"Northwind Industrial Supplies","tax_id":"DEMO-NORTHWIND","bank":"","status":"APPROVED"},
]
ORDERS = [
    ("PO-4101",0,"10","10"),("PO-4201",1,"20","20"),("PO-4202",1,"30","30"),
    ("PO-4301",2,"100","100"),("PO-4401",0,"30","30"),("PO-4501",2,"10","10"),
    ("PO-4601",2,"10","8"),("PO-4701",0,"20","20"),
    ("PO-DEMO-001",3,"10","10"),
]

def master_rows():
    po, grn = [], []
    for index, (reference, vendor, ordered, received) in enumerate(ORDERS):
        sku, description = ("BRG-001","Industrial bearing") if vendor == 3 else ("BRK-100","Steel support bracket")
        po.append({"reference":reference,"vendor_tax_id":VENDORS[vendor]["tax_id"],"currency":"INR",
                   "date":"2026-10-01","status":"OPEN","sku":sku,"description":description,
                   "unit":"EA","quantity":ordered,"unit_price":"1000","tax_rate":"18" if vendor==3 else ""})
        grn.append({"reference":f"GRN-{400+index}", "po_reference":reference,"sku":sku,
                    "status":"POSTED","quantity":received})
    return {"vendors":VENDORS,"pos":po,"receipts":grn}

def invoice_pdf(number="AST-1042",vendor=0,po="PO-4101",quantity="10",freight="0",
                layout=0,scanned=False,multipage=False,invoice_date="2026-11-08",
                bank=None,gross_override=None,extra=None,line_net_override=None):
    supplier = VENDORS[vendor]
    net = D(quantity) * 1000
    tax = net * D(".18")
    total_tax = (net + D(freight)) * D(".18")
    gross = gross_override or f"{net+D(freight)+total_tax:.2f}"
    labels = (
        ("Invoice Number","Invoice Date","Vendor","Vendor Tax ID","Purchase Order","Subtotal","Tax Total","Grand Total","Item"),
        ("Invoice No","Issued","Supplier","Supplier Tax ID","PO Reference","Net Subtotal","Total Tax","Amount Due","Product"),
        ("Bill Reference","Billing Date","Issued By","Tax Registration","Customer Order","Merchandise Total","GST Total","Invoice Gross","Line Item"),
    )[layout]
    no, issued, vendor_label, tax_id, order, subtotal, taxes, grand, item = labels
    meta = [f"{vendor_label}: {supplier['name']}",f"{tax_id}: {supplier['tax_id']}",
            "Vendor Address: 41 Foundry Road, Sample City",f"Bank Ending: {bank or supplier['bank']}",
            f"{no}: {number}",f"{issued}: {invoice_date}","Due Date: 2026-12-08","Currency: INR"]
    if po:
        meta.append(f"{order}: {po}")
    totals = [f"{subtotal}: {net:.2f}",f"Freight: {freight}","Other Charges: 0",
              f"{taxes}: {total_tax:.2f}",f"{grand}: {gross}"]
    line_net = line_net_override or f"{net:.2f}"
    line = f"{item}: BRK-100 | Steel support bracket | EA | {quantity} | 1000 | 0 | 18 | {tax:.2f} | {line_net} | {net+tax:.2f}"
    doc = pymupdf.open()
    groups = [meta, [line,*totals]] if multipage else [[*meta,line,*totals]]
    for page_number, group in enumerate(groups):
        page = doc.new_page()
        x = (42,60,40)[layout]
        blue = (.08,.16,.24)
        page.draw_rect(pymupdf.Rect(0,0,595,98),color=None,fill=((.93,.96,.98),(.94,.97,.94),(.96,.94,.91))[layout])
        page.insert_text((x,42),supplier["name"].upper(),fontsize=21,fontname="hebo",color=blue)
        page.insert_text((x,70),"TAX INVOICE" if page_number == 0 else "LINE ITEM SCHEDULE",fontsize=14,fontname="hebo",color=blue)
        if layout == 2 and len(group) > 10:
            group = group[4:8]+group[:4]+group[8:]
        for offset, content in enumerate(group):
            y = 133+offset*27
            page.insert_text((x,y),content,fontsize=10.7 if "|" in content else 12,fontname="helv",color=blue)
            page.draw_line((x,y+8),(548,y+8),color=(.86,.88,.90),width=.4)
        if extra:
            page.insert_textbox(pymupdf.Rect(x,630,550,745),extra,fontsize=10)
        page.insert_text((x,790),"FICTIONAL DEMONSTRATION RECORD",fontsize=9,fontname="hebo",color=(.28,.33,.39))
    if scanned:
        raster = pymupdf.open()
        for page in doc:
            image = page.get_pixmap(matrix=pymupdf.Matrix(2.5,2.5),alpha=False)
            target = raster.new_page(width=page.rect.width,height=page.rect.height)
            target.insert_image(target.rect,pixmap=image)
        doc.close()
        doc = raster
    with doc:
        return doc.tobytes(garbage=4,deflate=True,no_new_id=True)

def positioned_invoice(*, verified_identity=True, include_other=True, include_total_tax=True,
                       po="PO-DEMO-001", vendor="Northwind Industrial Supplies", gross="11,800.00",
                       tax_id="DEMO-NORTHWIND"):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((55,65),vendor.upper(),fontname="hebo",fontsize=17)
        page.insert_text((55,85),"Fictional supplier | Pune, Maharashtra, India")
        page.insert_text((235,130),"TAX INVOICE",fontname="hebo",fontsize=15)
        if verified_identity:
            page.insert_text((55,150),f"Vendor Tax ID: {tax_id}")
        for index, value in enumerate(("Invoice: INV-DEMO-001","Invoice date: 14 Dec 2026",
                                       "Due date: 13 Jan 2027",f"PO: {po}","Currency: INR")):
            page.insert_text((385,172+18*index),value)
        columns = [(55,"SKU / Description","BRG-001 / Industrial bearing"),(289,"Qty","10"),
                   (350,"Unit price","1,000.00"),(475,"Net amount","10,000.00")]
        if verified_identity:
            columns.insert(2,(315,"UOM","EA"))
        for x,head,value in columns:
            page.insert_text((x,296),head,fontname="hebo")
            page.insert_text((x,329),value)
        totals = [("Subtotal (INR)","10,000.00"),("Discount","0.00"),("Freight","0.00")]
        if include_other:
            totals.append(("Other charges","0.00"))
        totals += [("CGST (9%)","900.00"),("SGST (9%)","900.00")]
        if include_total_tax:
            totals.append(("Total tax (18%)","1,800.00"))
        totals.append(("Total due (INR)",gross))
        for index,(label,value) in enumerate(totals):
            y = 379+22*index
            page.insert_text((250,y),label)
            page.insert_text((485,y),value)
        page.insert_text((55,610),"Synthetic ReconcileOS demonstration document. Not a payment request.")
        return pdf.tobytes(garbage=4,deflate=True,no_new_id=True)

def samples(include_scan=True):
    result = [
        ("01-valid.pdf","Valid digital invoice","APPROVED",[],invoice_pdf()),
        ("02-missing-po-scan.pdf","Scanned invoice with missing PO","REVIEW_REQUIRED",["PO_REFERENCE"],
         invoice_pdf(number="JUN-218",vendor=1,po=None,layout=1,scanned=True) if include_scan else None),
        ("03-prior-75.pdf","Prior allocation of 75 units","REVIEW_REQUIRED",["APPROVAL_CAP"],
         invoice_pdf(number="COB-751",vendor=2,po="PO-4301",quantity="75",layout=2)),
        ("04-cumulative-30.pdf","30 units against 25 remaining","BLOCKED",["PO_QUANTITY","PO_NET_VALUE"],
         invoice_pdf(number="COB-752",vendor=2,po="PO-4301",quantity="30",layout=2)),
        ("05-original.pdf","Original shipment invoice","APPROVED",[],
         invoice_pdf(number="AST-550",po="PO-4401",multipage=True)),
        ("06-disguised.pdf","Reformatted and renumbered duplicate","REVIEW_REQUIRED",["SUSPECTED_DUPLICATE"],
         invoice_pdf(number="AST-551",po="PO-4401",layout=2)),
        ("07-freight.pdf","Invoice with unauthorized freight","REVIEW_REQUIRED",["FREIGHT"],
         invoice_pdf(number="COB-810",po="PO-4501",vendor=2,layout=2,freight="500")),
        ("08-corrected.pdf","Corrected freight invoice","APPROVED",[],
         invoice_pdf(number="COB-810",po="PO-4501",vendor=2,layout=2)),
        ("09-receipt-short.pdf","Invoice exceeds posted receipts","ON_HOLD",["GOODS_RECEIPT"],
         invoice_pdf(number="COB-912",po="PO-4601",vendor=2,layout=2)),
        ("10-wrong-total.pdf","Incorrect grand total","REVIEW_REQUIRED",["GRAND_TOTAL"],
         invoice_pdf(number="AST-331",po="PO-4701",gross_override="999.99")),
    ]
    return result + [("11-exact-duplicate.pdf","Identical bytes to original shipment","BLOCKED",["DUPLICATE_FILE"],result[4][4]),
                     ("12-corrupt.pdf","Corrupt PDF","UPLOAD_REJECTED",[],b"%PDF-1.7\nbroken"),
                     ("13-northwind-verified.pdf","Northwind invoice with verified identity and unit","APPROVED",[],positioned_invoice()),
                     ("14-northwind-incomplete.pdf","Northwind invoice with missing identity evidence","ON_HOLD",
                      ["FIELD_TAX_ID","ITEM_UNIT"],positioned_invoice(verified_identity=False,include_other=False))]

def generate():
    OUT.mkdir(parents=True,exist_ok=True)
    for kind, rows in master_rows().items():
        with (OUT / f"{kind}.csv").open("w",newline="",encoding="utf-8") as fp:
            writer = csv.DictWriter(fp,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    manifest = []
    for file, label, outcome, reasons, blob in samples():
        (OUT / file).write_bytes(blob)
        references = {"01":["PO-4101"],"02":["PO-4201","PO-4202"],"03":["PO-4301"],
                      "04":["PO-4301"],"05":["PO-4401"],"06":["PO-4401"],"07":["PO-4501"],
                      "08":["PO-4501"],"09":["PO-4601"],"10":["PO-4701"],"11":["PO-4401"],
                      "13":["PO-DEMO-001"],"14":["PO-DEMO-001"]}
        manifest.append({"file":file,"label":label,"outcome":outcome,"reasons":reasons,
                         "po_references":references.get(file[:2],[]),
                         "fixture_setup": {"03-prior-75.pdf":"Default policy holds this document. Demo seed uses a historical INR 100,000 cap.",
                                           "04-cumulative-30.pdf":"Requires seeded prior allocation.",
                                           "06-disguised.pdf":"Upload 05-original.pdf first.",
                                           "08-corrected.pdf":"Submit as a revision of 07-freight.pdf.",
                                           "11-exact-duplicate.pdf":"Upload 05-original.pdf first."}.get(file)})
    (OUT / "manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")

if __name__ == "__main__":
    generate()

