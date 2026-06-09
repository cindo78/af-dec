# -*- coding: utf-8 -*-
from typing import Optional
from pydantic import BaseModel


class ShareBody(BaseModel):
    report_id: Optional[int] = None
    title: str
    content: str
    anonymous: bool = False


class CommentBody(BaseModel):
    content: str


class ShareVisibilityBody(BaseModel):
    hidden: bool
