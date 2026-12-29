# Security

## Report a concern privately

Use [Report a vulnerability](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/security/advisories/new) on the LARA repository for suspected unauthorized access, exposure of operational records, credential leakage or unsafe tool execution. Keep details out of public issues, pull requests and screenshots.

Include the affected commit or packaged `REVISION`, installation profile, roles involved, expected boundary and observed impact. A minimal example using synthetic records is useful. Remove tokens, cookies, credentials, hostnames, customer identifiers and case attachments. If a live credential was exposed, revoke or rotate it with its issuer and notify the operator of the affected deployment.

## Operating boundaries

- Use demo identities on loopback with the supplied synthetic data. For a shared workspace, provision individual users and use the [production configuration](docs/DEPLOYMENT.md#before-serving-a-private-workspace).
- Store secrets on the server. Keep local state, private database backups, exports and uploads outside version control. Treat exported reports as copies of the evidence visible at export time.
- Review the selected model endpoint, data handling and classification limit before using private text. A hosted provider can receive request text and permitted evidence. Rules mode makes no inference calls.
- Maintenance requests are simulations. LARA does not dispatch work or control equipment. Keep the [separate sandbox](docs/RUNTIME.md#optional-sandbox) disabled unless a dedicated service has been provisioned and reviewed.

The active implementation is described in the [runtime guide](docs/RUNTIME.md). Earlier staging scripts and buildathon plans are [archived](docs/history/) and may refer to obsolete permissions or deployment settings.
