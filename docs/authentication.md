# Authentication and private data

Registration and login use password hashes, Flask-Login sessions, CSRF-protected mutations, owner-scoped profile/saved/application records, and role checks for administrator actions. Session signing material must be private and random; production uses secure cookies over HTTPS. Administrator creation prompts for credentials interactively.

Student profiles and account-linked catalogue actions remain available. OCR, document uploads and document-result APIs have been removed. Historic document-result rows remain in the database for preservation and are not exposed by active routes.
