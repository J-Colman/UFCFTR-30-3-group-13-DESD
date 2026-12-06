"""Job handlers for process-auth-customer (called by F1 'Authenticate Customer').

Form variables used (from the group's forms):
  form-login-or-signup : accountChoice
  form-login           : email, password
  form-signup          : fname, lname, email, password
The call activity has propagateAllChildVariables=true, so the password is
always overwritten with null before the process returns to F1.
"""
import base64
import hashlib
import hmac
import os

from .store import now_iso

ITERATIONS = 120_000


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", (password or "").encode(), salt, ITERATIONS)


def _logged_in(customer):
    return {"loggedIn": True, "customerId": customer["customerId"], "customerName": customer["name"],
            "customerEmail": customer["email"], "password": None, "authMessage": None}


def _failed(v, message):
    return {"loggedIn": False, "loginAttempts": int(v.get("loginAttempts") or 0) + 1, "password": None,
            "authMessage": message}


def check_credentials(v, ctx):
    email = (v.get("email") or "").strip().lower()
    with ctx.store.tx() as tx:
        customer = tx.get("customers", email)
    if customer and hmac.compare_digest(
            _hash(v.get("password"), base64.b64decode(customer["passwordSalt"])),
            base64.b64decode(customer["passwordHash"])):
        return _logged_in(customer)
    return _failed(v, "Email or password not recognised.")


def create_account(v, ctx):
    email = (v.get("email") or "").strip().lower()
    with ctx.store.tx() as tx:
        if tx.get("customers", email):
            return _failed(v, "An account with this email already exists. Please log in.")
        salt = os.urandom(16)
        customer = {
            "customerId": "C" + str(len(tx.all("customers")) + 1).zfill(3),
            "name": f"{(v.get('fname') or '').strip()} {(v.get('lname') or '').strip()}".strip(),
            "email": email, "createdAt": now_iso(),
            "passwordSalt": base64.b64encode(salt).decode(),
            "passwordHash": base64.b64encode(_hash(v.get("password"), salt)).decode(),
        }
        tx.put("customers", email, customer)
    return _logged_in(customer)
