# -*- coding: utf-8 -*-
from typing import Optional
from pydantic import BaseModel


class RegisterBody(BaseModel):
    account: str
    password: str
    display_name: str


class LoginBody(BaseModel):
    account: str
    password: str


class ProfileBody(BaseModel):
    display_name: Optional[str] = None
    password: Optional[str] = None
