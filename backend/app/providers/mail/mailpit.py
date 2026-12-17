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
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused) as error:
            raise DomainError(409, "MAIL_PERMANENT_FAILURE", "邮件 Provider 明确拒绝投递") from error
        except (smtplib.SMTPServerDisconnected, OSError) as error:
            raise DomainError(503, "MAIL_UNKNOWN_RESULT", "Provider 结果未知，需要人工核对") from error
        except smtplib.SMTPException as error:
            raise DomainError(503, "MAIL_TEMPORARY_FAILURE", "本地邮件捕获服务暂时不可用") from error
        return MailResult(provider_message_id=message["Message-ID"])
