"""Explicit CLI-only Gmail preview and intake; never changes the mailbox."""
import argparse
from collections import Counter
import sqlite3
import sys

from app import db
from app.agent import process_email
from app.config import load_settings
from app.gmail import GmailError, check_mailbox, create_service, fetch_batch, MAX_MESSAGES


def process_batch(conn, emails, *, settings, client=None):
    """Reuse the Phase 5 contract, duplicate checks and versioning."""
    if not db.list_organizations(conn):
        raise GmailError("GMAIL_ORGANIZATIONS_REQUIRED")
    return [process_email(email, conn=conn, settings=settings, client=client) for email in emails]


def main():
    parser = argparse.ArgumentParser(description="Gmail məktublarının yalnız oxuma rejimində emalı")
    parser.add_argument("--check", action="store_true", help="Yalnız təsdiqlənmiş hesabı yoxla")
    parser.add_argument("--query", help="Tədbir məktubları üçün Gmail axtarış sorğusu")
    parser.add_argument("--limit", type=int, default=100, help=f"Maksimum məktub sayı (1–{MAX_MESSAGES})")
    parser.add_argument("--apply", action="store_true", help="Lokal bazada emal et")
    parser.add_argument("--allow-openai", action="store_true",
                        help="Seçilmiş məktub mətninin OpenAI-a göndərilməsinə icazə ver")
    args = parser.parse_args()
    if args.check and (args.query or args.apply or args.allow_openai):
        parser.error("--check ayrıca istifadə edilməlidir")
    if not args.check and not args.query:
        parser.error("--query tələb olunur")
    if args.apply != args.allow_openai:
        parser.error("Real emal üçün --apply və --allow-openai birlikdə tələb olunur")
    if not 1 <= args.limit <= MAX_MESSAGES:
        parser.error("Məktub limiti yanlışdır")
    settings = load_settings()
    if args.apply and not (settings.openai_api_key and settings.openai_model):
        parser.error("OpenAI konfiqurasiyası tələb olunur; baza dəyişdirilmədi")
    # Phase 8 supports third-party OpenAI-compatible endpoints. Consent to
    # OpenAI is not consent to those providers; fail before accessing Gmail.
    if args.apply and (settings.openai_base_url.rstrip("/") not in ("", "https://api.openai.com/v1")
                       or settings.openai_api_style != "responses"):
        parser.error("Gmail emalı yalnız təsdiqlənmiş OpenAI Responses API ilə mümkündür")
    try:
        service = create_service(settings)
        try:
            if args.check:
                check_mailbox(service, settings)
                print("Gmail bağlantısı və hesab uyğunluğu yoxlanıldı.")
                return 0
            emails = fetch_batch(service, settings, query=args.query, limit=args.limit)
        finally:
            service.close()
        print(f"Seçilmiş məktublar: {len(emails)}")
        if not args.apply:
            print("Ön baxış tamamlandı. Baza və Gmail dəyişdirilmədi.")
            return 0
        path = db.resolve_db_path(settings.database_path)
        if not path.is_file():
            raise GmailError("GMAIL_DATABASE_REQUIRED")
        conn = db.connect(path)
        try:
            results = process_batch(conn, emails, settings=settings)
        finally:
            conn.close()
        counts = Counter(item.final_state for item in results)
        for state, count in sorted(counts.items()):
            print(f"{state}: {count}")
        print(f"Təkrar mesaj ID: {sum(item.action == 'DUPLICATE_MESSAGE_ID' for item in results)}")
        return 1 if counts["FAILED"] else 0
    except GmailError as exc:
        print(f"Gmail əməliyyatı dayandırıldı: {exc}", file=sys.stderr)
        return 2
    except (sqlite3.Error, db.DatabaseError, ValueError):
        print("Gmail emalı dayandırıldı. Lokal baza və konfiqurasiyanı yoxlayın.", file=sys.stderr)
        return 2
    except Exception:
        # Do not emit a traceback with private email content or credentials.
        print("Gözlənilməz emal xətası. Əvvəlki tamamlanmış əməliyyatları yoxlayın.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
