# -*- coding: utf-8 -*-
"""
模块化 FastAPI 入口。
运行：uvicorn main:app --reload --host 127.0.0.1 --port 8000
"""
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import STATIC_DIR, PAGES_DIR
from app.db.database import init_db
from app.routers import auth, detect, reports, community, notifications

app = FastAPI(title="AF Detection Web System", version="2.0")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/")
def login_page():
    return FileResponse(PAGES_DIR / "login.html")


@app.get("/login")
def login_page_alias():
    return FileResponse(PAGES_DIR / "login.html")


@app.get("/home")
def home_page():
    return FileResponse(PAGES_DIR / "home.html")


@app.get("/detect")
def detect_page():
    return FileResponse(PAGES_DIR / "detect.html")


@app.get("/reports")
def reports_page():
    return FileResponse(PAGES_DIR / "reports.html")


@app.get("/community")
def community_page():
    return FileResponse(PAGES_DIR / "community.html")


@app.get("/notifications")
def notifications_page():
    return FileResponse(PAGES_DIR / "notifications.html")


app.include_router(auth.router)
app.include_router(detect.router)
app.include_router(reports.router)
app.include_router(community.router)
app.include_router(notifications.router)
