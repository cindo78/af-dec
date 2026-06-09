# -*- coding: utf-8 -*-
from typing import Any, Dict, Optional

from fastapi import APIRouter, Cookie, Depends, Response

from app.dependencies import require_user
from app.schemas.auth import RegisterBody, LoginBody, ProfileBody
from app.services.auth_service import (
    authenticate,
    create_session,
    create_user,
    delete_session,
    update_user,
)

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/register")
def api_register(body: RegisterBody):
    user_id = create_user(body.account, body.password, body.display_name)
    return {"ok": True, "user": {"id": user_id, "account": body.account, "display_name": body.display_name}}


@router.post("/login")
def api_login(body: LoginBody, response: Response):
    user = authenticate(body.account, body.password)
    if not user:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="账号或密码错误")
    token = create_session(user["id"])
    response.set_cookie("session_token", token, httponly=True, samesite="lax")
    return {"ok": True, "user": user}


@router.post("/logout")
def api_logout(response: Response, session_token: Optional[str] = Cookie(default=None)):
    delete_session(session_token)
    response.delete_cookie("session_token")
    return {"ok": True}


@router.get("/me")
def api_me(user: Dict[str, Any] = Depends(require_user)):
    return {"user": user}


@router.put("/me")
def api_update_me(body: ProfileBody, user: Dict[str, Any] = Depends(require_user)):
    new_user = update_user(user["id"], display_name=body.display_name, password=body.password)
    return {"ok": True, "user": new_user}
