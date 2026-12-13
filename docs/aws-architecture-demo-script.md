# AWS architecture demonstration video script

**Length:** about 90 seconds
**Setup:** Use the architecture diagram. Only show AWS resources that have actually been deployed; if presenting the local build, identify the diagram as the target architecture.

1. **Overview · 0:00–0:15**
   “The target CERTIFY architecture uses six AWS services: Amplify for static hosting, API Gateway for HTTPS endpoints, Lambda for Python application logic, DynamoDB for certificate records, S3 for private documents, and CloudWatch for Lambda logs.”
2. **Frontend and API · 0:15–0:35**
   Point to Amplify, API Gateway and Lambda.
   “The browser calls a single Lambda-backed HTTP API. Public verification is separate from issuer actions; registration, dashboard access and revocation require the issuer key.”
3. **Private document path · 0:35–0:58**
   Trace the registration upload.
   “Lambda creates a pending certificate record and signs a short-lived S3 upload URL. The browser uploads directly to S3 without receiving AWS credentials. S3 blocks public access and applies server-side encryption. Lambda confirms the upload and stores the document’s SHA-256 fingerprint.”
4. **Records and monitoring · 0:58–1:15**
   Point to DynamoDB and CloudWatch.
   “DynamoDB contains the registered holder and credential details, status and document fingerprint. Lambda function logs are sent to CloudWatch. The MVP dashboard scans records because this is intended for a small hackathon dataset.”
5. **Security scope · 1:15–1:30**
   “The single issuer key is a demo control, not full authentication. Before production, add individual sign-in and issuer authorisation, tighter S3 CORS origins, operational alerts, and reviewed data-retention policies.”
