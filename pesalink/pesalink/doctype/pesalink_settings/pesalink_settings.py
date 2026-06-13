import frappe
from frappe.model.document import Document


class PesaLinkSettings(Document):
    @frappe.whitelist()
    def test_connection(self):
        from ...connectors.pesalink_connector import authenticate
        token = authenticate()
        frappe.msgprint(
            f"Connected successfully. Token starts with: {token[:20]}...",
            title="Pesapal Connection OK",
            indicator="green",
        )
