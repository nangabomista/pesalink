app_name = "pesalink"
app_title = "PesaLink"
app_publisher = "Finesoftafrika"
app_description = "PesaLink (Jenga/Finserve/Equity) payment integration"
app_email = "macharianyota@gmail.com"
app_license = "mit"

after_migrate = ["pesalink.pesalink.setup.reload_doctypes"]

doc_events = {
    "Expense Entry": {
        "on_submit": "pesalink.pesalink.api.hooks.on_expense_entry_submit",
    },
    "Payment Entry": {
        "on_submit": "pesalink.pesalink.api.hooks.on_payment_entry_submit",
    },
}
