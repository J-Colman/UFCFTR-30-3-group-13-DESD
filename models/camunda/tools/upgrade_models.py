"""Upgrade the team's F1/F2 models (Web Modeler exports) for this runtime.

Changes, all additive (ids, names and layout of the original elements are kept):
F1  - start event gets a start form (choose Alice / Bob / guest) so orders can be started from Tasklist
    - new service task "Load Catalogue and Basket" (job-load-catalogue) before Browse Products, so every
      browse shows live stock and the current basket
    - Add to basket takes several products at once (dynamic list) and merges repeated products
    - Proceed to Checkout receives a basket table and total (input mappings)
F2  - 'Too many declines?' no longer fails when the first problem is a service outage (declineCount null)
    - Enter Payment Details keeps card data local to the task and only passes on a sandbox token + last 4 digits
    - commission rounded to pence
    - new customer tasks 'View Order Confirmation' (receipt) and 'Order Not Completed' (reason), so every order ends with a clear message
Both - executionPlatformVersion 8.10.0

Auth - 'Account created?' gateway after Create Account, so a rejected sign-up (email already used, short
       password) goes back to the Sign Up form instead of continuing without a customer

Usage (from the repo root):
    python models/camunda/tools/upgrade_models.py
reads models/camunda/tools/original/*.webmodeler.bpmn (the Web Modeler exports) and writes the
executable models into models/camunda/bpmn/.
"""
import pathlib
import sys

from lxml import etree

NS = {"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL", "zeebe": "http://camunda.org/schema/zeebe/1.0",
      "bpmndi": "http://www.omg.org/spec/BPMN/20100524/DI", "dc": "http://www.omg.org/spec/DD/20100524/DC",
      "di": "http://www.omg.org/spec/DD/20100524/DI",
      "modeler": "http://camunda.org/schema/modeler/1.0"}
B, Z = "{%s}" % NS["bpmn"], "{%s}" % NS["zeebe"]
HERE = pathlib.Path(__file__).resolve().parent
ORIGINAL = HERE / "original"
OUT = HERE.parent / "bpmn"


def one(root, xpath):
    r = root.xpath(xpath, namespaces=NS)
    assert len(r) == 1, (xpath, len(r))
    return r[0]


def ext(el):
    e = el.find(B + "extensionElements")
    if e is None:
        e = etree.Element(B + "extensionElements")
        el.insert(0 if el.find(B + "documentation") is None else 1, e)
    return e


def io_mapping(el):
    e = ext(el)
    m = e.find(Z + "ioMapping")
    if m is None:
        m = etree.SubElement(e, Z + "ioMapping")
    return m


def set_outputs(el, outputs):
    m = io_mapping(el)
    for o in m.findall(Z + "output"):
        m.remove(o)
    for target, source in outputs:
        etree.SubElement(m, Z + "output", source=source, target=target)


def add_inputs(el, inputs):
    m = io_mapping(el)
    first_out = m.find(Z + "output")
    for target, source in inputs:
        node = etree.Element(Z + "input", source=source, target=target)
        if first_out is not None:
            first_out.addprevious(node)
        else:
            m.append(node)


def document(el, text):
    d = el.find(B + "documentation")
    if d is None:
        d = etree.Element(B + "documentation")
        el.insert(0, d)
    d.text = text


def drop_unused_errors(root):
    used = set(root.xpath("//@errorRef"))
    for err in root.xpath("bpmn:error", namespaces=NS):
        if err.get("id") not in used:
            root.remove(err)


def flat(s):
    return " ".join(s.split())


def upgrade_f1(src):
    tree = etree.parse(src)
    root = tree.getroot()
    root.set("{%s}executionPlatformVersion" % NS["modeler"], "8.10.0")
    proc = one(root, "//bpmn:process[@id='process-f1-checkout']")

    start = one(proc, "bpmn:startEvent[@id='start-visit-site']")
    etree.SubElement(ext(start), Z + "formDefinition", formId="form-start-shopping")
    document(start, "Start form: choose a demo customer (already logged in) or continue as a guest.")

    # --- new service task between gw-merge-browse and Browse Products
    flow = one(proc, "bpmn:sequenceFlow[@id='flow-cont-1']")
    flow.set("targetRef", "load-catalogue")
    browse = one(proc, "bpmn:userTask[@id='browse-products']")
    browse.find(B + "incoming").text = "flow-load-catalogue"
    task = etree.Element(B + "serviceTask", id="load-catalogue", name="Load Catalogue and Basket")
    document(task, "Worker job-load-catalogue (main.py): live product list with stock, the customer's basket "
                   "and the activity log shown in Browse Products and Add to basket.")
    etree.SubElement(ext(task), Z + "taskDefinition", type="job-load-catalogue")
    etree.SubElement(task, B + "incoming").text = "flow-cont-1"
    etree.SubElement(task, B + "outgoing").text = "flow-load-catalogue"
    browse.addprevious(task)
    new_flow = etree.Element(B + "sequenceFlow", id="flow-load-catalogue", sourceRef="load-catalogue", targetRef="browse-products")
    flow.addnext(new_flow)
    lane = one(proc, "bpmn:laneSet/bpmn:lane[@id='lane-marketplace-platform']")
    etree.SubElement(lane, B + "flowNodeRef").text = "load-catalogue"

    plane = one(root, "//bpmndi:BPMNPlane")
    shape = etree.SubElement(plane, "{%s}BPMNShape" % NS["bpmndi"], id="load-catalogue_di", bpmnElement="load-catalogue")
    etree.SubElement(shape, "{%s}Bounds" % NS["dc"], x="290", y="505", width="100", height="80")
    edge = one(plane, "bpmndi:BPMNEdge[@bpmnElement='flow-cont-1']")
    for wp in edge.findall("{%s}waypoint" % NS["di"]):
        edge.remove(wp)
    for x, y in ((340, 390), (340, 505)):
        etree.SubElement(edge, "{%s}waypoint" % NS["di"], x=str(x), y=str(y))
    e2 = etree.SubElement(plane, "{%s}BPMNEdge" % NS["bpmndi"], id="flow-load-catalogue_di", bpmnElement="flow-load-catalogue")
    for x, y in ((390, 545), (480, 545), (480, 405)):
        etree.SubElement(e2, "{%s}waypoint" % NS["di"], x=str(x), y=str(y))

    # --- Add to basket: merge quantities per product
    add = one(proc, "bpmn:userTask[@id='add-to-basket']")
    add_inputs(add, [("items", "=null")])
    set_outputs(add, [
        ("basket", "=" + flat("""(for lines in [concatenate(if basket = null then [] else basket,
              (if items = null then [] else items)[item != null and item.productId != null])] return
              (for id in distinct values(lines.productId) return
                 {productId: id, quantity: sum(for l in lines[item.productId = id] return
                    if l.quantity = null then 0 else l.quantity)})[item.quantity > 0])[1]""")),
        ("nextStep", "=nextStep")])

    # --- Proceed to Checkout: show the basket
    proceed = one(proc, "bpmn:userTask[@id='proceed-to-checkout']")
    add_inputs(proceed, [
        ("basketView", "=" + flat("""for b in basket return (for p in catalogue[item.productId = b.productId] return
              {product: p.product, producer: p.producer, quantity: b.quantity, unitPrice: p.priceLabel,
               lineTotal: "£" + string(decimal(p.price * b.quantity, 2))})[1]""")),
        ("basketTotal", "=" + flat("""\"£\" + string(decimal(sum(for b in basket return
              (catalogue[item.productId = b.productId].price)[1] * b.quantity), 2))"""))])
    drop_unused_errors(root)
    return tree


def _user_task(proc, tid, name, form_id, incoming, outgoing, doc):
    t = etree.Element(B + "userTask", id=tid, name=name)
    document(t, doc)
    e = ext(t)
    etree.SubElement(e, Z + "userTask")
    etree.SubElement(e, Z + "formDefinition", formId=form_id)
    etree.SubElement(t, B + "incoming").text = incoming
    etree.SubElement(t, B + "outgoing").text = outgoing
    return t


def _shape(plane, el, x, y, w=100, h=80):
    s = etree.SubElement(plane, "{%s}BPMNShape" % NS["bpmndi"], id=f"{el}_di", bpmnElement=el)
    if el.startswith("gw-"):
        s.set("isMarkerVisible", "true")
    etree.SubElement(s, "{%s}Bounds" % NS["dc"], x=str(x), y=str(y), width=str(w), height=str(h))
    return s


def _edge(plane, flow_id, points):
    e = plane.find("bpmndi:BPMNEdge[@bpmnElement='%s']" % flow_id, namespaces=NS)
    if e is None:
        e = etree.SubElement(plane, "{%s}BPMNEdge" % NS["bpmndi"], id=f"{flow_id}_di", bpmnElement=flow_id)
    for wp in e.findall("{%s}waypoint" % NS["di"]):
        e.remove(wp)
    label = e.find("{%s}BPMNLabel" % NS["bpmndi"])     # waypoints must come before the label
    for x, y in points:
        wp = etree.Element("{%s}waypoint" % NS["di"], x=str(x), y=str(y))
        if label is not None:
            label.addprevious(wp)
        else:
            e.append(wp)


def _move_end(plane, el, x, y):
    s = one(plane, "bpmndi:BPMNShape[@bpmnElement='%s']" % el)
    b = s.find("{%s}Bounds" % NS["dc"])
    b.set("x", str(x)); b.set("y", str(y))
    lab = s.find("{%s}BPMNLabel/{%s}Bounds" % (NS["bpmndi"], NS["dc"]))
    if lab is not None:
        lab.set("x", str(x - 20)); lab.set("y", str(y + 43))


def add_outcome_tasks(root, proc):
    """Customer always sees how the order ended: a receipt, or why it was not completed."""
    plane = one(root, "//bpmndi:BPMNPlane")
    # widen pool and lanes by 150 to make room on the right
    for el, extra in (("participant-f2-payment", 150), ("lane-customer", 150), ("lane-marketplace-platform", 150)):
        b = one(plane, "bpmndi:BPMNShape[@bpmnElement='%s']/dc:Bounds" % el)
        b.set("width", str(int(float(b.get("width"))) + extra))
    cust = one(proc, "bpmn:laneSet/bpmn:lane[@id='lane-customer']")

    # --- success: join -> Order Confirmation -> Order placed
    f = one(proc, "bpmn:sequenceFlow[@id='flow-order-confirmed']")
    f.set("targetRef", "order-confirmation")
    end_ok = one(proc, "bpmn:endEvent[@id='end-order-placed']")
    end_ok.find(B + "incoming").text = "flow-order-confirmation"
    t = _user_task(proc, "order-confirmation", "View Order Confirmation", "form-order-confirmation",
                   "flow-order-confirmed", "flow-order-confirmation",
                   "Receipt for the customer: items, amount paid, payment reference, producers notified, earliest fulfilment.")
    end_ok.addprevious(t)
    f.addnext(etree.Element(B + "sequenceFlow", id="flow-order-confirmation", sourceRef="order-confirmation", targetRef="end-order-placed"))
    etree.SubElement(cust, B + "flowNodeRef").text = "order-confirmation"
    _shape(plane, "order-confirmation", 2545, 330)
    _move_end(plane, "end-order-placed", 2697, 352)
    _edge(plane, "flow-order-confirmed", [(2475, 680), (2475, 370), (2545, 370)])
    _edge(plane, "flow-order-confirmation", [(2645, 370), (2697, 370)])

    # --- failure: Release Stock -> Order Not Completed -> Payment failed
    f = one(proc, "bpmn:sequenceFlow[@id='flow-release-stock']")
    f.set("targetRef", "order-not-completed")
    end_bad = one(proc, "bpmn:endEvent[@id='end-payment-failed']")
    end_bad.find(B + "incoming").text = "flow-order-not-completed"
    t = _user_task(proc, "order-not-completed", "Order Not Completed", "form-order-not-completed",
                   "flow-release-stock", "flow-order-not-completed",
                   "Tells the customer why the order was not completed and that the items are back on sale.")
    end_bad.addprevious(t)
    f.addnext(etree.Element(B + "sequenceFlow", id="flow-order-not-completed", sourceRef="order-not-completed", targetRef="end-payment-failed"))
    etree.SubElement(cust, B + "flowNodeRef").text = "order-not-completed"
    _shape(plane, "order-not-completed", 2100, 330)
    _move_end(plane, "end-payment-failed", 2242, 352)
    _edge(plane, "flow-release-stock", [(1995, 575), (2150, 575), (2150, 410)])
    _edge(plane, "flow-order-not-completed", [(2200, 370), (2242, 370)])


def upgrade_f2(src):
    tree = etree.parse(src)
    root = tree.getroot()
    root.set("{%s}executionPlatformVersion" % NS["modeler"], "8.10.0")
    proc = one(root, "//bpmn:process[@id='process-f2-payment']")

    pay = one(proc, "bpmn:userTask[@id='enter-payment-details']")
    document(pay, "Card data stays local to this task. Only a sandbox token, the last 4 digits and the expiry date "
                  "leave it; the CVV is discarded. Sandbox payments only.")
    add_inputs(pay, [("cardholderName", '=if customer = null then null else customer.firstName + " " + customer.lastName'),
                     ("cardNumber", "=null"), ("cardExpiryDate", "=null"), ("cardCvvCode", "=null")])
    set_outputs(pay, [("paymentCard", "=" + flat("""(for d in [replace(string(cardNumber), "[^0-9]", "")] return {
          nameOnCard: cardholderName, last4: substring(d, -4), expiry: cardExpiryDate, amount: orderTotal,
          token: if string length(d) < 12 then "tok_sandbox_invalid"
                 else if d = "4000000000000002" then "tok_sandbox_decline"
                 else if d = "4000000000000119" then "tok_sandbox_unavailable"
                 else "tok_sandbox_approve" })[1]"""))])

    # null-safe: declineCount does not exist yet when the first problem is a service outage
    cond = one(proc, "bpmn:sequenceFlow[@id='flow-too-many-declines-yes']/bpmn:conditionExpression")
    cond.text = "=declineCount != null and declineCount >= 3"

    add_outcome_tasks(root, proc)

    calc = one(proc, "bpmn:scriptTask[@id='calculate-producer-amounts-commission']")
    script = ext(calc).find(Z + "script")
    script.set("expression", "=" + flat("""{ producer: producerOrder.producer, producerId: producerOrder.producerId,
        total: producerOrder.total, commission: decimal(producerOrder.total * 0.05, 2),
        producerAmount: decimal(producerOrder.total - decimal(producerOrder.total * 0.05, 2), 2) }"""))
    drop_unused_errors(root)
    return tree


def upgrade_auth(src):
    tree = etree.parse(src)
    root = tree.getroot()
    root.set("{%s}executionPlatformVersion" % NS["modeler"], "8.10.0")
    proc = one(root, "//bpmn:process[@id='process-auth-customer']")
    plane = one(root, "//bpmndi:BPMNPlane")

    # Create Account -> Account created? -> (yes) gw-cont-2 / (no) merge -> Sign Up
    f = one(proc, "bpmn:sequenceFlow[@id='flow-create-account']")
    f.set("targetRef", "gw-account-created")
    cont2 = one(proc, "bpmn:exclusiveGateway[@id='gw-cont-2']")
    for inc in cont2.findall(B + "incoming"):
        if inc.text == "flow-create-account":
            inc.text = "flow-account-created-yes"
    gw = etree.Element(B + "exclusiveGateway", id="gw-account-created", name="Account created?", default="flow-account-created-no")
    etree.SubElement(gw, B + "incoming").text = "flow-create-account"
    etree.SubElement(gw, B + "outgoing").text = "flow-account-created-yes"
    etree.SubElement(gw, B + "outgoing").text = "flow-account-created-no"
    cont2.addprevious(gw)
    merge = etree.Element(B + "exclusiveGateway", id="gw-merge-signup")
    etree.SubElement(merge, B + "incoming").text = "flow-has-account-no"
    etree.SubElement(merge, B + "incoming").text = "flow-account-created-no"
    etree.SubElement(merge, B + "outgoing").text = "flow-merge-signup"
    cont2.addprevious(merge)
    signup = one(proc, "bpmn:userTask[@id='signup']")
    signup.find(B + "incoming").text = "flow-merge-signup"
    one(proc, "bpmn:sequenceFlow[@id='flow-has-account-no']").set("targetRef", "gw-merge-signup")
    yes = etree.Element(B + "sequenceFlow", id="flow-account-created-yes", name="Yes", sourceRef="gw-account-created", targetRef="gw-cont-2")
    cond = etree.SubElement(yes, B + "conditionExpression")
    cond.set("{http://www.w3.org/2001/XMLSchema-instance}type", "bpmn:tFormalExpression")
    cond.text = "=accountCreated = true"
    f.addnext(yes)
    yes.addnext(etree.Element(B + "sequenceFlow", id="flow-account-created-no", name="No, fix details",
                              sourceRef="gw-account-created", targetRef="gw-merge-signup"))
    yes.addnext(etree.Element(B + "sequenceFlow", id="flow-merge-signup", sourceRef="gw-merge-signup", targetRef="signup"))
    lane = one(proc, "bpmn:laneSet/bpmn:lane[@id='lane-marketplace-platform']")
    etree.SubElement(lane, B + "flowNodeRef").text = "gw-account-created"
    cust = one(proc, "bpmn:laneSet/bpmn:lane[@id='lane-customer']")
    etree.SubElement(cust, B + "flowNodeRef").text = "gw-merge-signup"
    document(one(proc, "bpmn:serviceTask[@id='create-account']"),
             "Worker job-create-account: validates name, email (unused) and password (8+ characters); sets accountCreated.")

    # diagram: shift Sign Up right to make room for the merge gateway
    b = one(plane, "bpmndi:BPMNShape[@bpmnElement='signup']/dc:Bounds")
    b.set("x", "630")
    _shape(plane, "gw-merge-signup", 550, 245, 50, 50)
    _shape(plane, "gw-account-created", 685, 435, 50, 50)
    _edge(plane, "flow-has-account-no", [(535, 270), (550, 270)])
    _edge(plane, "flow-merge-signup", [(600, 270), (630, 270)])
    _edge(plane, "flow-signup", [(730, 270), (830, 270), (830, 420)])
    _edge(plane, "flow-create-account", [(780, 460), (735, 460)])
    _edge(plane, "flow-account-created-yes", [(710, 485), (710, 570), (805, 570)])
    _edge(plane, "flow-account-created-no", [(685, 460), (575, 460), (575, 295)])
    return tree


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    jobs = [(upgrade_f1, "operational-bpmn-f1-checkout"), (upgrade_f2, "operational-bpmn-f2-payment"),
            (upgrade_auth, "bpmn-authenticate-customer")]
    for fn, name in jobs:
        target = OUT / ("sub-processes/" if name.startswith("bpmn-auth") else "") / f"{name}.bpmn"
        fn(str(ORIGINAL / f"{name}.webmodeler.bpmn")).write(str(target), xml_declaration=True, encoding="UTF-8")
        print("written", target.relative_to(HERE.parent.parent.parent))
