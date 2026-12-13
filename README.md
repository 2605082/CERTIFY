# CERTIFY

**Trust the record. Verify the details.**

CERTIFY is a digital certificate registration and verification MVP for universities, employers, students, and event organisers. Issuers register a certificate and upload its original document; verifiers check its unique ID **and the certificate holder's name** against the issuer's record.

Verification returns **VERIFIED**, **REVOKED**, or **NOT_FOUND**. A missing or mismatched record is not a finding of fraud; users should check with the issuer.

> **Demo security:** The deployable hackathon MVP protects issuer actions with one shared access key. That is a useful demo gate, not individual identity verification or production-grade issuer security. Anyone who knows the key can issue or revoke records. Add real user sign-in, issuer authorisation and operational policies before using real credentials.

## What is included

- Responsive landing page, issuer dashboard, registration flow, QR code and public verification experience.
- Python API with issuer-only registration, dashboard and revocation actions.
- Private S3 document uploads using short-lived, content-type-bound upload URLs; documents are encrypted at rest and never exposed as public objects.
- DynamoDB certificate records and SHA-256 fingerprints of uploaded documents.
- A persistent local demo server using SQLite and local document storage.
- AWS SAM template for API Gateway, Lambda, DynamoDB, private S3 storage and CloudWatch function logs.
- Focused tests for registration, upload, detail matching, revocation and dashboard counts.

## Architecture

![CERTIFY AWS architecture](docs/architecture.svg)

The backend runs one Python Lambda behind an API Gateway HTTP API. DynamoDB is the system of record; uploads go straight to an S3 bucket with public access blocked, using a five-minute pre-signed PUT URL. The bucket applies AES-256 server-side encryption by default. Lambda execution logs go to CloudWatch. Amplify hosts the static frontend.

## Screenshots

These are captures from the running **local** demo using fictional certificate data; they are not evidence of an AWS deployment.

![CERTIFY responsive landing page](docs/screenshots/certify-landing.png)

![Certificate registration and generated QR code](docs/screenshots/certify-registration.png)

![Issuer dashboard](docs/screenshots/certify-dashboard.png)

![Successful public verification result](docs/screenshots/certify-verification.png)

![Revoked certificate verification result](docs/screenshots/certify-revoked.png)

## Run the demo on Windows

Python 3.9 or later is required. The local demo uses only the Python standard library.

```powershell
cd C:\path\to\LEXICON\certify
python -m unittest discover -s tests -v
python -m backend.local_server
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The **local-only demo key** is `certify-local-demo`. It is stored for the current browser session to make the local dashboard easy to try. Do not reuse this value in AWS or anywhere else.

Local registrations are saved in `local-data\certificates.sqlite3`, and private demo documents are written under `local-data\documents`. This directory is ignored by Git. Stop the server with Ctrl+C.

### Try the end-to-end flow

1. Open **Register certificate**, fill in the holder name, title, issuer and issue date, and attach a small PDF, PNG or JPEG.
2. The app creates a pending record, uploads the document, then completes registration and calculates its SHA-256 fingerprint.
3. Keep the certificate ID or scan its QR code. The QR opens the verification form with the ID filled in.
4. Enter the exact holder name and certificate ID on **Verify a certificate**. Try a different name to confirm the record will not verify.
5. Open **Issuer dashboard** to review statistics, connect with the local demo key if needed, and revoke the issued certificate. Verify it again to see **REVOKED**.

## Deploy the AWS backend

The current environment used to assemble this project does **not** have AWS CLI or AWS SAM CLI installed, and AWS credentials have not been verified. No AWS resources have been created.

1. Install and configure the AWS CLI and AWS SAM CLI using the [official AWS installation guides](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html). Authenticate in your own PowerShell session with an AWS SSO profile or the approved credential workflow; do not put credentials in project files.
2. In this directory, validate and build:

   ```powershell
   sam validate --lint --template-file template.yaml
   sam build --template-file template.yaml
   ```

3. Generate an original, long issuer access key in your password manager. The SAM deploy prompt requires a key of at least 24 characters. Keep the key private: it becomes a Lambda environment variable. Do not reuse the local demo key or commit `samconfig.toml`.
4. Start deployment and follow the prompts:

   ```powershell
   sam deploy --guided --template-file template.yaml
   ```

   Choose a unique stack name and the intended AWS Region; review the change set and the cost implications before approving resource creation. The template creates an HTTP API, Lambda execution role/function, DynamoDB table, and private S3 bucket. DynamoDB uses on-demand billing. AWS usage may incur charges.
5. Copy the `ApiUrl` CloudFormation output. Edit `frontend\config.js` and set `apiBaseUrl` to the output URL **without** an `/api` suffix. The frontend appends `/api/...` to it.
6. Publish only the contents of `frontend\` as a static Amplify app. In the Amplify hosting setup, allow the S3 upload origin for your Amplify domain in the S3 bucket's CORS `AllowedOrigins` if you want to narrow the current wildcard CORS rule. CORS does not make the bucket public; S3 public access remains blocked.
7. Test a real registration, direct private upload, detail-matched verification, revocation, and dashboard. Confirm public certificate files cannot be opened anonymously. Do not represent an untested deployment as complete.

The deployment uses a shared issuer key because individual sign-in is outside this hackathon MVP. Restrict key access, rotate it after demos, and do not store it in browser local storage. The UI keeps it in session storage only.

## Publish this project on GitHub

The current checkout is the existing **LEXICON** repository, not a CERTIFY repository. CERTIFY lives in its own folder so the unrelated LEXICON files and uncommitted changes stay untouched. No CERTIFY GitHub repository has been created or published yet; GitHub CLI and a confirmed GitHub account are not available in the current environment.

After installing GitHub CLI and completing its browser-based sign-in, open PowerShell in this folder and create a separate public repository:

```powershell
gh auth login --web --hostname github.com --git-protocol https
git init -b main
git add .
git commit -m "Build CERTIFY certificate verification MVP"
gh repo create CERTIFY --public --source=. --remote=origin --push --description "Digital certificate registration and verification platform"
```

Review the staged file list before committing. `.env`, local certificate data, generated SAM build files, and `samconfig.toml` are excluded; never force-add them. Choose a repository name and owner that are available in your GitHub account.

### Frontend configuration

```js
window.CERTIFY_CONFIG = {
  apiBaseUrl: "https://your-api-id.execute-api.your-region.amazonaws.com"
};
```

For the local server, leave this value blank. The issuer dashboard and issuer endpoints require the `X-Issuer-Key` header; public verification does not.

## API

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Health check |
| `POST` | `/api/certificates` | Issuer key | Create a pending record and short-lived upload URL |
| `POST` | `/api/certificates/{id}/complete` | Issuer key | Confirm the upload and activate the record |
| `GET` | `/api/dashboard` | Issuer key | Counts and the latest 50 records |
| `POST` | `/api/certificates/{id}/revoke` | Issuer key | Revoke an active certificate |
| `POST` | `/api/verify` | Public | Verify an ID and exact holder-name match |

Example verification request:

```json
{
  "certificateId": "CERT-20261024-A1B2C3D4E5",
  "recipientName": "Jordan Ellis"
}
```

## Project layout

```text
certify/
  backend/               Lambda handler, certificate service and local storage
  docs/                  Architecture diagram, presentation and demo scripts
  frontend/               Amplify-ready HTML, CSS and JavaScript
  tests/                  Focused standard-library unit tests
  template.yaml           AWS SAM infrastructure definition
  requirements.txt        Python AWS SDK dependency
```

## Technology

- **Frontend:** HTML, CSS, vanilla JavaScript, QRCode.js
- **API/runtime:** Amazon API Gateway HTTP API and AWS Lambda (Python 3.12)
- **Database:** Amazon DynamoDB, on-demand capacity
- **Documents:** Amazon S3, block-public-access controls, server-side encryption and short-lived pre-signed uploads
- **Hosting and operations:** AWS Amplify Hosting and Amazon CloudWatch
- **Local development:** Python standard-library HTTP server, SQLite and filesystem storage

## Presentation and demos

- [Three-minute project presentation](docs/presentation.md)
- [Certificate verification demonstration video script](docs/demo-script.md)
- [AWS architecture demonstration video script](docs/aws-architecture-demo-script.md)

## Limitations

- The one shared issuer key is suitable only for a controlled hackathon demo; it does not identify individual issuers.
- Certificate content is not machine-read or compared with uploaded document text. Verification compares the supplied ID and holder name to the issuer's registered data and reports the SHA-256 file fingerprint.
- Upload limits and supported formats are enforced by the application; do not issue presigned URLs to untrusted users.
- Dashboard totals scan the DynamoDB table. This is intentionally simple for a small demo, not a design for large production datasets.
- A certificate not found or a holder name that does not match is **not** proof that a document is fraudulent.
- These screenshots show the local flow only; replace them with deployment screenshots only after publishing and verifying a real AWS deployment.
