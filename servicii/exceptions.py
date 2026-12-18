"""Erorile de business ale nivelului Services; controllerele le transformă în răspuns HTTP (status + mesaj)."""


class ServiceError(Exception):
    status = 400
    code = "error"

    def __init__(self, message, **extra):
        super().__init__(message)
        self.message = message
        self.extra = extra                 # date suplimentare pentru client (de exemplu motivul blocării)

    def to_dict(self):
        return {"error": self.code, "message": self.message, **self.extra}


class NotFoundError(ServiceError):
    status, code = 404, "not_found"


class BusinessValidationError(ServiceError):
    status, code = 422, "validation_error"


class FormValidationError(BusinessValidationError):
    """Un formular (ViewModel) nu a trecut validarea: răspunsul 422 conține erorile pe câmpuri."""

    def __init__(self, form):
        super().__init__("Date invalide.", fields={name: [str(e) for e in errors] for name, errors in form.errors.items()})


class AccountBannedError(ServiceError):
    status, code = 403, "account_banned"


class ContentBlockedError(ServiceError):
    status, code = 403, "content_blocked"


class PaymentError(ServiceError):
    status, code = 402, "payment_failed"


class InsufficientTokensError(ServiceError):
    status, code = 402, "insufficient_tokens"


class ForbiddenError(ServiceError):
    """Acțiune interzisă (de exemplu modificarea poveștii altui autor)."""
    status, code = 403, "forbidden"


class UnauthorizedError(ServiceError):
    """Lipsește tokenul de acces sau este invalid / expirat (HTTP 401)."""
    status, code = 401, "unauthorized"
