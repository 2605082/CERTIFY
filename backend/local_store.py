import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class SQLiteRepository:
    def __init__(self, database_path):
        self.database_path = str(database_path)
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS certificates "
                "(certificate_id TEXT PRIMARY KEY, record_json TEXT NOT NULL)"
            )

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database_path)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def put(self, record):
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO certificates (certificate_id, record_json) "
                "VALUES (?, ?) ON CONFLICT(certificate_id) "
                "DO UPDATE SET record_json = excluded.record_json",
                (record["certificateId"], json.dumps(record)),
            )

    def get(self, certificate_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT record_json FROM certificates WHERE certificate_id = ?",
                (certificate_id,),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def list(self):
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT record_json FROM certificates ORDER BY rowid DESC"
            ).fetchall()
        return [json.loads(row[0]) for row in rows]


class LocalDocumentStorage:
    def __init__(self, data_directory):
        self.root = (Path(data_directory) / "documents").resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def create_upload_url(self, certificate_id, key, content_type, origin):
        return origin.rstrip("/") + "/api/upload/" + certificate_id

    def put_local(self, key, content, content_type):
        destination = (self.root / key).resolve()
        if not destination.is_relative_to(self.root):
            raise ValueError("Invalid document storage key.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)

    def read_document(self, key):
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Invalid document storage key.")
        return path.read_bytes()

    def document_exists(self, key):
        path = (self.root / key).resolve()
        return path.is_relative_to(self.root) and path.is_file()


def build_local_service():
    try:
        from .certify_service import CertificateService
    except ImportError:
        from certify_service import CertificateService

    data_directory = os.environ.get("LOCAL_DATA_DIR", "local-data")
    repository = SQLiteRepository(Path(data_directory) / "certificates.sqlite3")
    storage = LocalDocumentStorage(data_directory)
    return CertificateService(repository, storage)
