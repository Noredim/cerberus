import imaplib
import email
from email.header import decode_header
import logging
import re
from datetime import datetime, timedelta, timezone
from apscheduler.schedulers.background import BackgroundScheduler

from src.core.database import SessionLocal
from src.modules.messaging.models import EmailConfig, EmailLog, EmailStatusEnum
from src.modules.messaging.service import decrypt_password

logger = logging.getLogger(__name__)

_bounce_scheduler: BackgroundScheduler | None = None

BOUNCE_SENDER_KEYWORDS = (
    "mailer-daemon",
    "postmaster",
    "mail delivery subsystem",
    "mail delivery system",
)
BOUNCE_SUBJECT_KEYWORDS = (
    "undelivered",
    "delivery status notification",
    "failure notice",
    "returned mail",
    "mail delivery failed",
    "não foi possível entregar",
    "falha na entrega",
    "address not found",
    "endereço não encontrado",
)


def _decode_mime_header(raw_val: str | None) -> str:
    if not raw_val:
        return ""
    parts = decode_header(raw_val)
    out = []
    for text, enc in parts:
        if isinstance(text, bytes):
            out.append(text.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(str(text))
    return "".join(out)


def _extract_bounce_reason(raw_text: str, recipient: str) -> str:
    # Look for standard SMTP diagnostic codes (e.g. 550 5.1.1 The email account that you tried to reach does not exist)
    m = re.search(r"(5\d{2}[\s\-]+5\.\d\.\d[^\r\n]{0,180})", raw_text, flags=re.IGNORECASE)
    if m:
        return f"E-mail devolvido pelo servidor de destino ({recipient}): {m.group(1).strip()}"
    if "does not exist" in raw_text.lower() or "user unknown" in raw_text.lower() or "no such user" in raw_text.lower():
        return f"E-mail devolvido: a caixa '{recipient}' não existe no domínio de destino."
    if "quota" in raw_text.lower() or "mailbox full" in raw_text.lower():
        return f"E-mail devolvido: a caixa postal de '{recipient}' está cheia."
    return f"E-mail devolvido (Bounce / Não entregue) para '{recipient}'."


def poll_imap_bounces_once() -> int:
    """
    Polls active EmailConfigs that have IMAP credentials configured, scanning recent bounce/DSN messages
    and marking matching EmailLog records (by smtp_message_id or recipient_email) as BOUNCED.
    """
    db = SessionLocal()
    updated_count = 0
    try:
        configs = db.query(EmailConfig).filter(
            EmailConfig.is_active == True,
            EmailConfig.imap_host.isnot(None),
            EmailConfig.imap_password_encrypted.isnot(None),
        ).all()

        cutoff = datetime.now(timezone.utc) - timedelta(days=3)

        for cfg in configs:
            host = (cfg.imap_host or "").strip()
            user = (cfg.imap_user or cfg.smtp_user or "").strip()
            if not host or not user or not cfg.imap_password_encrypted:
                continue

            # Only query IMAP if there are recent SENT emails for this account (or legacy null config) in the last 3 days
            from sqlalchemy import or_
            recent_logs = db.query(EmailLog).filter(
                EmailLog.tenant_id == cfg.tenant_id,
                EmailLog.status == EmailStatusEnum.SENT,
                EmailLog.created_at >= cutoff,
                or_(EmailLog.email_config_id == cfg.id, EmailLog.email_config_id.is_(None)),
            ).all()
            if not recent_logs:
                continue

            try:
                pwd = decrypt_password(cfg.imap_password_encrypted)
                port = int(cfg.imap_port or 993)
                if cfg.imap_use_ssl is False:
                    imap = imaplib.IMAP4(host, port)
                    if cfg.imap_use_tls:
                        imap.starttls()
                else:
                    imap = imaplib.IMAP4_SSL(host, port)

                imap.login(user, pwd)
                imap.select("INBOX", readonly=True)

                since_str = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%d-%b-%Y")
                typ, msg_nums = imap.search(None, f'(SINCE "{since_str}")')
                if typ != "OK" or not msg_nums or not msg_nums[0]:
                    imap.logout()
                    continue

                ids = msg_nums[0].split()[-40:]  # inspect at most the latest 40 messages
                for num in ids:
                    f_typ, msg_data = imap.fetch(num, "(RFC822)")
                    if f_typ != "OK" or not msg_data or not msg_data[0]:
                        continue
                    raw_bytes = msg_data[0][1]
                    if not isinstance(raw_bytes, bytes):
                        continue

                    parsed = email.message_from_bytes(raw_bytes)
                    from_hdr = _decode_mime_header(parsed.get("From")).lower()
                    subj_hdr = _decode_mime_header(parsed.get("Subject")).lower()

                    is_bounce = any(k in from_hdr for k in BOUNCE_SENDER_KEYWORDS) or any(
                        k in subj_hdr for k in BOUNCE_SUBJECT_KEYWORDS
                    )
                    if not is_bounce:
                        continue

                    full_raw_str = raw_bytes.decode("utf-8", errors="replace")

                    for elog in recent_logs:
                        if elog.status == EmailStatusEnum.BOUNCED:
                            continue
                        matched = False
                        if elog.smtp_message_id and elog.smtp_message_id in full_raw_str:
                            matched = True
                        elif elog.recipient_email and elog.recipient_email.lower() in full_raw_str.lower() and elog.subject[:30].lower() in full_raw_str.lower():
                            matched = True

                        if matched:
                            elog.status = EmailStatusEnum.BOUNCED
                            elog.error_message = _extract_bounce_reason(full_raw_str, elog.recipient_email)
                            db.add(elog)
                            updated_count += 1

                if updated_count > 0:
                    db.commit()
                imap.logout()
            except Exception as imap_err:
                logger.debug(f"[IMAP Bounce] Could not check IMAP for tenant {cfg.tenant_id}: {imap_err}")
    except Exception as err:
        logger.warning(f"[IMAP Bounce] Scheduler error: {err}")
    finally:
        db.close()

    return updated_count


def start_email_bounce_scheduler() -> None:
    global _bounce_scheduler
    if _bounce_scheduler is not None and _bounce_scheduler.running:
        return
    _bounce_scheduler = BackgroundScheduler(timezone="UTC")
    _bounce_scheduler.add_job(
        poll_imap_bounces_once,
        trigger="interval",
        minutes=2,
        id="imap_bounce_checker",
        replace_existing=True,
        max_instances=1,
    )
    _bounce_scheduler.start()
    logger.info("[IMAP Bounce] Email bounce checker scheduler started (every 2 min).")


def stop_email_bounce_scheduler() -> None:
    global _bounce_scheduler
    if _bounce_scheduler is not None:
        _bounce_scheduler.shutdown(wait=False)
        _bounce_scheduler = None
