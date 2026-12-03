
from .models import AuditLog


def record_audit(user, action, details="", ip_address=None):
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None

    return AuditLog.objects.create(
        user=user,
        action=action,
        details=details,
        ip_address=ip_address,
    )
