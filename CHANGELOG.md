# Changelog

All notable changes to Please Backup will be documented here.

## [1.0.0] — 2026

### Initial Release

**Core Features**
- IMAP backup to EML and MBOX formats
- IMAP migration with duplicate detection
- Full migration mode (backup + upload in one flow)
- Interactive folder mapping with multilingual alias support

**Provider Support**
- Gmail (`imap.gmail.com`)
- Outlook / Hotmail / Live (`outlook.office365.com`)
- Yahoo (`imap.mail.yahoo.com`)
- iCloud / Me / Mac (`imap.mail.me.com`)
- Aruba — dual-hostname fallback (`imaps.aruba.it`, `imap.aruba.it`)
- PEC (`imaps.pec.it`)
- Any custom IMAP server via manual entry

**Reliability**
- SSL → STARTTLS → plaintext fallback with explicit user consent
- Exponential backoff retry on APPEND (3 attempts: 2s, 4s, 8s)
- NOOP keepalive every 5 minutes to prevent timeout disconnections
- Chunk-based downloads (200 emails/chunk) and index builds (500/chunk)

**Data Integrity**
- Dual fingerprint deduplication: Message-ID → SHA1 fallback
- Correct MBOX `From ` line escaping (spec-compliant)
- Timezone-aware `internaldate` preservation
- 250-char path cap with MD5 fallback for Windows compatibility

**UX**
- ASCII logo on startup
- Progress display with carriage-return in-place updates
- Disk space check before starting
- CSV credential input with header auto-detection
- Hidden password entry via `getpass`
- Per-account `backup_summary.txt` and `migration_summary.txt`
