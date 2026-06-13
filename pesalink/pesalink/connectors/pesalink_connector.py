from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

import frappe
import requests
from frappe import _
from frappe.integrations.utils import create_request_log

SETTINGS_DOCTYPE = "PesaLink Settings"


def _get_settings() -> frappe.Document:
    return frappe.get_single(SETTINGS_DOCTYPE)


def _base_url() -> str:
    s = _get_settings()
    return "https://uat.finserve.africa" if s.sandbox else "https://api.finserve.africa"


def _is_token_valid() -> bool:
    s = _get_settings()
    if not s.access_token or not s.token_expiry:
        return False
    expiry = s.token_expiry
    if isinstance(expiry, str):
        expiry = datetime.fromisoformat(expiry)
    return datetime.utcnow() < expiry.replace(tzinfo=None)


def authenticate() -> str:
    s = _get_settings()
    url = f"{_base_url()}/authentication/api/v3/authenticate/merchant"
    headers = {"Api-Key": s.get_password("api_key"), "Content-Type": "application/json"}
    body = {
        "merchantCode": s.merchant_code,
        "consumerSecret": s.get_password("consumer_secret"),
    }

    resp = requests.post(url, headers=headers, data=json.dumps(body), timeout=30)
    resp.raise_for_status()
    data = resp.json()

    token = data["accessToken"]
    expiry = datetime.fromisoformat(data["expiresIn"].replace("Z", "+00:00"))
    # store as naive datetime for Frappe Datetime field
    expiry_naive = expiry.astimezone(timezone.utc).replace(tzinfo=None)

    frappe.db.set_value(
        SETTINGS_DOCTYPE,
        s.name,
        {"access_token": token, "token_expiry": expiry_naive},
    )
    frappe.db.commit()
    return token


def get_token() -> str:
    if not _is_token_valid():
        return authenticate()
    return _get_settings().access_token


def _normalize_pem(pem: str) -> str:
    """Restore newlines when browser/Frappe stored spaces instead of line breaks."""
    if "\n" in pem:
        return pem.strip()
    import re, textwrap
    m = re.match(r"(-+BEGIN[^-]+-+)\s+([\w/+=\s]+?)\s+(-+END[^-]+-+)", pem.strip())
    if not m:
        return pem
    header, body, footer = m.group(1), m.group(2), m.group(3)
    b64 = body.replace(" ", "")
    return f"{header}\n{chr(10).join(textwrap.wrap(b64, 64))}\n{footer}"


def sign(plaintext: str) -> str:
    from Crypto.Hash import SHA256
    from Crypto.PublicKey import RSA
    from Crypto.Signature import PKCS1_v1_5

    s = _get_settings()
    private_key_pem = s.get_password("private_key")
    if not private_key_pem:
        frappe.throw(_("PesaLink private key is not configured in PesaLink Settings."))

    key = RSA.import_key(_normalize_pem(private_key_pem))
    digest = SHA256.new(plaintext.encode("utf-8"))
    signer = PKCS1_v1_5.new(key)
    return base64.b64encode(signer.sign(digest)).decode("utf-8")


def post(path: str, body: dict, signature_plaintext: str) -> dict:
    url = f"{_base_url()}{path}"
    headers = {
        "Authorization": f"Bearer {get_token()}",
        "signature": sign(signature_plaintext),
        "Content-Type": "application/json",
    }

    log = create_request_log(
        data=body,
        request_description=f"Pesapal {path}",
        is_remote_request=True,
        service_name="PesaLink",
        request_headers=headers,
        url=url,
    )

    try:
        resp = requests.post(url, headers=headers, data=json.dumps(body), timeout=30)

        # Re-authenticate once if token was rejected
        if resp.status_code == 401:
            headers["Authorization"] = f"Bearer {authenticate()}"
            resp = requests.post(url, headers=headers, data=json.dumps(body), timeout=30)

        data = resp.json()

        frappe.db.set_value(
            "Integration Request",
            log.name,
            {
                "status": "Completed" if resp.ok else "Failed",
                "output": json.dumps(data, indent=2),
            },
        )
        frappe.db.commit()
        return data
    except Exception as e:
        frappe.db.set_value(
            "Integration Request", log.name, {"status": "Failed", "error": str(e)}
        )
        frappe.db.commit()
        frappe.log_error(frappe.get_traceback(), "PesaLink API Error")
        raise
