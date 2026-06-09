# -*- coding: utf-8 -*-
from typing import Optional, Dict, Any
from fastapi import Cookie, HTTPException

from app.services.auth_service import get_user_by_token


def require_user(session_token: Optional[str] = Cookie(default=None)) -> Dict[str, Any]:
    user = get_user_by_token(session_token)
    if not user:
        raise HTTPException(status_code=401, detail="请先登录")
    return user
