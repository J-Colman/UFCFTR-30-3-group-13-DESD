# TEMP SANDBOX DATA STORE

PRODUCERS = {
    "P1": {"producerId": "P1", "name": "Valley Organics", "email": "orders@valley.test", "offersDelivery": True},
    "P2": {"producerId": "P2", "name": "Mendip Dairy", "email": "orders@mendip.test", "offersDelivery": False},
}
PRODUCTS = {  # unitPrice in pence
    "carrots": {"productId": "carrots", "name": "Organic Carrots 1kg", "producerId": "P1", "unitPrice": 150, "stock": 10},
    "eggs":    {"productId": "eggs",    "name": "Free-range Eggs x6",  "producerId": "P1", "unitPrice": 280, "stock": 1},
    "cheddar": {"productId": "cheddar", "name": "Mature Cheddar 250g", "producerId": "P2", "unitPrice": 450, "stock": 5},
}
RESERVATIONS, PAYMENTS, AUDIT = {}, {}, []
