import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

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


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="DayFlow AI Assistant", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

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
        "gemini_configured": bool(os.environ.get("GEMINI_API_KEY")),
    }


# ---------- Tasks ----------
@app.get("/api/tasks")
def get_tasks(
    category: Optional[str] = Query(default=None),
    completed: Optional[bool] = Query(default=None),
):
    return {"tasks": db.list_tasks(category=category, completed=completed)}


@app.post("/api/tasks", status_code=201)
def create_task(payload: TaskCreate):
    task = db.create_task(payload.model_dump())
    return {"task": task}


@app.patch("/api/tasks/{task_id}")
def update_task(task_id: int, payload: TaskUpdate):
    updated = db.update_task(task_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"task": updated}


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int):
    if not db.delete_task(task_id):
        raise HTTPException(status_code=404, detail="Task not found")
    return {"deleted": True}


# ---------- Events (Calendar) ----------
@app.get("/api/events")
def get_events(
    date: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
):
    return {"events": db.list_events(date=date, category=category)}


@app.post("/api/events", status_code=201)
def create_event(payload: EventCreate):
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=400, detail="end_time must be after start_time")
    conflicts = db.find_event_conflicts(payload.date, payload.start_time, payload.end_time)
    event = db.create_event(payload.model_dump())
    return {"event": event, "conflicts": conflicts}


@app.patch("/api/events/{event_id}")
def update_event(event_id: int, payload: EventUpdate):
    updated = db.update_event(event_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Event not found")
    return {"event": updated}


@app.delete("/api/events/{event_id}")
def delete_event(event_id: int):
    if not db.delete_event(event_id):
        raise HTTPException(status_code=404, detail="Event not found")
    return {"deleted": True}


# ---------- Reminders ----------
@app.get("/api/reminders")
def get_reminders(
    include_dismissed: bool = Query(default=False),
    category: Optional[str] = Query(default=None),
):
    return {"reminders": db.list_reminders(include_dismissed=include_dismissed, category=category)}


@app.post("/api/reminders", status_code=201)
def create_reminder(payload: ReminderCreate):
    reminder = db.create_reminder(payload.model_dump())
    return {"reminder": reminder}


@app.patch("/api/reminders/{reminder_id}")
def update_reminder(reminder_id: int, payload: ReminderUpdate):
    updated = db.update_reminder(reminder_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return {"reminder": updated}


@app.delete("/api/reminders/{reminder_id}")
def delete_reminder(reminder_id: int):
    if not db.delete_reminder(reminder_id):
        raise HTTPException(status_code=404, detail="Reminder not found")
    return {"deleted": True}


# ---------- Daily Briefing ----------
@app.get("/api/briefing")
def get_briefing(tz_offset: Optional[int] = Query(default=None)):
    return ai_engine.build_briefing_data(tz_offset_minutes=tz_offset)


# ---------- AI Chat ----------
@app.post("/api/chat", response_model=ChatResponse)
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


@app.get("/api/chat/history")
def chat_history():
    return {"messages": db.get_chat_history()}


@app.delete("/api/chat/history")
def clear_chat():
    db.clear_chat_history()
    return {"cleared": True}
