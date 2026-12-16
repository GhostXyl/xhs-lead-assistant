from fastapi import HTTPException


class DomainError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "domain_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def not_found(resource: str) -> DomainError:
    return DomainError(f"{resource}不存在", 404, "not_found")


def version_conflict() -> DomainError:
    return DomainError("数据已被其他人修改，请刷新后重试", 409, "version_conflict")


def as_http_error(error: DomainError) -> HTTPException:
    return HTTPException(error.status_code, {"code": error.code, "message": error.message})
