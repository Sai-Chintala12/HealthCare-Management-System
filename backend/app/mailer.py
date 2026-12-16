import smtplib
import ssl
from email.message import EmailMessage
from flask import current_app


def send_mail(to, subject, text, link=None):
    cfg = current_app.config
    if cfg["MAIL_LOG_LINKS"] and link:
        current_app.logger.warning("MAIL LINK for %s: %s", to, link)
    msg = EmailMessage()
    clean_subject = " ".join(str(subject).splitlines()).strip()
    msg["From"], msg["To"], msg["Subject"] = cfg["MAIL_FROM"], to, subject
    msg.set_content(text)
    try:
        with smtplib.SMTP(cfg["SMTP_HOST"], cfg["SMTP_PORT"], timeout=5) as s:
            if cfg["SMTP_USER"]:
                s.starttls(context=ssl.create_default_context())
                s.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
            s.send_message(msg)
        return True
    except Exception:
        current_app.logger.exception("Could not send mail to %s", to)
        return False