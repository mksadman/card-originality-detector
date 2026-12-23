# 04: API access and private audit log

**What to build:** only authorised callers can use the service, operators see evidence that end users cannot, and each decision leaves an audit record containing no plaintext personal data. See plan §8.2, §8.3 and §9.

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] Requests without a valid client API key are refused
- [ ] The operator response requires the operator role; client keys receive only the client response
- [ ] Rate limits apply per key and per IP
- [ ] Every verification writes an audit record with verdict, pillar results, reason codes, model hashes and policy version
- [ ] NID numbers are stored only as HMAC-SHA256 with a key held apart from the database; the field is empty until a number is decoded
- [ ] Tests show that the same number written in different formats gives the same HMAC
- [ ] Tests show that OCR text, barcode payloads and NID numbers are absent from logs and tracebacks

