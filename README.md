# 📧 Please Backup

```
  ____  _                    ____             _
 |  _ \| | ___  __ _ ___  __| __ )  __ _  ___| | ___  _   _ _ __
 | |_) | |/ _ \/ _` / __|/ _ \  _ \ / _` |/ __| |/ / | | | '_ \
 |  __/| |  __/ (_| \__ \  __/ |_) | (_| | (__|   <| |_| | |_) |
 |_|   |_|\___|\__,_|___/\___|____/ \__,_|\___|_|\_\\__,_| .__/
                                                           |_|
```

> **Email Backup & Migration Tool** — Back up IMAP mailboxes to EML/MBOX files and migrate them to any new server. No cloud. No subscriptions. Just Python.

[![Python](https://img.shields.io/badge/Python-3.7%2B-blue?style=flat-square&logo=python)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey?style=flat-square)]()
[![Author](https://img.shields.io/badge/Author-SamxtnZ-orange?style=flat-square)]()

---

## ✨ Features

- 📥 **Backup** emails from any IMAP server to local **EML** or **MBOX** files
- 📤 **Migrate** backed-up emails to a new IMAP server
- 🔄 **Full migration mode** — backup + upload in one flow, no re-entry needed
- 🔁 **Duplicate detection** — skips emails already on the destination
- 🔐 **SSL / STARTTLS / plaintext** — tries secure connections first, always
- 🌍 **Multilingual folder mapping** — handles Inviati, Bozze, Cestino, Enviados…
- 🔃 **Exponential backoff retry** on upload failures
- 💾 **Memory-safe streaming** — generator-based, works on any mailbox size
- 🕐 **Timezone-aware timestamps** — emails land at the right date on destination
- 🗂️ **Aruba, Gmail, Outlook, Yahoo, iCloud** — built-in quirk handling

---

## 🖥️ Supported Providers

| Provider | Auto-detected | Notes |
|---|---|---|
| Gmail | ✅ | Use [App Password](https://myaccount.google.com/apppasswords) |
| Outlook / Hotmail / Live | ✅ | Use App Password |
| Yahoo | ✅ | Use App Password |
| iCloud / Me / Mac | ✅ | Use App-Specific Password |
| Aruba | ✅ | Tries both `imaps.aruba.it` and `imap.aruba.it` |
| Any IMAP server | ✅ | Manual hostname entry if not auto-detected |

---

## 🚀 Quick Start

### Requirements

- Python 3.7 or higher
- No external libraries — uses Python standard library only

### Run

```bash
python please_backup.py
```

### Usage

```
What would you like to do?
  1. 📥 Download / Backup emails from a server
  2. 📤 Upload / Migrate emails to a new server
  3. 🔄 Full migration (backup then upload — no re-entry needed)
```

**Option 1** — Download all your emails to disk as EML and/or MBOX files.  
**Option 2** — Push a local backup to a new IMAP server.  
**Option 3** — Do both in sequence without re-entering credentials.

---

## 📂 Output Structure

```
emails_backedup/
└── user_at_gmail.com/
    ├── INBOX/
    │   ├── EML/          ← one .eml file per email
    │   └── MBOX/         ← INBOX.mbox
    ├── Sent/
    │   ├── EML/
    │   └── MBOX/
    ├── backup_summary.txt
    └── migration_summary.txt
```

---

## 🔑 App Passwords

Most providers require an **App Password** instead of your regular login password when using IMAP:

- **Gmail**: [Google Account → Security → App Passwords](https://myaccount.google.com/apppasswords)
- **Outlook**: [Microsoft Account → Security → Advanced Security](https://account.microsoft.com/security)
- **Yahoo**: [Yahoo Account Security → Generate App Password](https://login.yahoo.com/account/security)
- **iCloud**: [Apple ID → Sign-In & Security → App-Specific Passwords](https://appleid.apple.com/)

---

## 🛡️ Security Notes

- Passwords are entered via **hidden input** (`getpass`) — never shown on screen
- CSV credential files should use **App Passwords**, not your real password
- **Delete CSV files** after use — they contain sensitive credentials
- Plaintext IMAP connections require **explicit user confirmation**
- No data is ever sent anywhere except directly to your IMAP servers

---

## 🤝 Contributing

Contributions, bug reports, and feature requests are welcome!

1. **Fork** the repository
2. Create a branch: `git checkout -b feature/your-feature`
3. Commit your changes: `git commit -m 'Add your feature'`
4. Push to the branch: `git push origin feature/your-feature`
5. Open a **Pull Request**

Please use the issue templates when reporting bugs or requesting features.

---

## 🐛 Reporting Issues

Use the [Issues tab](../../issues) and choose the appropriate template:
- 🐛 **Bug Report** — something isn't working
- ✨ **Feature Request** — something you'd like to see added
- 🌐 **Provider Compatibility** — issues with a specific email provider

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

---

## 👤 Author

**SamxtnZ** · © 2026 · All rights reserved.
