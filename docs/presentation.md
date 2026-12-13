# CERTIFY — three-minute project presentation

## Opening · 0:00–0:25

“A certificate can be easy to print and difficult to trust. Students may have to wait while an organisation confirms an achievement, and employers have no simple way to tell whether a document matches the issuer’s records. CERTIFY makes that check fast, clear and independent.”

## Problem and idea · 0:25–0:55

“CERTIFY lets an authorised issuer register the certificate holder, qualification, issuer and issue date. It stores a private copy of the certificate document, assigns a unique ID, and creates a QR code. A verifier enters the ID and holder’s name to check for an exact match.”

## Live product walkthrough · 0:55–1:50

“I’ll register a certificate for Jordan Ellis. The record starts as pending, while the document is uploaded to private object storage. Once the upload is confirmed, CERTIFY activates the record and calculates a SHA-256 fingerprint. The holder can share the certificate ID or QR code. A verifier scans the code and enters the holder’s name. The result shows the issuer record and fingerprint. If I change the name, the record does not verify. If the issuer revokes the certificate, future checks return REVOKED.”

## Technology and trust model · 1:50–2:30

“The static app is designed for AWS Amplify. API Gateway routes requests to a Python Lambda. DynamoDB stores certificate records, S3 stores documents with public access blocked and server-side encryption, and CloudWatch records function logs. S3 uploads use short-lived, signed URLs; the browser never needs AWS credentials. A shared issuer key protects writes in this hackathon demo, and we clearly distinguish that convenience from production identity and issuer controls.”

## Close · 2:30–3:00

“CERTIFY doesn’t label every missing document a fake. It says what it can prove: a matching registered record, a revoked record, or no matching record. That gives students, issuers and employers a simple way to put trust back into credentials.”
