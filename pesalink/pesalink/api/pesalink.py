from __future__ import annotations

import json
from datetime import datetime, timezone

import frappe
from frappe import _
from frappe.utils import get_request_site_address
from urllib.parse import urlparse

from ..connectors.pesalink_connector import post

PAYMENT_DOCTYPE = "PesaLink Payment"


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _callback_url(method: str) -> str:
    try:
        base = get_request_site_address(True)
        parsed = urlparse(base)
        if not (parsed.hostname == "localhost" or parsed.hostname.replace(".", "").isdigit()):
            base = f"{parsed.scheme}://{parsed.hostname}"
    except RuntimeError:
        base = frappe.utils.get_url()
    return f"{base}/api/method/{method}"


def _record_payment(reference: str, payment_type: str, amount: str, currency: str,
                    destination: str, description: str, status: str = "Pending") -> str:
    doc = frappe.new_doc(PAYMENT_DOCTYPE)
    doc.reference = reference
    doc.payment_type = payment_type
    doc.amount = float(amount)
    doc.currency = currency
    doc.destination = destination
    doc.description = description
    doc.status = status
    doc.insert(ignore_permissions=True)
    frappe.db.commit()
    return doc.name


def _update_payment(reference: str, status: str, transaction_id: str = ""):
    filters = {"reference": reference}
    name = frappe.db.get_value(PAYMENT_DOCTYPE, filters, "name")
    if name:
        frappe.db.set_value(
            PAYMENT_DOCTYPE, name,
            {"status": status, "transaction_id": transaction_id},
        )
        frappe.db.commit()


# ---------------------------------------------------------------------------
# 6.1  Send to M-Pesa / Airtel phone
# ---------------------------------------------------------------------------

allowed_roles = ["System Manager", "Accounts Manager"]

@frappe.whitelist()
def send_mobile(source_acc: str, source_name: str, msisdn: str, recipient_name: str,
                amount: str, reference: str, description: str,
                wallet: str = "Mpesa", currency: str = "KES") -> dict:
    frappe.only_for(allowed_roles)
    callback_url = _callback_url("pesalink.pesalink.api.pesalink.mobile_callback")

    body = {
        "source": {"countryCode": "KE", "name": source_name, "accountNumber": source_acc},
        "destination": {
            "type": "mobile", "countryCode": "KE", "name": recipient_name,
            "mobileNumber": msisdn, "walletName": wallet,
        },
        "transfer": {
            "type": "MobileWallet", "amount": amount, "currencyCode": currency,
            "reference": reference, "date": _today(),
            "description": description, "callbackUrl": callback_url,
        },
    }
    sig = f"{amount}{currency}{reference}{source_acc}"

    _record_payment(reference, "Mobile Wallet", amount, currency, msisdn, description)
    return post("/v3-apis/transaction-api/v3.0/remittance/sendmobile", body, sig)


# ---------------------------------------------------------------------------
# 6.2  Pay M-Pesa Paybill
# ---------------------------------------------------------------------------

@frappe.whitelist()
def pay_paybill(biller_code: str, bill_ref: str, amount: str, payer_name: str,
                payer_account: str, payer_ref: str, payer_msisdn: str,
                partner_id: str, remarks: str = "", currency: str = "KES") -> dict:
    frappe.only_for(allowed_roles)
    body = {
        "biller": {"billerCode": biller_code, "countryCode": "KE"},
        "bill": {"reference": bill_ref, "amount": amount, "currency": currency},
        "payer": {
            "name": payer_name, "account": payer_account,
            "reference": payer_ref, "mobileNumber": payer_msisdn,
        },
        "partnerId": partner_id,
        "remarks": remarks,
    }
    sig = f"{biller_code}{amount}{payer_ref}{partner_id}"

    _record_payment(payer_ref, "Paybill", amount, currency, biller_code, remarks or bill_ref)
    resp = post("/v3-apis/transaction-api/v3.0/bills/pay", body, sig)
    status = "Completed" if str(resp.get("code", "")) == "0" or resp.get("status") is True else "Failed"
    _update_payment(payer_ref, status, resp.get("data", {}).get("transactionId", ""))
    return resp


# ---------------------------------------------------------------------------
# 6.3  Pay M-Pesa Till
# ---------------------------------------------------------------------------

@frappe.whitelist()
def pay_till(till: str, partner_id: str, partner_ref: str, payment_ref: str,
             amount: str, currency: str = "KES") -> dict:
    frappe.only_for(allowed_roles)
    body = {
        "merchant": {"till": till},
        "payment": {"ref": payment_ref, "amount": amount, "currency": currency},
        "partner": {"id": partner_id, "ref": partner_ref},
    }
    sig = f"{till}{partner_id}{amount}{currency}{payment_ref}"

    _record_payment(payment_ref, "Till", amount, currency, till, f"Till payment to {till}")
    resp = post("/v3-apis/transaction-api/v3.0/tills/pay", body, sig)
    status = "Completed" if resp.get("status") == "SUCCESS" else "Failed"
    _update_payment(payment_ref, status, resp.get("transactionId", ""))
    return resp


# ---------------------------------------------------------------------------
# 6.4  PesaLink → mobile
# ---------------------------------------------------------------------------

@frappe.whitelist()
def pesalink_mobile(source_acc: str, source_name: str, recipient_name: str,
                    bank_code: str, msisdn: str, amount: str, reference: str,
                    description: str, currency: str = "KES") -> dict:
    frappe.only_for(allowed_roles)
    body = {
        "source": {"countryCode": "KE", "name": source_name, "accountNumber": source_acc},
        "destination": {
            "type": "mobile", "countryCode": "KE", "name": recipient_name,
            "bankCode": bank_code, "mobileNumber": msisdn,
        },
        "transfer": {
            "type": "PesaLink", "amount": amount, "currencyCode": currency,
            "reference": reference, "date": _today(), "description": description,
        },
    }
    sig = f"{amount}{currency}{reference}{recipient_name}{source_acc}"

    _record_payment(reference, "PesaLink Mobile", amount, currency, msisdn, description)
    resp = post("/v3-apis/transaction-api/v3.0/remittance/pesalinkMobile", body, sig)
    status = "Completed" if str(resp.get("code", "")) == "0" or resp.get("status") is True else "Failed"
    _update_payment(reference, status, resp.get("data", {}).get("transactionId", ""))
    return resp


# ---------------------------------------------------------------------------
# 6.5  PesaLink → bank account
# ---------------------------------------------------------------------------

@frappe.whitelist()
def pesalink_bank(source_acc: str, source_name: str, recipient_name: str,
                  bank_code: str, dest_acc: str, amount: str, reference: str,
                  description: str, currency: str = "KES") -> dict:
    frappe.only_for(allowed_roles)
    body = {
        "source": {"countryCode": "KE", "name": source_name, "accountNumber": source_acc},
        "destination": {
            "type": "bank", "countryCode": "KE", "name": recipient_name,
            "bankCode": bank_code, "accountNumber": dest_acc,
        },
        "transfer": {
            "type": "PesaLink", "amount": amount, "currencyCode": currency,
            "reference": reference, "date": _today(), "description": description,
        },
    }
    sig = f"{amount}{currency}{reference}{recipient_name}{source_acc}"

    _record_payment(reference, "PesaLink Bank", amount, currency, dest_acc, description)
    resp = post("/v3-apis/transaction-api/v3.0/remittance/pesalinkacc", body, sig)
    status = "Completed" if str(resp.get("code", "")) == "0" or resp.get("status") is True else "Failed"
    _update_payment(reference, status, resp.get("data", {}).get("transactionId", ""))
    return resp


# ---------------------------------------------------------------------------
# Async webhook — mobile wallet final result
# ---------------------------------------------------------------------------

@frappe.whitelist(allow_guest=True)
def mobile_callback(**kwargs) -> dict:
    frappe.set_user("Administrator")
    try:
        data = frappe._dict(kwargs)
        status = "Completed" if str(data.get("code", "")) == "0" else "Failed"
        reference = data.get("transactionReference") or data.get("data", {}).get("Reference", "")
        transaction_id = reference

        if reference:
            _update_payment(reference, status, transaction_id)

        frappe.log_error(
            title="Pesapal Mobile Callback",
            message=json.dumps(dict(kwargs), indent=2),
        ) if status == "Failed" else None

        return {"status": "ok"}
    except Exception:
        frappe.log_error(frappe.get_traceback(), "Pesapal Mobile Callback Error")
        return {"status": "error"}
