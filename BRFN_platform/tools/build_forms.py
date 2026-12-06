
```python
"""Builds the Camunda forms in forms/ (form ids and field keys match the team's original forms)."""
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent.parent.parent / "models" / "camunda" / "forms"
# form id -> file name used in this repository
FILE = {"form-start-shopping": "start-shopping", "form-browse-products": "browse-products",
        "form-add-to-basket": "add-to-basket", "form-proceed-to-checkout": "proceed-to-checkout",
        "form-amend-basket": "amend-basket", "form-choose-delivery-option": "choose-delivery-options",
        "form-review-order": "review-order", "form-enter-payment-details": "enter-payment-details",
        "form-retry-or-cancel": "retry-or-cancel-payment", "form-login-or-signup": "login-or-signup",
        "form-login": "login", "form-signup": "sign-up", "form-order-confirmation": "order-confirmation",
        "form-order-not-completed": "order-not-completed"}
OUT.mkdir(exist_ok=True)
_n = [0]


def c(type_, **kw):
    _n[0] += 1
    d = {"type": type_, "id": f"Field_{_n[0]:03d}"}
    d.update(kw)
    return d


def text(t, hide=None):
    return c("text", text=t, **({"conditional": {"hide": hide}} if hide else {}))


def table(label, source, cols, hide=None, rows=10):
    d = c("table", label=label, dataSource=source, rowCount=rows,
          columns=[{"label": l, "key": k} for l, k in cols])
    if hide:
        d["conditional"] = {"hide": hide}
    return d


def save(form_id, name, components):
    form = {"executionPlatform": "Camunda Cloud", "executionPlatformVersion": "8.10.0",
            "exporter": {"name": "tools/build_forms.py", "version": "2.1"}, "schemaVersion": 19,
            "id": form_id, "components": components, "type": "default"}
    (OUT / f"{FILE[form_id]}.form").write_text(json.dumps(form, indent=2, ensure_ascii=False))


JOURNEY = c("group", label="What has happened so far", showOutline=True, components=[
    table("Activity log", "=activityLog", [("Time", "time"), ("Step", "step"), ("Details", "detail")],
          hide="=activityLog = null", rows=8)])
BASKET = [table("Your basket", "=basketView",
                [("Qty", "quantity"), ("Product", "product"), ("Producer", "producer"),
                 ("Unit price", "unitPrice"), ("Line total", "lineTotal")],
                hide="=basketView = null or count(basketView) = 0", rows=8),
          text("**Basket total: {{basketTotal}}**", hide="=basketView = null or count(basketView) = 0"),
          text("_Your basket is empty._", hide="=basketView != null and count(basketView) > 0")]


def journey():
    return json.loads(json.dumps(JOURNEY))


STEP = "Step {n} of 7 · "

save("form-start-shopping", "Start Shopping", [
    text("# Bristol Regional Food Network\nStart a new order. You will **browse products → add to basket → check out → pay** "
         "(sandbox payments only - never use a real card)."),
    c("select", key="sessionEmail", label="Who is shopping?", defaultValue="guest", validate={"required": True},
      values=[{"label": "Guest - I will log in or sign up at checkout", "value": "guest"},
              {"label": "Alice Smith (alice@example.com) - already logged in", "value": "alice@example.com"},
              {"label": "Bob Jones (bob@example.com) - already logged in", "value": "bob@example.com"}]),
])

save("form-browse-products", "Browse Products", [
    text(f"# {STEP.format(n=1)}Browse the marketplace\nShopping as **{{{{customerLabel}}}}**. Filter or search the full "
         "product list below. When you complete this task you choose what to add to your basket."),
    c("select", key="categoryFilter", label="Category", defaultValue="All",
      valuesExpression='=for x in concatenate(["All"], categories) return {label: x, value: x}'),
    c("textfield", key="searchText", label="Search by product or producer"),
    table("All products (live stock)",
          '=catalogue[(categoryFilter = null or categoryFilter = "All" or item.category = categoryFilter) and '
          '(searchText = null or searchText = "" or contains(lower case(item.product + " " + item.producer), lower case(searchText)))]',
          [("Product", "product"), ("Producer", "producer"), ("Price", "priceLabel"), ("Stock", "stockLabel"),
           ("Organic", "organic"), ("Allergens", "allergens"), ("Best before", "bestBefore")], rows=10),
    *BASKET,
    journey(),
])

save("form-add-to-basket", "Add to Basket", [
    text(f"# {STEP.format(n=2)}Add to basket\nChoose one or more products. Each option shows the price, producer and live stock. "
         "Use **Add new** for another product; the same product added twice is combined."),
    c("dynamiclist", label="Items to add", path="items", isRepeating=True, defaultRepetitions=1, allowAddRemove=True,
      nonCollapsedItems=6, components=[
          c("select", key="productId", label="Product", valuesKey="productOptions", searchable=True,
            validate={"required": True}, layout={"columns": 12}),
          c("number", key="quantity", label="Quantity", defaultValue=1, decimalDigits=0,
            validate={"required": True, "min": 1, "max": 50}, layout={"columns": 4}),
      ]),
    c("radio", key="nextStep", label="After adding these items", validate={"required": True},
      values=[{"label": "Keep shopping (back to the product list)", "value": "shop"},
              {"label": "Go to checkout", "value": "checkout"}]),
    *BASKET,
])

save("form-proceed-to-checkout", "Proceed to Checkout", [
    text(f"# {STEP.format(n=3)}Proceed to checkout\nThis is your basket. Next the platform checks that you are logged in "
         "and that every item is still in stock."),
    *BASKET,
])

save("form-amend-basket", "Amend Basket", [
    text("# Some items are not available\n{{unavailableMessage}}\n\nYour basket has been updated to what is in stock:"),
    *BASKET,
    c("radio", key="basketDecision", label="What would you like to do?", validate={"required": True},
      values=[{"label": "Continue with the updated basket", "value": "continue"},
              {"label": "Cancel my order", "value": "cancel"}]),
    journey(),
])

save("form-choose-delivery-option", "Choose Delivery Option", [
    text(f"# {STEP.format(n=4)}Delivery or collection\nYour order comes from **{{{{producerNames}}}}**."),
    table("What each producer offers", "=producers",
          [("Producer", "name"), ("Delivers", "delivery"), ("Collection", "collection"), ("Postcode", "postcode"),
           ("Miles from Bristol", "milesFromCentre")], rows=5),
    c("radio", key="deliveryChoice", label="Choose how to receive your order", validate={"required": True},
      valuesExpression="=for o in distinct values(flatten(deliveryOptions)) return "
                       "{label: if o = \"delivery\" then \"Home delivery (£3.50)\" else \"Collect from the producers (free)\", value: o}"),
])

save("form-review-order", "Review Order", [
    text(f"# {STEP.format(n=5)}Review your order\n{{{{orderSummary}}}}"),
    c("radio", key="reviewDecision", label="Is everything correct?", validate={"required": True},
      values=[{"label": "Confirm and go to payment", "value": "confirm"},
              {"label": "Amend my basket", "value": "amend"},
              {"label": "Cancel the order", "value": "cancel"}]),
    journey(),
])

CARD = [
    c("textfield", key="cardholderName", label="Name on card", validate={"required": True}),
    c("textfield", key="cardNumber", label="Card number", validate={"required": True, "pattern": "^[0-9 ]{12,23}$"}),
    c("textfield", key="cardExpiryDate", label="Expiry date (MM/YY)", validate={"required": True, "pattern": "^(0[1-9]|1[0-2])/[0-9]{2}$"}),
    c("textfield", key="cardCvvCode", label="CVV", validate={"required": True, "pattern": "^[0-9]{3,4}$"}),
]
save("form-enter-payment-details", "Enter Payment Details", [
    text(f"# {STEP.format(n=6)}Pay for order {{{{orderId}}}}\n{{{{orderSummary}}}}"),
    text("**Sandbox payments only - do not enter a real card.** Test cards: `4242 4242 4242 4242` approved · "
         "`4000 0000 0000 0002` declined · `4000 0000 0000 0119` payment service down."),
    *CARD,
    text("_Only a sandbox token and the last 4 digits are kept. The card number and CVV are not stored._"),
])

save("form-retry-or-cancel", "Retry or Cancel Payment", [
    text("# Payment not completed\n**{{paymentFailureReason}}**\n\nOrder {{orderId}} · amount {{orderTotalLabel}}"),
    c("radio", key="paymentDecision", label="What would you like to do?", validate={"required": True},
      values=[{"label": "Try again (you can enter the card again)", "value": "retry"},
              {"label": "Cancel the order (your items go back on sale)", "value": "cancel"}]),
    journey(),
])

save("form-login-or-signup", "Log In or Sign Up", [
    text(f"# {STEP.format(n=3)}Do you already have an account?\nYou need an account to check out. "
         "Demo accounts: `alice@example.com` and `bob@example.com`, password `Password123!`"),
    c("radio", key="accountChoice", label="Account", validate={"required": True},
      values=[{"label": "I have an account", "value": "existing"}, {"label": "I'm new here", "value": "new"}]),
])

save("form-login", "Log In", [
    text("# Log in"),
    text("**{{authMessage}}**", hide="=authMessage = null"),
    c("textfield", key="email", label="Email", validate={"required": True, "validationType": "email"}),
    c("textfield", key="password", label="Password", validate={"required": True}),
    text("_The password is checked by the platform and then removed from the process._"),
])

save("form-signup", "Sign Up", [
    text("# Create your account"),
    text("**{{signUpMessage}}**", hide="=signUpMessage = null"),
    c("textfield", key="fname", label="First name", validate={"required": True}),
    c("textfield", key="lname", label="Last name", validate={"required": True}),
    c("textfield", key="email", label="Email", validate={"required": True, "validationType": "email"}),
    c("textfield", key="password", label="Password (at least 8 characters)", validate={"required": True, "minLength": 8}),
    c("textfield", key="postcode", label="Postcode (for delivery and food miles)"),
])
save("form-order-confirmation", "Order Confirmation", [
    text("# Step 7 of 7 · Thank you, your order is confirmed\nOrder **{{orderId}}** · paid **{{orderTotalLabel}}** · "
         "payment reference **{{paymentReference}}** (sandbox)\n\nA confirmation email has been queued to "
         "**{{order.customerEmail}}**. Earliest fulfilment: **{{earliestFulfilment}}** ({{deliveryChoice}})."),
    table("Your items", "=orderLines", [("Qty", "quantity"), ("Product", "product"), ("Producer", "producer"),
                                         ("Line total", "lineTotal")], rows=10),
    table("Producers notified and paid (5% network commission)", "=settlementView",
          [("Producer", "producer"), ("Order value", "orderValue"), ("Commission", "commission"),
           ("Producer receives", "producerReceives")], rows=6),
    c("select", key="rating", label="How was your shopping experience? (optional)",
      values=[{"label": v, "value": v} for v in ("Excellent", "Good", "OK", "Poor")]),
    text("_Complete this task to close your order. Start a new one from **Processes**._"),
    journey(),
])

save("form-order-not-completed", "Order Not Completed", [
    text("# Your order was not completed\nOrder **{{orderId}}**: **{{order.failureReason}}**.\n\n"
         "No money was taken and your items are back on sale. You can start a new order from **Processes**."),
    table("Items that were in this order", "=orderLines", [("Qty", "quantity"), ("Product", "product"),
                                                            ("Producer", "producer"), ("Line total", "lineTotal")], rows=10),
    journey(),
])
print("forms written:", len(list(OUT.glob("*.form"))))

