"""Add a start form to F1 so orders can be started from Camunda Tasklist (Processes -> Start process).

Run from desd-marketplace-camunda:   python tools/add_start_form.py
Then deploy:                         python cli.py deploy   (run.sh also deploys on start)

What it does
1. Reads products and customers from marketplace/data/seed.json.
2. Writes forms/form-start-order.form: pick a customer (or Guest) and a quantity per product.
   Hidden expression fields turn the answers into the same start variables cli.py sends:
   basket, loggedIn, customerId, customerName, customerEmail.
3. Links the form to the start event of bpmn/f1-checkout.bpmn (a backup .bak is written first).
Running it again regenerates the form and leaves the BPMN link as it is.
"""
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "marketplace" / "data" / "seed.json"
FORM = ROOT / "forms" / "form-start-order.form"
BPMN = ROOT / "bpmn" / "f1-checkout.bpmn"
FORM_ID = "form-start-order"


def find_records(node, key):
    """Return the first list of dicts in the seed that carry `key` (seed sections may be lists or dicts)."""
    if isinstance(node, dict):
        values = list(node.values())
        if values and all(isinstance(v, dict) and key in v for v in values):
            return values
        for v in values:
            found = find_records(v, key)
            if found:
                return found
    elif isinstance(node, list):
        if node and all(isinstance(v, dict) and key in v for v in node):
            return node
        for v in node:
            found = find_records(v, key)
            if found:
                return found
    return []


def feel_str(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def build_form(products, customers):
    comps = [{"type": "text", "id": "intro",
              "text": "# Start a new order\nChoose who is shopping and how many of each product to put in the basket."}]

    customer_values = [{"label": "Guest (log in or sign up during checkout)", "value": "guest"}]
    customer_values += [{"label": f'{c.get("name", c["email"])} ({c["email"]})', "value": c["email"]} for c in customers]
    comps.append({"type": "select", "id": "customerChoice", "key": "customerChoice", "label": "Customer",
                  "values": customer_values, "defaultValue": "guest", "validate": {"required": True}})

    comps.append({"type": "text", "id": "basketHeading", "text": "### Basket (leave 0 for products you don't want)"})
    for p in products:
        pid = p["productId"]
        label = f'{p.get("name", pid)} ({pid})'
        price = p.get("price", p.get("unitPrice"))
        if isinstance(price, (int, float)):
            label += f" – £{price:.2f}"
        comps.append({"type": "number", "id": f"qty_{pid}", "key": f"qty_{pid}", "label": label,
                      "defaultValue": 0, "validate": {"min": 0, "max": 99}})

    items = ", ".join(f'{{productId: {feel_str(p["productId"])}, quantity: qty_{p["productId"]}}}' for p in products)
    ids = ", ".join(f'{feel_str(c["email"])}: {feel_str(c.get("customerId"))}' for c in customers)
    names = ", ".join(f'{feel_str(c["email"])}: {feel_str(c.get("name", ""))}' for c in customers)

    def expr(key, expression):
        return {"type": "expression", "id": key, "key": key, "expression": expression, "computeOn": "presubmit"}

    comps += [
        expr("basket", f"=[{items}][item.quantity != null and item.quantity > 0]"),
        expr("loggedIn", '=customerChoice != "guest"'),
        expr("customerEmail", '=if customerChoice = "guest" then null else customerChoice'),
        expr("customerId", f"=get value({{{ids}}}, customerChoice)"),
        expr("customerName", f"=get value({{{names}}}, customerChoice)"),
    ]
    return {"id": FORM_ID, "type": "default", "schemaVersion": 16,
            "executionPlatform": "Camunda Cloud", "executionPlatformVersion": "8.10.0",
            "exporter": {"name": "add_start_form.py", "version": "1.0"}, "components": comps}


def link_form(xml):
    if f'formId="{FORM_ID}"' in xml:
        return xml, "already linked"
    m = re.search(r"<bpmn:startEvent\b[^>]*?(/?)>", xml)
    if not m:
        raise SystemExit("No <bpmn:startEvent> found in f1-checkout.bpmn")
    sid = re.search(r'id="([^"]+)"', m.group(0)).group(1)
    form_def = f'<zeebe:formDefinition formId="{FORM_ID}" />'
    if m.group(1) == "/":  # self-closing start event
        open_tag = m.group(0)[:-2].rstrip() + ">"
        new = f"{open_tag}<bpmn:extensionElements>{form_def}</bpmn:extensionElements></bpmn:startEvent>"
        return xml[:m.start()] + new + xml[m.end():], sid
    after = xml[m.end():]
    ext = re.match(r"\s*<bpmn:extensionElements>", after)
    if ext:
        pos = m.end() + ext.end()
        return xml[:pos] + form_def + xml[pos:], sid
    return xml[:m.end()] + f"<bpmn:extensionElements>{form_def}</bpmn:extensionElements>" + xml[m.end():], sid


def main():
    seed = json.loads(SEED.read_text())
    products = find_records(seed, "productId")
    customers = find_records(seed, "email")
    if not products:
        raise SystemExit(f"No products with 'productId' found in {SEED}")

    FORM.write_text(json.dumps(build_form(products, customers), indent=2, ensure_ascii=False))
    print(f"Wrote {FORM.relative_to(ROOT)} ({len(products)} products, {len(customers)} customers)")

    xml = BPMN.read_text()
    new_xml, info = link_form(xml)
    if new_xml != xml:
        shutil.copyfile(BPMN, BPMN.with_suffix(".bpmn.bak"))
        BPMN.write_text(new_xml)
        print(f"Linked {FORM_ID} to start event '{info}' in {BPMN.relative_to(ROOT)} (backup: f1-checkout.bpmn.bak)")
    else:
        print(f"{BPMN.relative_to(ROOT)}: start form {info}")
    print("Next: python cli.py deploy   (or ./run.sh), then Tasklist -> Processes -> Start process")


if __name__ == "__main__":
    main()