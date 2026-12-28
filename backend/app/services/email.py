# Below 50% AI-generated
import base64
import logging
import smtplib
from collections.abc import Sequence
from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage

import resend

from app.core.config import settings

logger = logging.getLogger(__name__)
_SMTP_DELIVERY_ERRORS = (smtplib.SMTPException, OSError, ValueError, UnicodeError)


@dataclass(frozen=True, slots=True)
class EmailAttachment:
    filename: str
    content: bytes
    content_type: str


def _is_safe_email_address(value: str) -> bool:
    if not value or "\r" in value or "\n" in value:
        return False
    try:
        return Address(addr_spec=value).addr_spec == value
    except ValueError:
        return False


def send_email(
    to: str,
    subject: str,
    body: str,
    *,
    attachments: Sequence[EmailAttachment] = (),
    fallback_on_provider_error: bool = True,
) -> bool:
    """Send an email using Resend or SMTP.

    Resend is preferred when RESEND_API_KEY is configured.
    SMTP is used as a fallback when Resend is unavailable or rejects a message.
    If neither is configured, log a warning without recording message contents.

    Returns whether a provider accepted the message.
    """
    if not settings.RESEND_API_KEY and not settings.SMTP_HOST:
        # Never write HTTP-controlled email data or secret links into application logs.
        logger.warning("No email provider configured; email was not sent.")
        return False

    if not _is_safe_email_address(to) or "\r" in subject or "\n" in subject:
        logger.warning("Email not sent because its address or subject is invalid.")
        return False
    if any(
        "\r" in attachment.filename
        or "\n" in attachment.filename
        or "\r" in attachment.content_type
        or "\n" in attachment.content_type
        for attachment in attachments
    ):
        logger.warning("Email not sent because an attachment is invalid.")
        return False

    # Prefer Resend when an API key is available.
    if settings.RESEND_API_KEY:
        resend.api_key = settings.RESEND_API_KEY

        try:
            params: resend.Emails.SendParams = {
                "from": settings.RESEND_FROM_EMAIL,
                "to": [to],
                "subject": subject,
                "text": body,
            }
            if attachments:
                params["attachments"] = [
                    {
                        "filename": attachment.filename,
                        "content": base64.b64encode(attachment.content).decode("ascii"),
                        "content_type": attachment.content_type,
                    }
                    for attachment in attachments
                ]
            resend.Emails.send(params)
            logger.info("Email accepted by Resend.")
            return True
        except resend.exceptions.ResendError:
            logger.error("Failed to send email through Resend.")
            if not settings.SMTP_HOST or not fallback_on_provider_error:
                return False
            logger.warning("Trying configured SMTP fallback after Resend failed.")

    # Use SMTP when Resend is unavailable or not configured.
    if settings.SMTP_HOST:
        try:
            message = EmailMessage()
            message["From"] = settings.SMTP_FROM
            message["To"] = to
            message["Subject"] = subject
            message.set_content(body)
            for attachment in attachments:
                media_type, *raw_params = attachment.content_type.split(";")
                maintype, subtype = media_type.strip().split("/", 1)
                attachment_params = dict(
                    item.strip().split("=", 1) for item in raw_params if "=" in item
                )
                if maintype.lower() == "text":
                    attachment_params.pop("charset", None)
                    message.add_attachment(
                        attachment.content.decode("utf-8"),
                        subtype=subtype,
                        filename=attachment.filename,
                        charset="utf-8",
                        params=attachment_params,
                    )
                else:
                    message.add_attachment(
                        attachment.content,
                        maintype=maintype,
                        subtype=subtype,
                        filename=attachment.filename,
                        params=attachment_params,
                    )

            with smtplib.SMTP(
                settings.SMTP_HOST,
                settings.SMTP_PORT,
                timeout=10,
            ) as smtp:
                smtp.starttls()
                if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                    smtp_password = "".join(settings.SMTP_PASSWORD.split())
                    smtp.login(settings.SMTP_USERNAME, smtp_password)
                smtp.send_message(message)
            logger.info("Email accepted by SMTP.")
            return True
        except _SMTP_DELIVERY_ERRORS:
            logger.error("Failed to send email through SMTP.")
            return False

    return False
