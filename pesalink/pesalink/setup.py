import frappe


def reload_doctypes():
    for doctype in ("pesalink_settings", "pesalink_payment"):
        frappe.reload_doc("PesaLink", "doctype", doctype, force=True)
