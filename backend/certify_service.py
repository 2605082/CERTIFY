import hashlib
import re
import secrets
from datetime import date, datetime, timezone
from pathlib import PurePath, PureWindowsPath


MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
ALLOWED_DOCUMENTS = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


class RequestError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalise_name(value):
    return " ".join(value.split()).casefold()


class CertificateService:
    def __init__(self, repository, storage):
        self.repository = repository
        self.storage = storage

    def register(self, payload, origin):
        if not isinstance(payload, dict):
            raise RequestError("Provide certificate details as a JSON object.")

        recipient_name = self._required_text(payload, "recipientName", 120)
        certificate_title = self._required_text(payload, "certificateTitle", 120)
        issuer_name = self._required_text(payload, "issuerName", 120)
        issue_date = self._required_text(payload, "issueDate", 10)
        try:
            date.fromisoformat(issue_date)
        except ValueError as error:
            raise RequestError("Issue date must use YYYY-MM-DD format.") from error

        filename = self._safe_filename(self._required_text(payload, "fileName", 180))
        extension = PurePath(filename).suffix.lower()
        content_type = self._required_text(payload, "contentType", 80).lower()
        if ALLOWED_DOCUMENTS.get(extension) != content_type:
            raise RequestError("Upload a PDF, PNG, or JPEG file with its matching file type.")

        certificate_id = "CERT-" + date.today().strftime("%Y%m%d") + "-" + secrets.token_hex(5).upper()
        key = "certificates/{}/{}".format(certificate_id, filename)
        record = {
            "certificateId": certificate_id,
            "recipientName": recipient_name,
            "certificateTitle": certificate_title,
            "issuerName": issuer_name,
            "issueDate": issue_date,
            "status": "PENDING",
            "createdAt": utc_now(),
            "fileName": filename,
            "contentType": content_type,
            "documentKey": key,
        }
        self.repository.put(record)
        upload_url = self.storage.create_upload_url(
            certificate_id, key, content_type, origin
        )
        return {
            "certificateId": certificate_id,
            "uploadUrl": upload_url,
            "uploadMethod": "PUT",
            "uploadHeaders": {"Content-Type": content_type},
            "uploadLimitBytes": MAX_DOCUMENT_BYTES,
        }

    def upload_local_document(self, certificate_id, content, content_type):
        record = self.repository.get(certificate_id)
        if not record or record["status"] != "PENDING":
            raise RequestError("No pending certificate upload was found.", 404)
        if not content:
            raise RequestError("The uploaded certificate document is empty.")
        if len(content) > MAX_DOCUMENT_BYTES:
            raise RequestError("Document must be 10 MB or smaller.")
        if content_type != record["contentType"]:
            raise RequestError("Uploaded file type does not match the registration.")
        self.storage.put_local(record["documentKey"], content, content_type)
        return {"uploaded": True}

    def complete_registration(self, certificate_id):
        record = self.repository.get(certificate_id)
        if not record or record["status"] != "PENDING":
            raise RequestError("No pending certificate registration was found.", 404)
        if not self.storage.document_exists(record["documentKey"]):
            raise RequestError("Upload the certificate file before completing registration.")

        document = self.storage.read_document(record["documentKey"])
        if not document:
            raise RequestError("The uploaded certificate document is empty.")
        if len(document) > MAX_DOCUMENT_BYTES:
            raise RequestError("Document must be 10 MB or smaller.")
        record["documentSha256"] = hashlib.sha256(document).hexdigest()
        record["status"] = "ACTIVE"
        record["registeredAt"] = utc_now()
        self.repository.put(record)
        return {
            "certificateId": certificate_id,
            "status": "VERIFIED",
            "verificationUrl": "/#verify?certificateId=" + certificate_id,
            "documentSha256": record["documentSha256"],
        }

    def verify(self, payload):
        if not isinstance(payload, dict):
            raise RequestError("Provide a certificate ID and recipient name.")
        certificate_id = str(payload.get("certificateId", "")).strip().upper()
        recipient_name = payload.get("recipientName")
        if not certificate_id or not isinstance(recipient_name, str) or not recipient_name.strip():
            raise RequestError("Enter both the certificate ID and certificate holder name.")

        record = self.repository.get(certificate_id)
        if (
            not record
            or record["status"] not in ("ACTIVE", "REVOKED")
            or normalise_name(record["recipientName"]) != normalise_name(recipient_name)
        ):
            return {
                "status": "NOT_FOUND",
                "message": "No matching certificate record was found. Check the ID and holder name.",
            }

        status = "REVOKED" if record["status"] == "REVOKED" else "VERIFIED"
        certificate = {
            "certificateId": record["certificateId"],
            "recipientName": record["recipientName"],
            "certificateTitle": record["certificateTitle"],
            "issuerName": record["issuerName"],
            "issueDate": record["issueDate"],
            "documentSha256": record["documentSha256"],
            "registeredAt": record["registeredAt"],
        }
        if status == "REVOKED":
            certificate["revokedAt"] = record["revokedAt"]
            certificate["revocationReason"] = record.get("revocationReason", "")
        return {"status": status, "certificate": certificate}

    def revoke(self, certificate_id, payload):
        record = self.repository.get(certificate_id)
        if not record or record["status"] != "ACTIVE":
            raise RequestError("An active certificate with this ID was not found.", 404)
        reason = ""
        if isinstance(payload, dict):
            reason = str(payload.get("reason", "")).strip()[:240]
        record["status"] = "REVOKED"
        record["revokedAt"] = utc_now()
        record["revocationReason"] = reason
        self.repository.put(record)
        return {"certificateId": certificate_id, "status": "REVOKED"}

    def dashboard(self):
        records = self.repository.list()
        counts = {
            "total": len(records),
            "verified": sum(record["status"] == "ACTIVE" for record in records),
            "revoked": sum(record["status"] == "REVOKED" for record in records),
            "pending": sum(record["status"] == "PENDING" for record in records),
        }
        certificates = [
            {
                "certificateId": record["certificateId"],
                "recipientName": record["recipientName"],
                "certificateTitle": record["certificateTitle"],
                "issueDate": record["issueDate"],
                "status": record["status"],
            }
            for record in records[:50]
        ]
        return {"stats": counts, "certificates": certificates}

    @staticmethod
    def _required_text(payload, key, max_length):
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise RequestError("Enter a value for {}.".format(key))
        value = value.strip()
        if len(value) > max_length:
            raise RequestError("{} must be {} characters or fewer.".format(key, max_length))
        return value

    @staticmethod
    def _safe_filename(filename):
        filename = PureWindowsPath(filename).name
        filename = PurePath(filename).name
        filename = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
        if filename in ("", ".", ".."):
            raise RequestError("Choose a valid document filename.")
        return filename
