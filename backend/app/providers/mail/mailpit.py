import smtplib

from ...config import get_settings
from ...errors import DomainError
from .base import MailResult


class MailpitProvider:
    def send(self, message) -> MailResult:
        settings = get_settings()
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
                client.send_message(message)
        except (smtplib.SMTPException, OSError) as error:
            raise DomainError(503, "MAIL_TEMPORARY_FAILURE", "本地邮件捕获服务不可用") from error
        return MailResult(provider_message_id=message["Message-ID"])
