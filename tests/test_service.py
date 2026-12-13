import tempfile
import unittest
from pathlib import Path

from backend.certify_service import CertificateService, RequestError
from backend.lambda_function import handle_request
from backend.local_store import LocalDocumentStorage, SQLiteRepository


class CertificateServiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        data_directory = Path(self.temporary_directory.name)
        repository = SQLiteRepository(data_directory / "certificates.sqlite3")
        storage = LocalDocumentStorage(data_directory)
        self.service = CertificateService(repository, storage)
        self.issuer_key = "a-local-test-issuer-key-with-enough-length"
        self.payload = {
            "recipientName": "  Alex   Example ",
            "certificateTitle": "Cloud Foundations",
            "issuerName": "Northstar Academy",
            "issueDate": "2026-10-24",
            "fileName": "award.pdf",
            "contentType": "application/pdf",
        }

    def tearDown(self):
        self.temporary_directory.cleanup()

    def register_and_upload(self):
        registration = self.service.register(self.payload, "http://localhost:8000")
        certificate_id = registration["certificateId"]
        self.service.upload_local_document(
            certificate_id, b"example certificate document", "application/pdf"
        )
        return certificate_id

    def test_registration_upload_and_holder_match_are_verified(self):
        certificate_id = self.register_and_upload()
        pending = self.service.verify(
            {"certificateId": certificate_id, "recipientName": "Alex Example"}
        )
        self.assertEqual(pending["status"], "NOT_FOUND")

        completed = self.service.complete_registration(certificate_id)
        self.assertEqual(completed["status"], "VERIFIED")
        verified = self.service.verify(
            {"certificateId": certificate_id.lower(), "recipientName": " alex  example "}
        )
        self.assertEqual(verified["status"], "VERIFIED")
        self.assertEqual(len(verified["certificate"]["documentSha256"]), 64)

    def test_wrong_holder_name_does_not_verify_existing_certificate(self):
        certificate_id = self.register_and_upload()
        self.service.complete_registration(certificate_id)
        result = self.service.verify(
            {"certificateId": certificate_id, "recipientName": "Someone Else"}
        )
        self.assertEqual(result["status"], "NOT_FOUND")
        self.assertNotIn("certificate", result)

    def test_revocation_and_dashboard_statistics(self):
        certificate_id = self.register_and_upload()
        self.service.complete_registration(certificate_id)
        self.service.revoke(certificate_id, {"reason": "Issued in error."})
        result = self.service.verify(
            {"certificateId": certificate_id, "recipientName": "Alex Example"}
        )
        self.assertEqual(result["status"], "REVOKED")
        stats = self.service.dashboard()["stats"]
        self.assertEqual(stats, {"total": 1, "verified": 0, "revoked": 1, "pending": 0})

    def test_issuer_routes_require_configured_key(self):
        result = handle_request(
            {
                "rawPath": "/api/dashboard",
                "requestContext": {"http": {"method": "GET"}},
                "headers": {},
            },
            self.service,
            self.issuer_key,
        )
        self.assertEqual(result["statusCode"], 401)

    def test_missing_upload_and_oversized_document_are_rejected(self):
        registration = self.service.register(self.payload, "http://localhost:8000")
        with self.assertRaises(RequestError):
            self.service.complete_registration(registration["certificateId"])
        with self.assertRaises(RequestError):
            self.service.upload_local_document(
                registration["certificateId"],
                b"x" * (10 * 1024 * 1024 + 1),
                "application/pdf",
            )


if __name__ == "__main__":
    unittest.main()
