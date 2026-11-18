# Privacy impact assessment: DRAFT skeleton

> This is a starting structure prepared by the development team, **not** a
> legal assessment. It must be completed and signed off with qualified legal
> counsel and the relevant authorities under Rwanda's law on the protection of
> personal data and privacy (Law Nº 058/2021 of 13/10/2021, to be confirmed by
> counsel) before any real personal data is processed.

## 1. Processing overview

| Category | Examples in Imboni | Sensitivity |
|---|---|---|
| Identity | names, sex, date of birth, nationality, identifier references | Personal |
| Residence | village, residency history, household composition | Personal |
| Contacts | phone, email | Personal |
| Service & case data | requests, decisions, complaints, attachments | Personal |
| Health coverage | Mutuelle verification results | **Sensitive** |
| Social protection | programme referrals, sensitive cases | **Sensitive** |
| Accountability | audit logs, data-access logs | Personal (staff) |

## 2. Controls already implemented (see ADRs 0003–0009)

* Role + administrative-area access control enforced in the backend; deny by default.
* MFA for privileged roles; technical administrators have no data access.
* Declared purpose required, and logged, for every personal-data read.
* Identifier masking; small-cell suppression in reports; no citizen data in the admin console.
* Four-eyes rules for record corrections and payment verification.
* "Unknown is not negative" for health insurance and enrolment status.
* Append-only audit, data-access, case-event and request-history records.
* Documents type-checked, hashed, stored privately and served only through the API.
* Development uses synthetic data only.

## 3. Open questions for counsel and the data controller

1. Who is the data controller for each module, and what is the legal basis per processing purpose?
2. Registration with / notification to the supervisory authority (to be confirmed: NCSA).
3. Retention periods (see the DRAFT `RetentionPolicy` table) and archival/anonymisation rules.
4. Data residency and hosting requirements; cross-border transfer restrictions.
5. Data-sharing agreements needed for each integration slot (RSSB, IremboGov, NIDA, IMIBEREHO, …).
6. Data-subject rights procedures: access (portal covers own data), rectification
   (correction workflow), objection, complaint channels.
7. Breach notification procedure and timelines.
8. Whether offline storage on officer devices is permissible, and under which controls.
