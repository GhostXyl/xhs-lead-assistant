import smtplib

from ...config import get_settings
from ...errors import DomainError
from .base import MailResult


class SMTPProvider:
    def send(self, message) -> MailResult:
        settings = get_settings()
        if not settings.enable_real_sending:
            raise DomainError(409, "REAL_SENDING_DISABLED", "真实外发未启用")
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as client:
                if settings.smtp_use_tls:
                    client.starttls()
                if settings.smtp_username:
                    client.login(settings.smtp_username, settings.smtp_password)
                client.send_message(message)
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused) as error:
            raise DomainError(409, "MAIL_PERMANENT_FAILURE", "SMTP 明确拒绝投递") from error
        except (smtplib.SMTPServerDisconnected, OSError) as error:
            raise DomainError(503, "MAIL_UNKNOWN_RESULT", "SMTP 结果未知，需要人工核对") from error
        except smtplib.SMTPException as error:
            raise DomainError(503, "MAIL_TEMPORARY_FAILURE", "SMTP 暂时失败") from error
        return MailResult(provider_message_id=message["Message-ID"])
