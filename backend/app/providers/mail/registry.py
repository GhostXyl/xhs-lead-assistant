from ...config import get_settings
from ...errors import DomainError
from .mailpit import MailpitProvider
from .smtp import SMTPProvider


def get_mail_provider():
    provider = get_settings().mail_provider
    if provider == "mailpit":
        return MailpitProvider()
    if provider == "smtp":
        return SMTPProvider()
    raise DomainError(409, "REAL_SENDING_DISABLED", "不支持的邮件 Provider")
