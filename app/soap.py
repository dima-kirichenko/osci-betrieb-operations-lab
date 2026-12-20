"""OSCI-Transport 1.2-inspired SOAP/XML envelope helpers.

Supports the three core operations used in the demo:
- AcceptDelivery  (Sender -> Intermediär)
- FetchDelivery   (Empfänger -> Intermediär)
- ProcessDelivery (ACK / receipt confirmation)

Security note: Uses strict validation to reject DTDs / ENTITY declarations
before parsing XML with stdlib `xml.etree.ElementTree`.
"""

from __future__ import annotations

import datetime as dt
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from xml.sax.saxutils import escape

SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
OSCI_NS = "http://www.osci.de/2002/04/osci-demo"
XENC_NS = "http://www.w3.org/2001/04/xmlenc#"
DS_NS = "http://www.w3.org/2000/09/xmldsig#"


class SoapParseError(ValueError):
    """Raised when an incoming SOAP XML envelope is malformed or unsafe."""


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def build_accept_delivery_soap(
    *,
    message_id: str,
    dialog_id: str,
    originator: str,
    recipient_mailbox: str,
    service_key: str,
    xoev_standard: str,
    inner_sha256: str,
    transport_signature_b64: str,
    encrypted_key_b64: str,
    cipher_value_b64: str,
) -> str:
    ts = _now_iso()
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<soap:Envelope xmlns:soap="{SOAP_NS}" xmlns:osci="{OSCI_NS}" '
        f'xmlns:xenc="{XENC_NS}" xmlns:ds="{DS_NS}">\n'
        f"  <soap:Header>\n"
        f"    <osci:ControlBlock>\n"
        f"      <osci:DialogId>{escape(dialog_id)}</osci:DialogId>\n"
        f"      <osci:MessageId>{escape(message_id)}</osci:MessageId>\n"
        f"      <osci:Originator>{escape(originator)}</osci:Originator>\n"
        f"      <osci:RecipientMailbox>{escape(recipient_mailbox)}</osci:RecipientMailbox>\n"
        f"      <osci:ServiceKey>{escape(service_key)}</osci:ServiceKey>\n"
        f"      <osci:XoevStandard>{escape(xoev_standard)}</osci:XoevStandard>\n"
        f"      <osci:Timestamp>{ts}</osci:Timestamp>\n"
        f"      <osci:InnerDigestSHA256>{escape(inner_sha256)}</osci:InnerDigestSHA256>\n"
        f"    </osci:ControlBlock>\n"
        f"    <osci:ClientSignature>\n"
        f"      <ds:Signature>\n"
        f"        <ds:SignatureValue>{escape(transport_signature_b64)}</ds:SignatureValue>\n"
        f"      </ds:Signature>\n"
        f"    </osci:ClientSignature>\n"
        f"  </soap:Header>\n"
        f"  <soap:Body>\n"
        f"    <osci:AcceptDelivery>\n"
        f"      <osci:ContentPackage>\n"
        f'        <xenc:EncryptedData Type="{XENC_NS}Element">\n'
        f"          <xenc:EncryptedKey>\n"
        f"            <xenc:CipherData>\n"
        f"              <xenc:CipherValue>{escape(encrypted_key_b64[:96])}...</xenc:CipherValue>\n"
        f"            </xenc:CipherData>\n"
        f"          </xenc:EncryptedKey>\n"
        f"          <xenc:CipherData>\n"
        f"            <xenc:CipherValue>{escape(cipher_value_b64[:120])}...</xenc:CipherValue>\n"
        f"          </xenc:CipherData>\n"
        f"        </xenc:EncryptedData>\n"
        f"      </osci:ContentPackage>\n"
        f"    </osci:AcceptDelivery>\n"
        f"  </soap:Body>\n"
        f"</soap:Envelope>\n"
    )


def build_receipt_soap(
    *,
    operation: str,
    message_id: str,
    dialog_id: str,
    intermediary_id: str,
    status: str,
    detail: str,
    receipt_sha256: str,
    intermediary_signature_b64: str,
) -> str:
    ts = _now_iso()
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<soap:Envelope xmlns:soap="{SOAP_NS}" xmlns:osci="{OSCI_NS}" xmlns:ds="{DS_NS}">\n'
        f"  <soap:Header>\n"
        f"    <osci:ControlBlock>\n"
        f"      <osci:DialogId>{escape(dialog_id)}</osci:DialogId>\n"
        f"      <osci:MessageId>{escape(message_id)}</osci:MessageId>\n"
        f"      <osci:Intermediary>{escape(intermediary_id)}</osci:Intermediary>\n"
        f"      <osci:Timestamp>{ts}</osci:Timestamp>\n"
        f"    </osci:ControlBlock>\n"
        f"  </soap:Header>\n"
        f"  <soap:Body>\n"
        f"    <osci:{escape(operation)}Response>\n"
        f"      <osci:Status>{escape(status)}</osci:Status>\n"
        f"      <osci:Detail>{escape(detail)}</osci:Detail>\n"
        f"      <osci:ReceiptDigestSHA256>{escape(receipt_sha256)}</osci:ReceiptDigestSHA256>\n"
        f"      <ds:SignatureValue>{escape(intermediary_signature_b64[:96])}...</ds:SignatureValue>\n"
        f"    </osci:{escape(operation)}Response>\n"
        f"  </soap:Body>\n"
        f"</soap:Envelope>\n"
    )


def build_fault_soap(fault_code: str, fault_string: str) -> str:
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<soap:Envelope xmlns:soap="{SOAP_NS}">\n'
        f"  <soap:Body>\n"
        f"    <soap:Fault>\n"
        f"      <faultcode>{escape(fault_code)}</faultcode>\n"
        f"      <faultstring>{escape(fault_string)}</faultstring>\n"
        f"    </soap:Fault>\n"
        f"  </soap:Body>\n"
        f"</soap:Envelope>\n"
    )


@dataclass
class ParsedSoapRequest:
    operation: str
    dialog_id: str
    message_id: str
    originator: str
    recipient_mailbox: str
    service_key: str
    xoev_standard: str
    inner_sha256: str
    signature_b64: str


def _find_text(root: ET.Element, tag_local: str) -> str:
    for elem in root.iter():
        local = elem.tag.split("}")[-1]
        if local == tag_local and elem.text:
            return elem.text.strip()
    return ""


def parse_soap_request(xml_payload: str) -> ParsedSoapRequest:
    """Safely parse a SOAP request after blocking DTD / XML entity declarations."""
    upper = xml_payload.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise SoapParseError("DTD/ENTITY declarations are rejected (XXE protection).")
    if len(xml_payload) > 256_000:
        raise SoapParseError("SOAP payload exceeds demo limit (256 KB).")

    try:
        root = ET.fromstring(xml_payload)
    except ET.ParseError as exc:
        raise SoapParseError(f"Malformed XML: {exc}") from exc

    body = None
    for child in root:
        if child.tag.split("}")[-1] == "Body":
            body = child
            break
    if body is None or len(body) == 0:
        raise SoapParseError("Missing soap:Body operation element.")

    operation = body[0].tag.split("}")[-1]
    if operation not in {"AcceptDelivery", "FetchDelivery", "ProcessDelivery"}:
        raise SoapParseError(f"Unsupported OSCI demo operation: {operation}")

    return ParsedSoapRequest(
        operation=operation,
        dialog_id=_find_text(root, "DialogId"),
        message_id=_find_text(root, "MessageId"),
        originator=_find_text(root, "Originator"),
        recipient_mailbox=_find_text(root, "RecipientMailbox"),
        service_key=_find_text(root, "ServiceKey"),
        xoev_standard=_find_text(root, "XoevStandard"),
        inner_sha256=_find_text(root, "InnerDigestSHA256"),
        signature_b64=_find_text(root, "SignatureValue"),
    )
