# ERPNext Finserve & PesaLink Payment Integration

[![License: MIT](https://shields.io)](LICENSE)
![Frappe / ERPNext](https://shields.io)
![Python](https://shields.io)

An open-source Frappe / ERPNext integration app connecting ERPNext accounting and disbursement workflows to **Finserve REST APIs** (Equity Bank API Gateway). Automates real-time B2B and vendor payouts across Kenyan payment rails with callback tracking and ledger reconciliation.

## Supported Payment Rails
* **PesaLink Interbank Transfers:** Real-time bank-to-bank disbursements across Kenyan commercial banks.
* **Mobile Wallets:** Direct B2C payouts to M-Pesa and Airtel Money numbers.
* **M-Pesa Paybill:** Automated utility and supplier payments with account reference mapping.
* **Buy Goods Till:** Direct merchant Till disbursements from ERPNext.

## Architecture Flow
```mermaid
flowchart LR
    A[ERPNext Payment Entry] -->|Trigger Payout| B[PesaLink Frappe App]
    B -->|OAuth2 / Bearer Token| C[Finserve REST API]
    C -->|Disbursement Request| D{Payment Rail}
    D --> E[PesaLink Bank]
    D --> F[Mobile Wallet]
    D --> G[Paybill / Till]
    C -->|Async Webhook Callback| B
    B -->|Update Status & Reference| A
