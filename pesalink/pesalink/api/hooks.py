from __future__ import annotations

import frappe
from frappe import _

from .pesalink import send_mobile, pay_paybill, pay_till
from ...utils.helpers import generate_reference


def on_expense_entry_submit(doc, method):
    if doc.status != "Approved":
        return
    if not doc.payment_account:
        return
    if (doc.mode_of_payment or "").strip() != "PesaLink":
        return

    account = frappe.get_doc("Bank Account", doc.payment_account)
    bank = frappe.get_doc("Bank", account.bank)

    channel = bank.get("jenga_payment_channel") or ""
    if not channel or channel == "No Channel":
        return

    settings = frappe.get_single("PesaLink Settings")
    amount = f"{doc.total:.2f}"
    reference = generate_reference("EXP")
    description = f"Expense Entry {doc.name}"

    if channel == "Mobile Wallet":
        msisdn = account.bank_account_no
        if not msisdn:
            frappe.throw(
                _("Bank Account {0} has no Account No (phone number) set.").format(doc.payment_account)
            )
        send_mobile(
            source_acc=settings.source_account,
            source_name=settings.source_name,
            msisdn=msisdn,
            recipient_name=account.account_name,
            amount=amount,
            reference=reference,
            description=description,
        )

    elif channel == "Paybill Number":
        biller_code = account.paybill_till_no
        if not biller_code:
            frappe.throw(
                _("Bank Account {0} has no Paybill/Till No set.").format(doc.payment_account)
            )
        pay_paybill(
            biller_code=biller_code,
            bill_ref=account.bank_account_no or reference,
            amount=amount,
            payer_name=settings.source_name,
            payer_account=settings.source_account,
            payer_ref=reference,
            payer_msisdn=settings.payer_msisdn or "",
            partner_id=settings.partner_id or "",
            remarks=description,
        )

    elif channel == "Till Number":
        till = account.paybill_till_no
        if not till:
            frappe.throw(
                _("Bank Account {0} has no Paybill/Till No set.").format(doc.payment_account)
            )
        pay_till(
            till=till,
            partner_id=settings.partner_id or "",
            partner_ref=reference,
            payment_ref=reference,
            amount=amount,
        )

    # Link the PesaLink Payment record back to this Expense Entry
    _link_payment(reference, "Expense Entry", doc.name)


def on_payment_entry_submit(doc, method):
    if doc.payment_type != "Pay":
        return
    if not doc.party_bank_account:
        return
    if (doc.mode_of_payment or "").strip() != "PesaLink":
        return

    account = frappe.get_doc("Bank Account", doc.party_bank_account)
    bank = frappe.get_doc("Bank", account.bank)

    channel = bank.get("jenga_payment_channel") or ""
    if not channel or channel == "No Channel":
        return

    settings = frappe.get_single("PesaLink Settings")
    amount = f"{doc.paid_amount:.2f}"
    reference = generate_reference("PMT")
    description = f"Payment Entry {doc.name}"

    if channel == "Mobile Wallet":
        msisdn = account.bank_account_no
        if not msisdn:
            frappe.throw(
                _("Bank Account {0} has no Account No (phone number) set.").format(doc.party_bank_account)
            )
        send_mobile(
            source_acc=settings.source_account,
            source_name=settings.source_name,
            msisdn=msisdn,
            recipient_name=account.account_name,
            amount=amount,
            reference=reference,
            description=description,
        )

    elif channel == "Paybill Number":
        biller_code = account.paybill_till_no
        if not biller_code:
            frappe.throw(
                _("Bank Account {0} has no Paybill/Till No set.").format(doc.party_bank_account)
            )
        pay_paybill(
            biller_code=biller_code,
            bill_ref=account.bank_account_no or reference,
            amount=amount,
            payer_name=settings.source_name,
            payer_account=settings.source_account,
            payer_ref=reference,
            payer_msisdn=settings.payer_msisdn or "",
            partner_id=settings.partner_id or "",
            remarks=description,
        )

    elif channel == "Till Number":
        till = account.paybill_till_no
        if not till:
            frappe.throw(
                _("Bank Account {0} has no Paybill/Till No set.").format(doc.party_bank_account)
            )
        pay_till(
            till=till,
            partner_id=settings.partner_id or "",
            partner_ref=reference,
            payment_ref=reference,
            amount=amount,
        )

    _link_payment(reference, "Payment Entry", doc.name)


def _link_payment(reference: str, doctype: str, docname: str):
    pay_name = frappe.db.get_value("PesaLink Payment", {"reference": reference}, "name")
    if pay_name:
        frappe.db.set_value(
            "PesaLink Payment", pay_name,
            {"doctype_ref": doctype, "doc": docname},
        )
        frappe.db.commit()
