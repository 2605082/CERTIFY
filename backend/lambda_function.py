import base64
import hmac
import json
import os
from urllib.parse import unquote

try:
    from .certify_service import CertificateService, RequestError
except ImportError:
    from certify_service import CertificateService, RequestError


_service = None


def build_service():
    if os.environ.get("CERTIFY_LOCAL") == "1":
        from backend.local_store import build_local_service

        return build_local_service()

    import boto3

    dynamodb = boto3.resource("dynamodb")
    table = dynamodb.Table(os.environ["TABLE_NAME"])
    bucket = os.environ["BUCKET_NAME"]
    s3 = boto3.client("s3")
    return CertificateService(DynamoRepository(table), S3DocumentStorage(s3, bucket))


class DynamoRepository:
    def __init__(self, table):
        self.table = table

    def put(self, record):
        self.table.put_item(Item=record)

    def get(self, certificate_id):
        response = self.table.get_item(Key={"certificateId": certificate_id})
        return response.get("Item")

    def list(self):
        records = []
        response = self.table.scan()
        records.extend(response.get("Items", []))
        while response.get("LastEvaluatedKey"):
            response = self.table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
            records.extend(response.get("Items", []))
        return records


class S3DocumentStorage:
    def __init__(self, client, bucket):
        self.client = client
        self.bucket = bucket

    def create_upload_url(self, certificate_id, key, content_type, origin):
        del certificate_id, origin
        return self.client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ContentType": content_type,
            },
            ExpiresIn=300,
            HttpMethod="PUT",
        )

    def put_local(self, key, content, content_type):
        raise RequestError("Direct uploads are available only in the local demo.", 404)

    def document_exists(self, key):
        from botocore.exceptions import ClientError

        try:
            response = self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                return False
            raise
        if response.get("ContentLength", 0) > 10 * 1024 * 1024:
            raise RequestError("Document must be 10 MB or smaller.")
        return True

    def read_document(self, key):
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        return response["Body"].read(10 * 1024 * 1024 + 1)


def handler(event, context):
    del context
    global _service
    if _service is None:
        _service = build_service()
    return handle_request(event, _service, os.environ.get("ISSUER_API_KEY", ""))


def handle_request(event, service, issuer_api_key):
    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
        or "GET"
    ).upper()
    path = event.get("rawPath") or event.get("path") or "/"
    headers = {str(key).lower(): value for key, value in (event.get("headers") or {}).items()}
    if method == "OPTIONS":
        return response(204, {})

    try:
        body = parse_body(event)
        origin = headers.get("origin", "http://localhost:8000")
        if path == "/api/health" and method == "GET":
            return response(200, {"ok": True})

        if path == "/api/certificates" and method == "POST":
            require_issuer(headers, issuer_api_key)
            return response(201, service.register(body, origin))

        if path == "/api/dashboard" and method == "GET":
            require_issuer(headers, issuer_api_key)
            return response(200, service.dashboard())

        if path.startswith("/api/upload/") and method == "PUT":
            require_issuer(headers, issuer_api_key)
            certificate_id = unquote(path.rsplit("/", 1)[-1]).upper()
            content = body if isinstance(body, bytes) else body.encode("utf-8")
            content_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
            return response(
                200, service.upload_local_document(certificate_id, content, content_type)
            )

        if path.startswith("/api/certificates/") and path.endswith("/complete") and method == "POST":
            require_issuer(headers, issuer_api_key)
            certificate_id = unquote(path.split("/")[-2]).upper()
            return response(200, service.complete_registration(certificate_id))

        if path == "/api/verify" and method == "POST":
            return response(200, service.verify(body))

        if path.startswith("/api/certificates/") and path.endswith("/revoke") and method == "POST":
            require_issuer(headers, issuer_api_key)
            certificate_id = unquote(path.split("/")[-2]).upper()
            return response(200, service.revoke(certificate_id, body))

        return response(404, {"message": "This CERTIFY endpoint was not found."})
    except RequestError as error:
        return response(error.status_code, {"message": str(error)})
    except (ValueError, json.JSONDecodeError) as error:
        return response(400, {"message": str(error) or "The request body is invalid."})


def parse_body(event):
    body = event.get("body")
    if body is None or body == "":
        return {}
    if event.get("isBase64Encoded"):
        raw_body = base64.b64decode(body, validate=True)
        content_type = next(
            (
                value
                for key, value in (event.get("headers") or {}).items()
                if key.lower() == "content-type"
            ),
            "",
        )
        if content_type.lower().startswith("application/json"):
            return json.loads(raw_body.decode("utf-8"))
        return raw_body
    if isinstance(body, (dict, list)):
        return body
    return json.loads(body)


def require_issuer(headers, configured_key):
    supplied_key = headers.get("x-issuer-key", "")
    if not configured_key:
        raise RequestError("Issuer access is not configured for this deployment.", 503)
    if not hmac.compare_digest(str(supplied_key), str(configured_key)):
        raise RequestError("A valid issuer access key is required.", 401)


def response(status_code, payload):
    return {
        "statusCode": status_code,
        "headers": {
            "content-type": "application/json; charset=utf-8",
            "access-control-allow-origin": "*",
            "access-control-allow-headers": "content-type,x-issuer-key",
            "access-control-allow-methods": "GET,POST,PUT,OPTIONS",
        },
        "body": json.dumps(payload, ensure_ascii=False),
    }
