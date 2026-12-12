from typing import Literal, Optional, List, Any, Dict
from pydantic import BaseModel, Field

CategoryType = Literal["office", "personal"]
PriorityType = Literal["high", "medium", "low"]


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    category: CategoryType = "office"
    priority: PriorityType = "medium"
    due_date: Optional[str] = None  # YYYY-MM-DD
    due_time: Optional[str] = None  # HH:MM
    estimated_minutes: int = Field(default=30, ge=5, le=480)


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = None
    category: Optional[CategoryType] = None
    priority: Optional[PriorityType] = None
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=480)
    completed: Optional[bool] = None


class EventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    category: CategoryType = "office"
    date: str  # YYYY-MM-DD
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    location: str = ""
    notes: str = ""


class EventUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category: Optional[CategoryType] = None
    date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    location: Optional[str] = None
    notes: Optional[str] = None


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    category: CategoryType = "personal"
    remind_at: str  # YYYY-MM-DDTHH:MM
    notes: str = ""


class ReminderUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category: Optional[CategoryType] = None
    remind_at: Optional[str] = None
    notes: Optional[str] = None
    dismissed: Optional[bool] = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    timezone_offset_minutes: Optional[int] = None


class ChatResponse(BaseModel):
    reply: str
    actions_taken: List[Dict[str, Any]] = Field(default_factory=list)
    mode: str = "local"  # "gemini" or "local"
