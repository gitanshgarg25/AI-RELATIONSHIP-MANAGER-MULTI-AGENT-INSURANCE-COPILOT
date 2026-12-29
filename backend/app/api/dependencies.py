"""Optional demonstration API key & role access controls."""

from fastapi import Header, HTTPException, status

from app.config.settings import get_settings


def verify_api_access(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Enforce X-API-Key header only when APP_API_KEY is explicitly configured."""
    settings = get_settings()
    expected = settings.app_api_key.strip()
    if expected and x_api_key != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header.",
        )


def require_rm_role(
    x_user_role: str | None = Header(default=None, alias="X-User-Role"),
) -> str:
    """Check demonstration role header on privileged RM actions (approval/delete)."""
    settings = get_settings()
    role = (x_user_role or settings.demo_default_role).strip().lower()
    if role not in {"rm", "admin", "supervisor"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action requires Relationship Manager ('rm') or 'admin' role.",
        )
    return role
