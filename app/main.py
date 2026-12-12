import hmac
import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import ai_engine
from . import database as db
from .models import (
    ChatRequest,
    ChatResponse,
    EventCreate,
    EventUpdate,
    ReminderCreate,
    ReminderUpdate,
    TaskCreate,
    TaskUpdate,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "static")


class AuthVerifyRequest(BaseModel):
    access_key: str


def _get_access_key() -> str:
    return (os.environ.get("APP_ACCESS_KEY") or "").strip()


def require_auth(authorization: Optional[str] = Header(default=None)) -> None:
    expected = _get_access_key()
    if not expected:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    token = authorization[len("Bearer "):].strip()
    if not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Invalid access key")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="DayFlow AI Assistant", version="1.1.0", lifespan=lifespan)

allowed_origins_env = (os.environ.get("ALLOWED_ORIGINS") or "").strip()
if allowed_origins_env:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in allowed_origins_env.split(",") if o.strip()],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Gemini-Api-Key"],
    )


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


if os.path.isdir(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def serve_index():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if not os.path.exists(index_path):
        raise HTTPException(status_code=404, detail="Frontend not found")
    return FileResponse(index_path)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "auth_required": bool(_get_access_key()),
        "gemini_configured": bool(os.environ.get("GEMINI_API_KEY")),
    }


@app.post("/api/auth/verify")
def verify_auth(payload: AuthVerifyRequest):
    expected = _get_access_key()
    if not expected:
        return {"authenticated": True, "auth_required": False}
    if not hmac.compare_digest(payload.access_key.strip(), expected):
        raise HTTPException(status_code=401, detail="Invalid access key")
    return {"authenticated": True, "auth_required": True}


# ---------- Tasks ----------
@app.get("/api/tasks", dependencies=[Depends(require_auth)])
def get_tasks(
    category: Optional[str] = Query(default=None),
    completed: Optional[bool] = Query(default=None),
):
    return {"tasks": db.list_tasks(category=category, completed=completed)}


@app.post("/api/tasks", status_code=201, dependencies=[Depends(require_auth)])
def create_task(payload: TaskCreate):
    task = db.create_task(payload.model_dump())
    return {"task": task}


@app.patch("/api/tasks/{task_id}", dependencies=[Depends(require_auth)])
def update_task(task_id: int, payload: TaskUpdate):
    updated = db.update_task(task_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"task": updated}


@app.delete("/api/tasks/{task_id}", dependencies=[Depends(require_auth)])
def delete_task(task_id: int):
    if not db.delete_task(task_id):
        raise HTTPException(status_code=404, detail="Task not found")
    return {"deleted": True}


# ---------- Events (Calendar) ----------
@app.get("/api/events", dependencies=[Depends(require_auth)])
def get_events(
    date: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
):
    return {"events": db.list_events(date=date, category=category)}


@app.post("/api/events", status_code=201, dependencies=[Depends(require_auth)])
def create_event(payload: EventCreate):
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=400, detail="end_time must be after start_time")
    conflicts = db.find_event_conflicts(payload.date, payload.start_time, payload.end_time)
    event = db.create_event(payload.model_dump())
    return {"event": event, "conflicts": conflicts}


@app.patch("/api/events/{event_id}", dependencies=[Depends(require_auth)])
def update_event(event_id: int, payload: EventUpdate):
    updated = db.update_event(event_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Event not found")
    return {"event": updated}


@app.delete("/api/events/{event_id}", dependencies=[Depends(require_auth)])
def delete_event(event_id: int):
    if not db.delete_event(event_id):
        raise HTTPException(status_code=404, detail="Event not found")
    return {"deleted": True}


# ---------- Reminders ----------
@app.get("/api/reminders", dependencies=[Depends(require_auth)])
def get_reminders(
    include_dismissed: bool = Query(default=False),
    category: Optional[str] = Query(default=None),
):
    return {"reminders": db.list_reminders(include_dismissed=include_dismissed, category=category)}


@app.post("/api/reminders", status_code=201, dependencies=[Depends(require_auth)])
def create_reminder(payload: ReminderCreate):
    reminder = db.create_reminder(payload.model_dump())
    return {"reminder": reminder}


@app.patch("/api/reminders/{reminder_id}", dependencies=[Depends(require_auth)])
def update_reminder(reminder_id: int, payload: ReminderUpdate):
    updated = db.update_reminder(reminder_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return {"reminder": updated}


@app.delete("/api/reminders/{reminder_id}", dependencies=[Depends(require_auth)])
def delete_reminder(reminder_id: int):
    if not db.delete_reminder(reminder_id):
        raise HTTPException(status_code=404, detail="Reminder not found")
    return {"deleted": True}


# ---------- Daily Briefing ----------
@app.get("/api/briefing", dependencies=[Depends(require_auth)])
def get_briefing(tz_offset: Optional[int] = Query(default=None)):
    return ai_engine.build_briefing_data(tz_offset_minutes=tz_offset)


# ---------- AI Chat ----------
@app.post("/api/chat", response_model=ChatResponse, dependencies=[Depends(require_auth)])
async def chat(
    payload: ChatRequest,
    x_gemini_api_key: Optional[str] = Header(default=None),
):
    result = await ai_engine.process_chat(
        message=payload.message,
        api_key=x_gemini_api_key,
        tz_offset_minutes=payload.timezone_offset_minutes,
    )
    return ChatResponse(**result)


@app.get("/api/chat/history", dependencies=[Depends(require_auth)])
def chat_history():
    return {"messages": db.get_chat_history()}


@app.delete("/api/chat/history", dependencies=[Depends(require_auth)])
def clear_chat():
    db.clear_chat_history()
    return {"cleared": True}
