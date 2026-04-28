#!/usr/bin/env python3
"""
Please Backup
Backs up emails from IMAP accounts to EML/MBOX files.
Uploads/migrates backed-up emails to a new IMAP server.
Supports Gmail, Outlook, Aruba, Yahoo, iCloud, and any standard IMAP server.

Created By SamxtnZ 2026
Copyright (c) 2026 SamxtnZ. All rights reserved.
"""

import imaplib
import email
import mailbox
import csv
import os
import re
import time
import socket
import shutil
import hashlib
from datetime import datetime
import getpass
import ssl
from email.utils import parsedate_to_datetime, parseaddr


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# FIX: Aruba — try both known hostnames; connect_to_imap handles fallback.
# Each domain maps to a list of hostnames tried in order.
IMAP_SERVERS = {
    'gmail.com':      ['imap.gmail.com'],
    'outlook.com':    ['outlook.office365.com'],
    'hotmail.com':    ['outlook.office365.com'],
    'live.com':       ['outlook.office365.com'],
    'yahoo.com':      ['imap.mail.yahoo.com'],
    'aol.com':        ['imap.aol.com'],
    'icloud.com':     ['imap.mail.me.com'],
    'me.com':         ['imap.mail.me.com'],
    'mac.com':        ['imap.mail.me.com'],
    # FIX: Aruba uses two different hostnames depending on account type
    'aruba.it':       ['imaps.aruba.it', 'imap.aruba.it'],
    'pec.it':         ['imaps.pec.it'],
}

# Well-known folder name aliases for auto-mapping during migration.
# FIX: Added INBOX.* dot-notation variants used by Aruba/Dovecot/cPanel.
FOLDER_ALIASES = {
    'inbox':    ['inbox'],
    'sent':     ['sent', 'sent items', 'sent messages', '[gmail]/sent mail',
                 'gesendete elemente', 'enviados', 'inviati',
                 'inbox.sent', 'inbox.sent items'],
    'drafts':   ['drafts', 'draft', '[gmail]/drafts', 'bozze', 'brouillons',
                 'inbox.drafts', 'inbox.draft'],
    'trash':    ['trash', 'deleted items', 'deleted messages', '[gmail]/trash',
                 'papelera', 'cestino', 'gelöschte elemente',
                 'inbox.trash', 'inbox.deleted', 'inbox.deleted items'],
    'junk':     ['junk', 'spam', '[gmail]/spam', 'bulk mail', 'junk email',
                 'indesiderata', 'inbox.junk', 'inbox.spam'],
    'archive':  ['archive', 'archives', '[gmail]/all mail', 'archivio',
                 'inbox.archive', 'inbox.archives'],
    'starred':  ['starred', '[gmail]/starred', 'flagged', 'inbox.flagged'],
}

# Reverse lookup: alias string → canonical name
_ALIAS_LOOKUP = {alias: canonical
                 for canonical, aliases in FOLDER_ALIASES.items()
                 for alias in aliases}

# APPEND retry settings
_APPEND_MAX_RETRIES = 3
_APPEND_RETRY_DELAYS = [2, 4, 8]   # seconds between attempts


# ---------------------------------------------------------------------------
# Shared utilities
# ---------------------------------------------------------------------------

def show_copyright():
    logo = r"""
╔═════════════════════════════════════════════════════════════════════╗
║                                                                     ║
║   ____  _                    ____             _                     ║
║  |  _ \| | ___  __ _ ___  __| __ )  __ _  ___| | ___  _   _ _ __  ║
║  | |_) | |/ _ \/ _` / __|/ _ \  _ \ / _` |/ __| |/ / | | | '_ \  ║
║  |  __/| |  __/ (_| \__ \  __/ |_) | (_| | (__|   <| |_| | |_) | ║
║  |_|   |_|\___|\__,_|___/\___|____/ \__,_|\___|_|\_\\__,_| .__/   ║
║                                                            |_|     ║
║                                                                     ║
║            📧  Email Backup & Migration Tool                        ║
║                 Created By SamxtnZ  ·  2026                        ║
║        © Copyright 2026 SamxtnZ. All rights reserved.              ║
║                                                                     ║
╚═════════════════════════════════════════════════════════════════════╝
"""
    print(logo)


def _normalize_email(addr):
    """Lowercase the email address for consistent directory naming."""
    return addr.strip().lower()


def get_imap_servers(email_address):
    """
    Return a list of IMAP hostnames to try for this email domain.
    FIX: Returns a list so multiple hostnames (e.g. Aruba) are tried in order.
    """
    domain = email_address.split('@')[1].lower()
    return IMAP_SERVERS.get(domain, [])


def sanitize_filename(filename):
    """Strip characters that are invalid in file/directory names."""
    for char in '<>:"/\\|?*':
        filename = filename.replace(char, '_')
    return filename[:100]


def safe_filepath(base_dir, filename, extension=''):
    """Return a path guaranteed to stay under 250 chars (Windows-safe)."""
    full = os.path.join(base_dir, filename + extension)
    if len(full) <= 250:
        return full
    short = hashlib.md5(filename.encode()).hexdigest()[:16]
    return os.path.join(base_dir, short + extension)


def check_disk_space(path, min_gb=1.0):
    """Warn and optionally abort if free space is low. Returns True to continue."""
    try:
        free_gb = shutil.disk_usage(path).free / (1024 ** 3)
        if free_gb < min_gb:
            print(f"⚠️  Low disk space: {free_gb:.2f} GB free "
                  f"(recommended minimum: {min_gb} GB)")
            return input("Continue anyway? (y/N): ").strip().lower() == 'y'
        print(f"💾 Disk space OK: {free_gb:.1f} GB free")
        return True
    except Exception as e:
        print(f"⚠️  Could not check disk space: {e}")
        return True


def create_backup_dir(base_dir, email_address):
    """Return (and create) the per-account backup directory."""
    # FIX: normalize email to lowercase before building dir name
    norm = _normalize_email(email_address)
    safe_email = sanitize_filename(norm.replace('@', '_at_'))
    path = os.path.join(base_dir, safe_email)
    os.makedirs(path, exist_ok=True)
    return path


def connect_to_imap(email_address, password, label=""):
    """
    Connect to an IMAP server for email_address.
    FIX: Now tries multiple hostnames per domain (e.g. both Aruba hostnames).
    Tries SSL → STARTTLS → plaintext for each hostname.
    Plaintext requires explicit user confirmation.
    Returns a logged-in imaplib connection or None.
    """
    tag = f" ({label})" if label else ""
    print(f"🔗 Connecting{tag}: {email_address}...")
    socket.setdefaulttimeout(60)

    known_servers = get_imap_servers(email_address)
    if not known_servers:
        print("❌ Auto-detection failed. Please enter IMAP details manually.")
        manual = input("🔧 IMAP Server (e.g., mail.example.com): ").strip()
        if not manual:
            return None
        known_servers = [manual]

    security_attempts = [
        {"ssl": True,  "port": 993, "starttls": False,
         "description": "SSL (port 993)"},
        {"ssl": False, "port": 143, "starttls": True,
         "description": "STARTTLS (port 143)"},
        {"ssl": False, "port": 143, "starttls": False,
         "description": "unencrypted (port 143)", "warn": True},
    ]

    plaintext_confirmed = False

    for imap_server in known_servers:
        for attempt in security_attempts:
            if attempt.get("warn"):
                if not plaintext_confirmed:
                    print(f"⚠️  SSL and STARTTLS failed for {imap_server}.")
                    ans = input(
                        "⚠️  Try UNENCRYPTED? Password sent in plaintext. (y/N): "
                    ).strip().lower()
                    if ans != 'y':
                        print("❌ Unencrypted connection refused.")
                        break
                    plaintext_confirmed = True  # don't ask again for next hostname

            try:
                if attempt["ssl"]:
                    ctx = ssl.create_default_context()
                    imap = imaplib.IMAP4_SSL(
                        imap_server, attempt["port"], ssl_context=ctx)
                else:
                    imap = imaplib.IMAP4(imap_server, attempt["port"])
                    if attempt["starttls"]:
                        imap.starttls()

                imap.login(email_address, password)
                print(f"✅ Connected via {attempt['description']} to {imap_server}")
                return imap

            except Exception as e:
                print(f"⚠️  Failed {attempt['description']} on {imap_server}: {e}")

    print(f"❌ Could not connect to {email_address}")
    return None


def send_noop(imap):
    """Keep the IMAP connection alive. Called periodically during long operations."""
    try:
        imap.noop()
    except Exception:
        pass


def get_all_folders(imap):
    """Return a list of all folder names on the server."""
    try:
        status, raw_list = imap.list()
        if status != 'OK':
            return ['INBOX']

        folder_list = []
        for entry in raw_list:
            entry_str = entry.decode() if isinstance(entry, bytes) else entry
            name = None

            # Method 1: (\Flags) "delim" "Folder Name"
            m = re.search(r'\([^)]*\)\s+"[^"]*"\s+"([^"]*)"', entry_str)
            if m:
                name = m.group(1).strip()

            # Method 2: (\Flags) "delim" FolderName
            if name is None:
                m = re.search(r'\([^)]*\)\s+"[^"]*"\s+([^\s]+)', entry_str)
                if m:
                    name = m.group(1).strip()

            # Method 3: last quoted segment
            if name is None and '"' in entry_str:
                for part in reversed(entry_str.split('"')):
                    p = part.strip()
                    if p and p not in ['.', '/', '\\']:
                        name = p
                        break

            # Method 4: last space-delimited token
            if name is None:
                parts = entry_str.split()
                if len(parts) >= 3:
                    name = parts[-1].strip()

            if name is not None:
                name = name.strip('"').strip("'").strip()
                if name and name not in ['.', '..', '', '/', '\\']:
                    if name not in folder_list:
                        folder_list.append(name)

        # Fallback: probe known names
        if not folder_list:
            for candidate in ['INBOX', 'Sent', 'Drafts', 'Trash', 'Junk', 'Spam']:
                try:
                    s, _ = imap.select(f'"{candidate}"', readonly=True)
                    if s == 'OK':
                        folder_list.append(candidate)
                except Exception:
                    continue

        if not any('INBOX' in f.upper() for f in folder_list):
            folder_list.insert(0, 'INBOX')

        return folder_list or ['INBOX']

    except Exception as e:
        print(f"⚠️  Error listing folders: {e}")
        return ['INBOX']


def ensure_folder_exists(imap, folder_name):
    """
    Select folder_name on imap. Create it if it does not exist.
    Returns True on success, False on failure.
    """
    for variant in [folder_name, f'"{folder_name}"']:
        try:
            status, _ = imap.select(variant)
            if status == 'OK':
                return True
        except Exception:
            continue

    # Folder missing — create it
    try:
        status, _ = imap.create(f'"{folder_name}"')
        if status == 'OK':
            print(f"   📁 Created folder: {folder_name}")
            status, _ = imap.select(f'"{folder_name}"')
            return status == 'OK'
    except Exception as e:
        print(f"   ⚠️  Could not create folder '{folder_name}': {e}")

    return False


# ---------------------------------------------------------------------------
# MBOX writer (used during download)
# ---------------------------------------------------------------------------

def create_mbox_writer(filepath):
    """Return a ManualMboxWriter ready for appending, or None on failure."""

    class ManualMboxWriter:
        def __init__(self, path):
            self.filepath = path
            self.file = None
            self.message_count = 0

        def open(self):
            try:
                os.makedirs(os.path.dirname(self.filepath), exist_ok=True)
                self.file = open(self.filepath, 'wb')
                return True
            except Exception as e:
                print(f"❌ Could not open MBOX file: {e}")
                return False

        def add(self, email_message):
            if not self.file:
                return False
            try:
                raw_sender = email_message.get('From', 'unknown@unknown.com')
                _, sender = parseaddr(raw_sender)
                sender = sender or 'unknown@unknown.com'

                date_str = email_message.get('Date', '')
                try:
                    if date_str:
                        date_str = parsedate_to_datetime(date_str).strftime(
                            '%a %b %d %H:%M:%S %Y')
                    else:
                        date_str = datetime.now().strftime('%a %b %d %H:%M:%S %Y')
                except Exception:
                    date_str = datetime.now().strftime('%a %b %d %H:%M:%S %Y')

                self.file.write(f"From {sender} {date_str}\n".encode('utf-8'))

                email_bytes = email_message.as_bytes()
                escaped = b'\n'.join(
                    b'>' + ln if ln.startswith(b'From ') else ln
                    for ln in email_bytes.split(b'\n')
                )
                self.file.write(escaped)
                if not escaped.endswith(b'\n'):
                    self.file.write(b'\n')
                self.file.write(b'\n')
                self.file.flush()
                self.message_count += 1
                return True
            except Exception as e:
                print(f"❌ MBOX write error: {e}")
                return False

        def close(self):
            if self.file:
                try:
                    self.file.flush()
                    self.file.close()
                    if os.path.exists(self.filepath):
                        size = os.path.getsize(self.filepath)
                        print(f"✅ MBOX closed: {self.filepath} "
                              f"({size:,} bytes, {self.message_count} messages)")
                        return size > 0
                except Exception as e:
                    print(f"⚠️  Error closing MBOX: {e}")
            return False

    w = ManualMboxWriter(filepath)
    return w if w.open() else None


# ---------------------------------------------------------------------------
# Download / backup
# ---------------------------------------------------------------------------

def backup_folder(imap, folder_name, backup_dir, export_formats):
    """Download all emails in folder_name and save to disk."""
    mbox_writer  = None
    mbox_failed  = False
    format_dirs  = {}
    safe_folder  = sanitize_filename(folder_name)
    downloaded   = 0
    last_noop    = time.time()

    try:
        selected = False
        for variant in [folder_name, f'"{folder_name}"', f"'{folder_name}'"]:
            try:
                status, messages = imap.select(variant, readonly=True)
                if status == 'OK':
                    selected = True
                    break
            except Exception:
                continue

        if not selected:
            print(f"⚠️  Could not select folder: {folder_name}")
            return 0

        total_on_server = int(messages[0])
        if total_on_server == 0:
            print(f"📁 {folder_name}: empty, skipping")
            return 0

        print(f"📁 {folder_name}: {total_on_server} emails")

        folder_dir = os.path.join(backup_dir, safe_folder)
        for fmt in export_formats:
            d = os.path.join(folder_dir, fmt.upper())
            os.makedirs(d, exist_ok=True)
            format_dirs[fmt] = d

        if 'mbox' in export_formats:
            mbox_path = os.path.join(format_dirs['mbox'], f"{safe_folder}.mbox")
            mbox_writer = create_mbox_writer(mbox_path)
            if mbox_writer is None:
                print("❌ MBOX writer failed — skipping MBOX for this folder")
                mbox_failed = True

        status, search_data = imap.search(None, 'ALL')
        if status != 'OK':
            print(f"⚠️  Search failed in {folder_name}")
            return 0

        all_ids = search_data[0].split()
        total   = len(all_ids)

        for chunk_start in range(0, total, 200):
            for i, eid in enumerate(all_ids[chunk_start:chunk_start + 200], 1):
                g = chunk_start + i
                print(f"\r   📧 {g}/{total} ({g/total*100:.1f}%) saved:{downloaded}",
                      end='', flush=True)

                if time.time() - last_noop > 300:
                    send_noop(imap)
                    last_noop = time.time()

                try:
                    status, data = imap.fetch(eid, '(RFC822)')
                    if status != 'OK' or not data or not data[0]:
                        continue
                    raw = data[0][1]
                    if not raw:
                        continue

                    msg = email.message_from_bytes(raw)

                    if 'eml' in export_formats:
                        subj  = sanitize_filename(msg.get('Subject', 'No Subject'))
                        fpath = safe_filepath(format_dirs['eml'],
                                              f"{eid.decode()}_{subj}", '.eml')
                        try:
                            with open(fpath, 'wb') as f:
                                f.write(raw)
                        except Exception as e:
                            print(f"\n⚠️  EML write error: {e}")

                    if 'mbox' in export_formats and mbox_writer and not mbox_failed:
                        mbox_writer.add(msg)

                    downloaded += 1

                except Exception as e:
                    print(f"\n⚠️  Error on email {eid}: {e}")

        print(f"\n✅ {folder_name}: {downloaded}/{total} downloaded")
        return downloaded

    except Exception as e:
        print(f"❌ Backup error in {folder_name}: {e}")
        return 0

    finally:
        if mbox_writer and not mbox_failed:
            print(f"\n🔄 Closing MBOX for {folder_name}...")
            mbox_writer.close()


def backup_account(email_address, password, base_dir, export_formats):
    """Backup all folders of one account to disk."""
    # FIX: normalize email to lowercase for consistent directory naming
    email_address = _normalize_email(email_address)

    print(f"\n{'='*60}")
    print(f"🚀 Backing up: {email_address}")
    print(f"📦 Formats: {', '.join(export_formats).upper()}")
    print('='*60)

    imap = connect_to_imap(email_address, password, label="source")
    if not imap:
        return False

    try:
        account_dir = create_backup_dir(base_dir, email_address)
        print(f"📂 Directory: {account_dir}")

        folders = get_all_folders(imap)
        print(f"📁 {len(folders)} folder(s): {', '.join(folders)}")

        total = sum(
            backup_folder(imap, f, account_dir, export_formats)
            for f in folders
        )

        print(f"\n🎉 Backup done — {total} emails saved")

        with open(os.path.join(account_dir, "backup_summary.txt"),
                  'w', encoding='utf-8') as f:
            f.write("Email Backup Summary\n")
            f.write("Please Backup — Created By SamxtnZ 2026\n")
            f.write("=" * 40 + "\n")
            f.write(f"Account:      {email_address}\n")
            f.write(f"Date:         {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Formats:      {', '.join(export_formats).upper()}\n")
            f.write(f"Total emails: {total}\n")
            f.write(f"Folders:      {', '.join(folders)}\n")
            f.write("=" * 40 + "\n")
            f.write("Copyright (c) 2026 SamxtnZ. All rights reserved.\n")

        return True

    except Exception as e:
        print(f"❌ Backup error: {e}")
        return False

    finally:
        try:
            imap.close()
            imap.logout()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Duplicate detection helpers
# ---------------------------------------------------------------------------

def _message_fingerprint(msg):
    """
    Return a stable fingerprint for an email message.
    Uses Message-ID if present; falls back to SHA-1 of Date+From+Subject+size.
    """
    mid = (msg.get('Message-ID') or '').strip()
    if mid:
        return mid

    date    = (msg.get('Date')    or '').strip()
    sender  = (msg.get('From')    or '').strip()
    subject = (msg.get('Subject') or '').strip()
    size    = str(len(msg.as_bytes()))
    raw     = f"{date}|{sender}|{subject}|{size}"
    return "fp:" + hashlib.sha1(raw.encode()).hexdigest()


def build_destination_index(imap, folder_name):
    """
    Fetch headers-only for every email in folder_name on the destination.
    Returns a set of fingerprint strings for duplicate detection.
    FIX: Prints the right message when folder doesn't exist yet (new folder).
    """
    existing = set()

    folder_found = False
    for variant in [folder_name, f'"{folder_name}"']:
        try:
            status, _ = imap.select(variant, readonly=True)
            if status == 'OK':
                folder_found = True
                break
        except Exception:
            continue

    if not folder_found:
        # New folder on destination — no duplicates possible
        print(f"   🆕 '{folder_name}' is new on destination — no duplicates to check")
        return existing

    try:
        status, search_data = imap.search(None, 'ALL')
        if status != 'OK' or not search_data[0]:
            print(f"   ✅ '{folder_name}' is empty on destination")
            return existing

        all_ids = search_data[0].split()
        total   = len(all_ids)
        if total == 0:
            print(f"   ✅ '{folder_name}' is empty on destination")
            return existing

        print(f"   🔍 Indexing {total} existing message(s) in '{folder_name}'...")

        for chunk_start in range(0, total, 500):
            chunk    = all_ids[chunk_start:chunk_start + 500]
            id_range = b','.join(chunk)
            try:
                status, data = imap.fetch(id_range, '(BODY.PEEK[HEADER])')
                if status != 'OK' or not data:
                    continue
                for item in data:
                    if isinstance(item, tuple) and item[1]:
                        msg = email.message_from_bytes(item[1])
                        existing.add(_message_fingerprint(msg))
            except Exception as e:
                print(f"   ⚠️  Index chunk error: {e}")

    except Exception as e:
        print(f"   ⚠️  Could not index '{folder_name}': {e}")

    # FIX: Only print the indexed count when we actually scanned messages
    print(f"   ✅ {len(existing)} fingerprint(s) indexed in '{folder_name}'")
    return existing


# ---------------------------------------------------------------------------
# Folder mapping
# ---------------------------------------------------------------------------

def _canonical(folder_name):
    """Map a folder name to its canonical alias, or return None."""
    return _ALIAS_LOOKUP.get(folder_name.lower().strip(), None)


def build_folder_mapping(backup_folders, dest_folders):
    """
    Interactively build a {source_folder: dest_folder} mapping.
    Auto-suggests matches; user confirms or overrides each one.
    Returns the confirmed mapping dict, or {} if cancelled.
    """
    print("\n" + "="*60)
    print("📋 FOLDER MAPPING")
    print("="*60)
    print("Map each backup folder to a destination folder.")
    print("Press Enter to accept the suggestion, or type a new name.\n")

    dest_by_canonical = {}
    for df in dest_folders:
        canon = _canonical(df)
        if canon:
            dest_by_canonical[canon] = df

    mapping = {}

    for src in backup_folders:
        canon = _canonical(src)

        if canon and canon in dest_by_canonical:
            suggestion = dest_by_canonical[canon]
        elif src in dest_folders:
            suggestion = src
        elif canon:
            suggestion = canon.capitalize()
        else:
            suggestion = src

        print(f"  Source folder : {src}")
        print(f"  Suggestion    : {suggestion}")
        answer = input(
            "  Destination   : [Enter=accept / type new name / s=skip] "
        ).strip()

        if answer.lower() == 's':
            print(f"  ⏭️  Skipping '{src}'\n")
            continue
        mapping[src] = answer if answer else suggestion
        print(f"  ✅ '{src}' → '{mapping[src]}'\n")

    if not mapping:
        print("❌ No folders mapped.")
        return {}

    print("📋 Final mapping:")
    for src, dst in mapping.items():
        print(f"   {src:40s} → {dst}")

    if input("\nProceed with this mapping? (y/N): ").strip().lower() != 'y':
        print("❌ Upload cancelled.")
        return {}

    return mapping


# ---------------------------------------------------------------------------
# Upload / migration
# ---------------------------------------------------------------------------

def _count_eml_files(eml_dir):
    """Count .eml files in a directory without loading them."""
    if not os.path.isdir(eml_dir):
        return 0
    return sum(1 for f in os.listdir(eml_dir) if f.lower().endswith('.eml'))


def _count_mbox_messages(mbox_path):
    """Count messages in an MBOX file without loading bodies."""
    if not os.path.isfile(mbox_path):
        return 0
    count = 0
    try:
        mbox = mailbox.mbox(mbox_path, create=False)
        for _ in mbox.keys():
            count += 1
        mbox.close()
    except Exception:
        pass
    return count


def _collect_messages_from_eml(eml_dir):
    """Yield (raw_bytes, email.message) for every .eml file in eml_dir."""
    if not os.path.isdir(eml_dir):
        return
    for fname in sorted(os.listdir(eml_dir)):
        if not fname.lower().endswith('.eml'):
            continue
        fpath = os.path.join(eml_dir, fname)
        try:
            with open(fpath, 'rb') as f:
                raw = f.read()
            msg = email.message_from_bytes(raw)
            yield raw, msg
        except Exception as e:
            print(f"\n⚠️  Could not read EML '{fname}': {e}")


def _collect_messages_from_mbox(mbox_path):
    """Yield (raw_bytes, email.message) for every message in an MBOX file."""
    if not os.path.isfile(mbox_path):
        return
    try:
        mbox = mailbox.mbox(mbox_path, create=False)
        for msg in mbox:
            try:
                raw = msg.as_bytes()
                yield raw, msg
            except Exception as e:
                print(f"\n⚠️  Could not read MBOX message: {e}")
        mbox.close()
    except Exception as e:
        print(f"\n⚠️  Could not open MBOX '{mbox_path}': {e}")


def _append_with_retry(imap_dst, dest_folder, raw, internaldate):
    """
    Attempt IMAP APPEND with exponential-backoff retry.
    FIX: Transient failures (rate limits, brief drops) are retried up to 3 times.
    Returns True on success, False after all retries exhausted.
    """
    for attempt in range(_APPEND_MAX_RETRIES):
        for variant in [dest_folder, f'"{dest_folder}"']:
            try:
                status, _ = imap_dst.append(variant, None, internaldate, raw)
                if status == 'OK':
                    return True
            except Exception:
                continue

        if attempt < _APPEND_MAX_RETRIES - 1:
            delay = _APPEND_RETRY_DELAYS[attempt]
            print(f"\n   ⚠️  APPEND attempt {attempt+1} failed — retrying in {delay}s...")
            time.sleep(delay)

    return False


def upload_folder(imap_dst, dest_folder, source_dir, source_format,
                  existing_fingerprints):
    """
    Upload all messages from source_dir (EML or MBOX) into dest_folder
    on imap_dst, skipping duplicates.
    FIX: Uses generators — no full load into RAM.
    FIX: MBOX fallback path removed; uses single correct path.
    FIX: timetuple() replaced with direct datetime for timezone preservation.
    FIX: APPEND uses retry with backoff.
    Returns (uploaded_count, skipped_count, failed_count).
    """
    uploaded  = 0
    skipped   = 0
    failed    = 0
    last_noop = time.time()

    # Ensure the destination folder exists
    if not ensure_folder_exists(imap_dst, dest_folder):
        print(f"❌ Cannot access or create destination folder '{dest_folder}'")
        return 0, 0, 0

    # Resolve source and get total count without loading all messages into RAM
    if source_format == 'eml':
        # source_dir is already the EML sub-directory (e.g. account/INBOX/EML)
        total    = _count_eml_files(source_dir)
        messages = _collect_messages_from_eml(source_dir)
    else:
        # FIX: Single correct MBOX path — no wrong fallback
        # source_dir = account_dir/folder_name
        # MBOX lives at: account_dir/folder_name/MBOX/folder_name.mbox
        mbox_name = os.path.basename(source_dir) + '.mbox'
        mbox_path = os.path.join(source_dir, 'MBOX', mbox_name)

        if not os.path.isfile(mbox_path):
            print(f"   ❌ MBOX file not found: {mbox_path}")
            return 0, 0, 0

        total    = _count_mbox_messages(mbox_path)
        messages = _collect_messages_from_mbox(mbox_path)

    if total == 0:
        print(f"   📭 No messages found for '{dest_folder}'")
        return 0, 0, 0

    print(f"   📤 {total} message(s) to process for '{dest_folder}'")

    for i, (raw, msg) in enumerate(messages, 1):
        print(f"\r   📨 {i}/{total} — uploaded:{uploaded} "
              f"skipped:{skipped} failed:{failed}",
              end='', flush=True)

        if time.time() - last_noop > 300:
            send_noop(imap_dst)
            last_noop = time.time()

        # Duplicate check
        fp = _message_fingerprint(msg)
        if fp in existing_fingerprints:
            skipped += 1
            continue

        # FIX: Preserve timezone — pass aware datetime directly, no timetuple()
        internaldate = None
        date_header  = msg.get('Date', '')
        if date_header:
            try:
                dt = parsedate_to_datetime(date_header)
                # Only use if timezone-aware; naive datetimes would shift timestamps
                if dt.tzinfo is not None:
                    internaldate = dt
            except Exception:
                pass

        # FIX: APPEND with retry
        if _append_with_retry(imap_dst, dest_folder, raw, internaldate):
            existing_fingerprints.add(fp)
            uploaded += 1
        else:
            print(f"\n⚠️  APPEND permanently failed for message {i}")
            failed += 1

    print(f"\n   ✅ '{dest_folder}': "
          f"{uploaded} uploaded, {skipped} skipped (duplicates), "
          f"{failed} failed")
    return uploaded, skipped, failed


def upload_account(backup_dir, source_email, dest_email, dest_password,
                   source_format):
    """
    Upload a backed-up account to a new IMAP server.
    FIX: folder scan relies solely on isdir() — no fragile .txt exclusions.
    """
    # FIX: normalize both emails
    source_email = _normalize_email(source_email)
    dest_email   = _normalize_email(dest_email)

    print(f"\n{'='*60}")
    print(f"🚀 Migration: {source_email}  →  {dest_email}")
    print(f"📦 Source format: {source_format.upper()}")
    print('='*60)

    account_backup = os.path.join(
        backup_dir,
        sanitize_filename(source_email.replace('@', '_at_'))
    )
    if not os.path.isdir(account_backup):
        print(f"❌ Backup not found: {account_backup}")
        return False

    # FIX: use isdir() only — no special-casing for .txt or __pycache__
    backup_folders = [
        d for d in os.listdir(account_backup)
        if os.path.isdir(os.path.join(account_backup, d))
    ]

    if not backup_folders:
        print("❌ No backup folders found.")
        return False

    print(f"📁 Backup folders found: {', '.join(backup_folders)}")

    imap_dst = connect_to_imap(dest_email, dest_password, label="destination")
    if not imap_dst:
        return False

    try:
        dest_folders = get_all_folders(imap_dst)
        print(f"📁 Destination folders: {', '.join(dest_folders)}")

        folder_map = build_folder_mapping(backup_folders, dest_folders)
        if not folder_map:
            return False

        total_uploaded = 0
        total_skipped  = 0
        total_failed   = 0

        for src_folder, dst_folder in folder_map.items():
            src_folder_dir = os.path.join(account_backup, src_folder)
            print(f"\n📂 Processing: '{src_folder}' → '{dst_folder}'")

            if source_format == 'eml':
                src_path = os.path.join(src_folder_dir, 'EML')
            else:
                # FIX: pass the folder dir; upload_folder builds the correct MBOX path
                src_path = src_folder_dir

            existing = build_destination_index(imap_dst, dst_folder)

            u, s, f = upload_folder(
                imap_dst, dst_folder, src_path, source_format, existing
            )
            total_uploaded += u
            total_skipped  += s
            total_failed   += f

        summary_path = os.path.join(account_backup, "migration_summary.txt")
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write("Email Migration Summary\n")
            f.write("Please Backup — Created By SamxtnZ 2026\n")
            f.write("=" * 40 + "\n")
            f.write(f"Source account:      {source_email}\n")
            f.write(f"Destination account: {dest_email}\n")
            f.write(f"Migration date:      "
                    f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Source format:       {source_format.upper()}\n")
            f.write(f"Uploaded:            {total_uploaded}\n")
            f.write(f"Skipped (dupes):     {total_skipped}\n")
            f.write(f"Failed:              {total_failed}\n")
            f.write("\nFolder mapping:\n")
            for s2, d2 in folder_map.items():
                f.write(f"  {s2:40s} → {d2}\n")
            f.write("=" * 40 + "\n")
            f.write("Copyright (c) 2026 SamxtnZ. All rights reserved.\n")

        print(f"\n{'='*60}")
        print("🏁 MIGRATION COMPLETED")
        print(f"   ✅ Uploaded : {total_uploaded}")
        print(f"   ⏭️  Skipped  : {total_skipped} (already on destination)")
        print(f"   ❌ Failed   : {total_failed}")
        print(f"   📄 Summary  : {summary_path}")
        print('='*60)
        return True

    except Exception as e:
        print(f"❌ Migration error: {e}")
        return False

    finally:
        try:
            imap_dst.close()
            imap_dst.logout()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Credential helpers
# ---------------------------------------------------------------------------

def read_credentials_csv(csv_file):
    """Read (email, password) pairs from a CSV file."""
    credentials = []
    try:
        with open(csv_file, 'r', encoding='utf-8') as fh:
            reader = csv.reader(fh, quotechar='"', skipinitialspace=True)
            first = next(reader, None)
            if not first:
                print("❌ CSV is empty.")
                return []

            row_num = 2
            if any(h.lower() in ['email', 'password', 'user', 'pass', 'mail']
                   for h in first):
                print("📋 Header row detected, skipping...")
            else:
                if len(first) >= 2:
                    e = first[0].strip().strip('"')
                    p = first[1].strip().strip('"')
                    if e and p:
                        credentials.append((e, p))
                        print(f"✅ Row 1: {e}")

            for row in reader:
                if len(row) >= 2:
                    e = row[0].strip().strip('"')
                    p = row[1].strip().strip('"')
                    if e and p:
                        credentials.append((e, p))
                        print(f"✅ Row {row_num}: {e}")
                    else:
                        print(f"⚠️  Row {row_num}: empty field(s)")
                else:
                    print(f"⚠️  Row {row_num}: invalid format")
                row_num += 1

        print(f"\n📊 {len(credentials)} account(s) loaded")
        return credentials

    except FileNotFoundError:
        print(f"❌ File not found: {csv_file}")
        return []
    except Exception as e:
        print(f"❌ CSV read error: {e}")
        return []


def get_manual_credentials(prompt="📧 Email (or Enter to finish): "):
    """Interactively collect (email, password) pairs."""
    credentials = []
    print("\n📝 Manual credential entry — press Enter with empty email to finish.\n")

    while True:
        print(f"--- Account #{len(credentials) + 1} ---")
        addr = input(prompt).strip()
        if not addr:
            break
        if '@' not in addr or '.' not in addr.split('@')[1]:
            print("⚠️  Invalid email format.\n")
            continue
        pw = getpass.getpass("🔐 Password (hidden): ")
        if not pw:
            print("⚠️  Password cannot be empty.\n")
            continue
        credentials.append((addr, pw))
        print(f"✅ Added: {addr}\n")
        if input("➕ Add another? (y/N): ").strip().lower() != 'y':
            break

    return credentials


# ---------------------------------------------------------------------------
# Main menu
# FIX: menu_backup() returns (backup_base, emails_list) so full-migration
#      mode (choice 3) can pass those values directly into menu_upload(),
#      avoiding duplicate prompts and case-mismatch failures.
# ---------------------------------------------------------------------------

def menu_backup():
    """
    Handle the Download / Backup flow.
    Returns (backup_base_dir, list_of_email_addresses) so the full-migration
    mode can skip re-entering the same information.
    """
    print("\n📦 Choose export format:")
    print("  1. EML   — one .eml file per email")
    print("  2. MBOX  — single mailbox file per folder")
    print("  3. Both")

    while True:
        c = input("Choice (1/2/3): ").strip()
        formats = []
        if '3' in c:
            formats = ['eml', 'mbox']
            break
        if '1' in c:
            formats.append('eml')
        if '2' in c:
            formats.append('mbox')
        if formats:
            break
        print("⚠️  Enter 1, 2, or 3.")

    print(f"✅ Format(s): {', '.join(formats).upper()}")

    print("\nCredential input:")
    print("  1. CSV file")
    print("  2. Manual entry")

    while True:
        c = input("Choice (1/2): ").strip()
        if c in ['1', '2']:
            break
        print("⚠️  Enter 1 or 2.")

    if c == '1':
        print("\n⚠️  Security note: plaintext CSV is risky — use app passwords "
              "and delete the file after use.")
        path = input("📁 CSV path: ").strip()
        if not os.path.exists(path):
            print("❌ File not found.")
            return None, []
        creds = read_credentials_csv(path)
    else:
        creds = get_manual_credentials()

    if not creds:
        print("❌ No accounts to back up.")
        return None, []

    backup_base = "emails_backedup"
    os.makedirs(backup_base, exist_ok=True)
    print(f"\n📂 Backup root: {os.path.abspath(backup_base)}")

    if not check_disk_space(backup_base):
        print("❌ Cancelled — insufficient disk space.")
        return None, []

    print(f"\n🔄 {len(creds)} account(s) queued")
    if input("Continue? (y/N): ").strip().lower() != 'y':
        print("❌ Cancelled.")
        return None, []

    t0 = time.time()
    ok = sum(backup_account(addr, pw, backup_base, formats) for addr, pw in creds)

    print(f"\n{'='*60}")
    print("🏁 BACKUP DONE")
    print(f"   ✅ {ok}/{len(creds)} successful")
    print(f"   ⏱️  {(time.time()-t0)/60:.1f} min")
    print(f"   📂 {os.path.abspath(backup_base)}")
    print('='*60)

    # Return info for full-migration mode
    return backup_base, [_normalize_email(addr) for addr, _ in creds]


def menu_upload(prefill_backup_base=None, prefill_src_email=None):
    """
    Handle the Upload / Migrate to new server flow.
    FIX: Accepts pre-filled values from full-migration mode so the user
         doesn't have to re-enter the backup directory and source email.
    """
    print("\n" + "="*60)
    print("📤 UPLOAD / MIGRATE TO NEW SERVER")
    print("="*60)

    # Backup root
    if prefill_backup_base:
        backup_base = prefill_backup_base
        print(f"📂 Using backup directory: {backup_base}")
    else:
        backup_base = input("📂 Backup root directory [emails_backedup]: ").strip()
        if not backup_base:
            backup_base = "emails_backedup"

    if not os.path.isdir(backup_base):
        print(f"❌ Directory not found: {backup_base}")
        return

    # List available account backups
    account_dirs = [
        d for d in os.listdir(backup_base)
        if os.path.isdir(os.path.join(backup_base, d)) and not d.startswith('.')
    ]
    if not account_dirs:
        print("❌ No account backups found in that directory.")
        return

    # Source email
    if prefill_src_email:
        src_email = prefill_src_email
        print(f"📧 Using source email: {src_email}")
    else:
        print("\nAvailable account backups:")
        for i, d in enumerate(account_dirs, 1):
            print(f"  {i}. {d}")
        src_email = input(
            "\nSource account email (used to locate the backup folder): "
        ).strip()
        if not src_email:
            print("❌ No source email entered.")
            return

    # FIX: normalize email for consistent directory lookup
    src_email = _normalize_email(src_email)

    account_dir = os.path.join(
        backup_base,
        sanitize_filename(src_email.replace('@', '_at_'))
    )
    if not os.path.isdir(account_dir):
        print(f"❌ Backup not found for {src_email} (looked in: {account_dir})")
        return

    # Detect available formats
    available_formats = []
    for folder in os.listdir(account_dir):
        folder_path = os.path.join(account_dir, folder)
        if not os.path.isdir(folder_path):
            continue
        if os.path.isdir(os.path.join(folder_path, 'EML')):
            if 'eml' not in available_formats:
                available_formats.append('eml')
        if os.path.isdir(os.path.join(folder_path, 'MBOX')):
            if 'mbox' not in available_formats:
                available_formats.append('mbox')

    if not available_formats:
        print(f"❌ No EML or MBOX data found in {account_dir}")
        return

    if len(available_formats) == 1:
        source_format = available_formats[0]
        print(f"✅ Source format auto-detected: {source_format.upper()}")
    else:
        print(f"\nAvailable formats: {', '.join(f.upper() for f in available_formats)}")
        while True:
            c = input("Use which format? (eml / mbox): ").strip().lower()
            if c in available_formats:
                source_format = c
                break
            print(f"⚠️  Choose from: {', '.join(available_formats)}")

    # Destination credentials
    print("\n📧 Destination server credentials")
    dest_email = input("📧 Destination email address: ").strip()
    if not dest_email:
        print("❌ No destination email entered.")
        return
    dest_password = getpass.getpass("🔐 Destination password (hidden): ")
    if not dest_password:
        print("❌ Password cannot be empty.")
        return

    print("\n🔄 Ready to migrate")
    print(f"   Source  : {src_email}  ({source_format.upper()} in {account_dir})")
    print(f"   Dest    : {dest_email}")
    if input("Continue? (y/N): ").strip().lower() != 'y':
        print("❌ Cancelled.")
        return

    t0 = time.time()
    upload_account(backup_base, src_email, dest_email, dest_password, source_format)
    print(f"\n⏱️  Total time: {(time.time()-t0)/60:.1f} min")


def main():
    show_copyright()

    print("\nWhat would you like to do?")
    print("  1. 📥 Download / Backup emails from a server")
    print("  2. 📤 Upload / Migrate emails to a new server")
    print("  3. 🔄 Full migration (backup then upload — no re-entry needed)")

    while True:
        choice = input("\nChoice (1/2/3): ").strip()
        if choice in ['1', '2', '3']:
            break
        print("⚠️  Enter 1, 2, or 3.")

    if choice == '1':
        menu_backup()

    elif choice == '2':
        menu_upload()

    elif choice == '3':
        print("\n" + "="*60)
        print("🔄 FULL MIGRATION MODE")
        print("Step 1 of 2: Download from source server")
        print("="*60)

        # FIX: capture what was backed up and pass directly to upload step
        backup_base, backed_up_emails = menu_backup()

        if backup_base is None:
            print("❌ Backup step failed or was cancelled — migration aborted.")
        else:
            # If exactly one account was backed up, pre-fill it; else let user choose
            prefill_email = backed_up_emails[0] if len(backed_up_emails) == 1 else None

            print("\n" + "="*60)
            print("Step 2 of 2: Upload to destination server")
            print("="*60)
            menu_upload(
                prefill_backup_base=backup_base,
                prefill_src_email=prefill_email
            )

    input("\n🔚 Press Enter to exit...")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user.")
        input("Press Enter to exit...")
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        input("Press Enter to exit...")
