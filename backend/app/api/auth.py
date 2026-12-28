import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.core import oidc
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    verify_password, get_password_hash, create_access_token, get_current_user
)
from app.models.user import User, UserRole
from app.schemas.user import TokenRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: TokenRequest, db: Session = Depends(get_db)):
    if not settings.AUTH_LOCAL_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Logowanie hasłem jest wyłączone. Użyj logowania przez Microsoft.",
        )
    user = db.query(User).filter(
        User.email == payload.email,
        User.is_active == True
    ).first()

    if not user or not verify_password(payload.password, user.hashed_password):
        logger.warning(f"Nieudana próba logowania: {payload.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    logger.info(f"Zalogowano użytkownika: {user.email} (rola: {user.role.value})")
    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


STATE_COOKIE = "oidc_state"
STATE_TTL_MINUTES = 10


def _login_error(code: str) -> RedirectResponse:
    return RedirectResponse(url=f"/login?sso_error={code}", status_code=302)


@router.get("/config")
def auth_config():
    """Informacja dla ekranu logowania, które metody są włączone."""
    return {"sso": oidc.is_configured(), "local": settings.AUTH_LOCAL_ENABLED}


@router.get("/sso/login")
def sso_login():
    if not oidc.is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Logowanie przez Microsoft nie jest skonfigurowane",
        )
    state, nonce, verifier, challenge = oidc.new_login_state()
    # stan logowania w podpisanym, krótkotrwałym ciasteczku (bez tabeli w bazie)
    cookie = jwt.encode(
        {
            "state": state,
            "nonce": nonce,
            "verifier": verifier,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=STATE_TTL_MINUTES),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    response = RedirectResponse(
        url=oidc.build_authorize_url(state, nonce, challenge), status_code=302
    )
    response.set_cookie(
        STATE_COOKIE,
        cookie,
        max_age=STATE_TTL_MINUTES * 60,
        httponly=True,
        secure=settings.AZURE_REDIRECT_URI.startswith("https://"),
        samesite="lax",
        path="/api/auth",
    )
    return response


def _find_or_create_sso_user(db: Session, claims: dict):
    """Zwraca użytkownika dla tokenu z Microsoftu albo None, gdy nie da się go ustalić."""
    oid = claims["oid"]
    email = (claims.get("email") or claims.get("preferred_username") or "").strip().lower()
    name = (claims.get("name") or email).strip()

    user = db.query(User).filter(User.oid == oid).first()
    if user is None and email:
        # pierwsze logowanie: łączymy z kontem założonym wcześniej po adresie e-mail
        user = db.query(User).filter(User.email == email).first()
        if user is not None:
            if user.oid and user.oid != oid:
                logger.warning(f"SSO: konto {email} jest już powiązane z innym oid")
                return None
            user.oid = oid
    if user is None:
        if not email:
            return None
        user = User(
            email=email,
            full_name=name,
            role=UserRole.SALES,  # domyślnie najmniejsze uprawnienia
            oid=oid,
            hashed_password=get_password_hash(secrets.token_urlsafe(32)),  # nieużywane
        )
        db.add(user)
        logger.info(f"SSO: utworzono konto {email}")
    managers = {e.strip().lower() for e in settings.MANAGEMENT_EMAILS.split(",") if e.strip()}
    user.role = UserRole.MANAGEMENT if user.email.lower() in managers else UserRole.SALES
    db.commit()
    db.refresh(user)
    return user


@router.get("/callback")
def sso_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    error_description: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if error:
        logger.warning(f"SSO: Microsoft zwrócił błąd {error}: {(error_description or '')[:200]}")
        return _login_error("denied")

    raw = request.cookies.get(STATE_COOKIE)
    if not (code and state and raw):
        return _login_error("state")
    try:
        saved = jwt.decode(raw, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return _login_error("state")
    if not secrets.compare_digest(str(saved.get("state", "")), state):
        return _login_error("state")

    try:
        tokens = oidc.exchange_code(code, saved.get("verifier", ""))
        claims = oidc.validate_id_token(tokens.get("id_token", ""), saved.get("nonce", ""))
    except oidc.OIDCError as e:
        logger.warning(f"SSO: logowanie odrzucone: {e}")
        return _login_error("token")

    user = _find_or_create_sso_user(db, claims)
    if user is None:
        return _login_error("account")
    if not user.is_active:
        logger.warning(f"SSO: konto nieaktywne: {user.email}")
        return _login_error("inactive")

    logger.info(f"Zalogowano użytkownika (SSO): {user.email} (rola: {user.role.value})")
    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    # token w fragmencie adresu (#) nie trafia do logów serwera
    response = RedirectResponse(url=f"/login/callback#token={token}", status_code=302)
    response.delete_cookie(STATE_COOKIE, path="/api/auth")
    return response