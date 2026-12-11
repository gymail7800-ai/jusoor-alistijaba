# Jusoor Remote Displacement Pre-registration — Preview

## Purpose
A mobile-first Arabic RTL interface concept for remote preliminary registration and needs indication.

## Current implementation
- `remote-registration-preview.html` is a standalone browser-only prototype.
- It accepts only test/fictitious values and generates a page-local demo reference.
- No network requests, database connection, browser storage, document upload, GPS, or outbound messaging.
- Data is not retained after refresh and is not submitted to Jusoor or any partner.
- The page explicitly states that it is not official registration and does not guarantee assistance.

## Deliberately excluded
- Real names, real phone numbers, exact addresses, coordinates, identity documents, biometrics, health narratives, and file uploads.
- Automated eligibility decisions, rejection, prioritization, referral dispatch, or aid delivery.

## Required before any real intake
1. Approve a data-protection impact assessment and safeguarding review.
2. Define the responsible organization, legal/appropriate basis, purpose, data controller, retention, deletion, correction, and complaint routes.
3. Complete identity, authentication, tenant isolation, server-side authorization, RLS, encryption, audit, rate limiting, abuse prevention, backup, and incident-response controls.
4. Provide accessible alternatives for people without safe internet or devices.
5. Obtain explicit project-owner approval and partner mandate before collecting real-person data.

## Next engineering steps
- Review the form fields with humanitarian protection specialists and local partners.
- Build a server-side intake API only after security and governance gates are approved.
- Add consent versioning and a non-sensitive tracking token.
- Test low-bandwidth, mobile accessibility, duplicate handling, abuse controls, and deletion/correction workflows.
