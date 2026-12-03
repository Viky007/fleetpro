import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call, invalidate_owner_cache
from app.core.config import get_settings
from app.core.database import get_db, get_read_db
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    OwnerSetupIn,
    ProfileUpdateIn,
    ResetPasswordIn,
    SetupStatusOut,
    TokenOut,
    UserOut,
)
from app.services.audit_service import ensure_default_reference_data, log_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()


@router.get("/setup-status", response_model=SetupStatusOut)
def setup_status(db: Session = Depends(get_read_db)):
    def _check():
        user_count = db.scalar(select(func.count(User.id))) or 0
        return {"needs_setup": user_count == 0, "app_name": settings.APP_NAME}

    return cached_call("auth:setup_status", _check, ttl=30.0)


@router.post("/setup", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def setup_owner(payload: OwnerSetupIn, request: Request, db: Session = Depends(get_db)):
    existing_count = db.scalar(select(func.count(User.id))) or 0
    if existing_count > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner account already initialized. Public registration is disabled.",
        )

    owner = User(
        full_name=payload.full_name.strip(),
        username=payload.username.strip().lower(),
        email=str(payload.email).strip().lower(),
        phone=payload.phone.strip() if payload.phone else None,
        password_hash=hash_password(payload.password),
        is_owner=True,
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(owner)
    db.flush()
    ensure_default_reference_data(db)
    log_audit(
        db,
        user_id=owner.id,
        action="SETUP_OWNER",
        entity_type="user",
        entity_id=owner.id,
        summary=f"Initialized owner account '{owner.username}'",
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(owner)

    token = create_access_token(str(owner.id))
    return TokenOut(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserOut.model_validate(owner),
    )


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    ident = payload.identifier.strip().lower()
    user = db.scalar(
        select(User).where(
            or_(func.lower(User.username) == ident, func.lower(User.email) == ident)
        )
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password",
        )
    if not user.is_active or not user.is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner account is inactive",
        )

    user.last_login_at = datetime.now(timezone.utc)
    ensure_default_reference_data(db)
    log_audit(
        db,
        user_id=user.id,
        action="LOGIN",
        entity_type="user",
        entity_id=user.id,
        summary=f"Owner '{user.username}' signed in (remember_me={payload.remember_me})",
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(user)

    expires_minutes = (
        settings.REMEMBER_ME_EXPIRE_MINUTES
        if payload.remember_me
        else settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    token = create_access_token(
        str(user.id),
        expires_delta=timedelta(minutes=expires_minutes),
        extra_claims={"remember_me": payload.remember_me},
    )
    return TokenOut(
        access_token=token,
        expires_in_minutes=expires_minutes,
        user=UserOut.model_validate(user),
    )


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordIn, request: Request, db: Session = Depends(get_db)):
    ident = payload.identifier.strip().lower()
    user = db.scalar(
        select(User).where(
            or_(func.lower(User.username) == ident, func.lower(User.email) == ident)
        )
    )
    if not user:
        return {
            "message": "If a matching owner account exists, a password reset token has been generated."
        }

    raw_token = secrets.token_urlsafe(24)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    user.reset_token_hash = token_hash
    user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.RESET_TOKEN_EXPIRE_MINUTES
    )
    log_audit(
        db,
        user_id=user.id,
        action="PASSWORD_RESET_REQUEST",
        entity_type="user",
        entity_id=user.id,
        summary="Generated password reset token",
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    response = {
        "message": "Password reset token generated. Use it within 30 minutes to reset your password."
    }
    if settings.DEBUG:
        response["dev_reset_token"] = raw_token
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    token_hash = hashlib.sha256(payload.token.strip().encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    user = db.scalar(select(User).where(User.reset_token_hash == token_hash))
    if not user or not user.reset_token_expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset token")

    exp = user.reset_token_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token expired")

    user.password_hash = hash_password(payload.new_password)
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    log_audit(
        db,
        user_id=user.id,
        action="PASSWORD_RESET_COMPLETE",
        entity_type="user",
        entity_id=user.id,
        summary="Owner password reset completed",
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    invalidate_owner_cache(user.id)
    return {"message": "Password reset successfully. You can now log in."}


@router.get("/me", response_model=UserOut)
def get_me(owner: User = Depends(get_current_owner)):
    return UserOut.model_validate(owner)


@router.put("/me", response_model=UserOut)
def update_profile(
    payload: ProfileUpdateIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    db_owner = db.get(User, owner.id)
    if not db_owner:
        raise HTTPException(status_code=404, detail="Owner not found")
    db_owner.full_name = payload.full_name.strip()
    db_owner.email = str(payload.email).strip().lower()
    db_owner.phone = payload.phone.strip() if payload.phone else None
    log_audit(
        db,
        user_id=db_owner.id,
        action="UPDATE_PROFILE",
        entity_type="user",
        entity_id=db_owner.id,
        summary="Updated owner profile",
    )
    db.commit()
    db.refresh(db_owner)
    invalidate_owner_cache(db_owner.id)
    return UserOut.model_validate(db_owner)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    db_owner = db.get(User, owner.id)
    if not db_owner or not verify_password(payload.current_password, db_owner.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    db_owner.password_hash = hash_password(payload.new_password)
    log_audit(
        db,
        user_id=db_owner.id,
        action="CHANGE_PASSWORD",
        entity_type="user",
        entity_id=db_owner.id,
        summary="Owner changed password",
    )
    db.commit()
    invalidate_owner_cache(db_owner.id)
    return {"message": "Password updated successfully"}


@router.post("/logout")
def logout(
    request: Request,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    log_audit(
        db,
        user_id=owner.id,
        action="LOGOUT",
        entity_type="user",
        entity_id=owner.id,
        summary=f"Owner '{owner.username}' signed out",
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"message": "Logged out successfully"}
