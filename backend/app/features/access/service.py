from sqlalchemy.orm import Session
import os

from app.errors import ApplicationError, ErrorKind
from . import repository
from .permissions import Permission, allows
from .principal import AuthenticatedPrincipal, Principal, TenantAccess
from app.features.entitlements import service as entitlement_service


def resolve_principal(db: Session, identity: Principal) -> AuthenticatedPrincipal:
    """Read-only resolution after JWT verification; never auto-provision users."""
    user_id = repository.active_user_id(db, identity)
    if user_id is None:
        # Do not distinguish an unregistered identity from a disabled account.
        raise ApplicationError(ErrorKind.FORBIDDEN, "Application access denied")
    return AuthenticatedPrincipal(identity.issuer, identity.subject, user_id)


def resolve_oauth_initiator(db: Session, user_id: str) -> AuthenticatedPrincipal:
    """Re-resolve the identity bound to a server-created, one-time OAuth state."""
    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    allowed_user_id = os.getenv("ALLOWED_USER_ID", "").strip()
    if not supabase_url or not allowed_user_id or user_id != allowed_user_id:
        raise ApplicationError(ErrorKind.FORBIDDEN, "Application access denied")
    return resolve_principal(
        db,
        Principal(f"{supabase_url}/auth/v1", user_id),
    )


def require_permission(
    db: Session,
    principal: Principal,
    business_id: str,
    permission: Permission,
    *,
    lock: bool = False,
) -> TenantAccess:
    """Resolve a fresh business context for one service operation.

    HTTP services receive AuthenticatedPrincipal from the auth dependency. User
    status and membership are queried again here, including after lock waits.
    TenantAccess is a selector for scoped persistence, not proof of resource
    ownership; feature repositories must also constrain each referenced resource.
    Lock mode serializes short writes with membership/user changes. The caller
    must commit or roll back to release locks; never hold them over provider I/O.
    No provisioning, ownership inference, cached roles, or allowlist bypass.
    """
    membership = repository.active_membership(db, principal, business_id)
    if membership is None:
        raise ApplicationError(ErrorKind.NOT_FOUND, "Business not found")
    user_id, membership_id, role = membership
    if lock:
        repository.lock_business_for_authorization(db, business_id)
        membership = repository.active_membership(db, principal, business_id, lock=True)
        if membership is None:
            raise ApplicationError(ErrorKind.NOT_FOUND, "Business not found")
        user_id, membership_id, role = membership
    if not allows(role, permission):
        raise ApplicationError(ErrorKind.FORBIDDEN, "Operation not permitted")
    entitlement_service.assert_mutation_allowed(db, business_id, permission)
    return TenantAccess(user_id, business_id, membership_id, role)


def require_draft_permission(
    db: Session,
    principal: AuthenticatedPrincipal,
    draft_id: str,
    permission: Permission,
    *,
    lock: bool = False,
    include_deleted: bool = False,
) -> TenantAccess:
    business_id = repository.visible_draft_business(
        db,
        principal,
        draft_id,
        include_deleted=include_deleted,
    )
    if business_id is None:
        raise ApplicationError(ErrorKind.NOT_FOUND, "Draft not found")
    return require_permission(
        db,
        principal,
        business_id,
        permission,
        lock=lock,
    )
