import json
import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import httpx

from . import database as db

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _local_now(tz_offset_minutes: Optional[int] = None) -> datetime:
    if tz_offset_minutes is not None:
        # JS getTimezoneOffset() is minutes behind UTC (e.g. IST +5:30 -> -330)
        return datetime.utcnow() - timedelta(minutes=tz_offset_minutes)
    return datetime.now()


def _parse_relative_date(text: str, now: datetime) -> str:
    lower = text.lower()
    iso_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", lower)
    if iso_match:
        return iso_match.group(1)
    if "day after tomorrow" in lower:
        return (now + timedelta(days=2)).strftime("%Y-%m-%d")
    if "tomorrow" in lower:
        return (now + timedelta(days=1)).strftime("%Y-%m-%d")
    return now.strftime("%Y-%m-%d")


def _to_24h(hour: int, minute: int, ampm: Optional[str]) -> str:
    if ampm:
        ap = ampm.lower()
        if ap == "pm" and hour < 12:
            hour += 12
        elif ap == "am" and hour == 12:
            hour = 0
    hour = max(0, min(23, hour))
    minute = max(0, min(59, minute))
    return f"{hour:02d}:{minute:02d}"


def _parse_time_range(text: str, default_start: str = "09:00") -> Tuple[str, str]:
    # Matches "10:00 to 11:30", "2pm-3:30pm", "from 14:00 to 15:00"
    range_pat = re.search(
        r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*(?:to|-|–)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?",
        text,
        re.IGNORECASE,
    )
    if range_pat:
        h1, m1, ap1, h2, m2, ap2 = range_pat.groups()
        ap1 = ap1 or ap2
        start = _to_24h(int(h1), int(m1 or 0), ap1)
        end = _to_24h(int(h2), int(m2 or 0), ap2)
        if end <= start:
            sh, sm = map(int, start.split(":"))
            end_dt = datetime(2000, 1, 1, sh, sm) + timedelta(hours=1)
            end = end_dt.strftime("%H:%M")
        return start, end

    single_pat = re.search(r"(?:at|@)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text, re.IGNORECASE)
    if single_pat:
        h1, m1, ap1 = single_pat.groups()
        start = _to_24h(int(h1), int(m1 or 0), ap1)
        sh, sm = map(int, start.split(":"))
        end_dt = datetime(2000, 1, 1, sh, sm) + timedelta(hours=1)
        return start, end_dt.strftime("%H:%M")

    sh, sm = map(int, default_start.split(":"))
    end_dt = datetime(2000, 1, 1, sh, sm) + timedelta(hours=1)
    return default_start, end_dt.strftime("%H:%M")


def _detect_category(text: str) -> str:
    lower = text.lower()
    personal_kw = [
        "personal", "home", "family", "mom", "dad", "dentist", "doctor", "gym",
        "grocery", "groceries", "shopping", "dinner", "lunch", "friend", "birthday",
        "bill", "rent", "workout", "medicine", "appointment",
    ]
    office_kw = [
        "office", "work", "meeting", "client", "report", "sprint", "standup",
        "project", "email", "deck", "presentation", "budget", "team", "manager",
        "deadline", "review", "code", "deploy", "proposal",
    ]
    if any(k in lower for k in personal_kw) and not any(k in lower for k in office_kw):
        return "personal"
    if "personal" in lower:
        return "personal"
    return "office"


def _detect_priority(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in ["high priority", "urgent", "asap", "critical", "important", "p1"]):
        return "high"
    if any(k in lower for k in ["low priority", "whenever", "someday", "p3"]):
        return "low"
    return "medium"


def execute_actions(actions: List[Dict[str, Any]], db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    executed: List[Dict[str, Any]] = []
    for act in actions:
        atype = act.get("type")
        data = act.get("data") or {}
        try:
            if atype == "create_task" and data.get("title"):
                task = db.create_task(data, db_path=db_path)
                executed.append({"type": "create_task", "status": "ok", "item": task})
            elif atype == "complete_task" and data.get("id"):
                task = db.update_task(int(data["id"]), {"completed": True}, db_path=db_path)
                if task:
                    executed.append({"type": "complete_task", "status": "ok", "item": task})
            elif atype == "create_event" and data.get("title") and data.get("date"):
                start = data.get("start_time", "09:00")
                end = data.get("end_time", "10:00")
                conflicts = db.find_event_conflicts(data["date"], start, end, db_path=db_path)
                event = db.create_event(data, db_path=db_path)
                executed.append({
                    "type": "create_event",
                    "status": "ok",
                    "item": event,
                    "conflicts": conflicts,
                })
            elif atype == "create_reminder" and data.get("title") and data.get("remind_at"):
                rem = db.create_reminder(data, db_path=db_path)
                executed.append({"type": "create_reminder", "status": "ok", "item": rem})
            elif atype == "dismiss_reminder" and data.get("id"):
                rem = db.update_reminder(int(data["id"]), {"dismissed": True}, db_path=db_path)
                if rem:
                    executed.append({"type": "dismiss_reminder", "status": "ok", "item": rem})
        except Exception as exc:
            executed.append({"type": atype or "unknown", "status": "error", "error": str(exc)})
    return executed


def build_briefing_data(
    tz_offset_minutes: Optional[int] = None,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    now = _local_now(tz_offset_minutes)
    today_str = now.strftime("%Y-%m-%d")

    all_tasks = db.list_tasks(completed=False, db_path=db_path)
    completed_tasks = db.list_tasks(completed=True, db_path=db_path)
    today_events = db.list_events(date=today_str, db_path=db_path)
    active_reminders = db.list_reminders(include_dismissed=False, db_path=db_path)

    office_tasks = [t for t in all_tasks if t["category"] == "office"]
    personal_tasks = [t for t in all_tasks if t["category"] == "personal"]
    high_priority = [t for t in all_tasks if t["priority"] == "high"]
    overdue_tasks = [t for t in all_tasks if t.get("due_date") and t["due_date"] < today_str]
    due_today_tasks = [t for t in all_tasks if t.get("due_date") == today_str]

    scheduled_minutes = 0
    for ev in today_events:
        try:
            sh, sm = map(int, ev["start_time"].split(":"))
            eh, em = map(int, ev["end_time"].split(":"))
            diff = (eh * 60 + em) - (sh * 60 + sm)
            if diff > 0:
                scheduled_minutes += diff
        except Exception:
            pass

    lines = [f"Good {_time_greeting(now)}! Here is your briefing for {now.strftime('%A, %b %d, %Y')}:"]
    lines.append(
        f"- Schedule: {len(today_events)} event(s) today ({round(scheduled_minutes / 60, 1)} hrs booked)."
    )
    lines.append(
        f"- Tasks: {len(all_tasks)} pending ({len(office_tasks)} office, {len(personal_tasks)} personal), {len(high_priority)} high priority."
    )
    if overdue_tasks:
        lines.append(f"- Overdue: {len(overdue_tasks)} task(s) past due date — tackle these first.")
    if due_today_tasks:
        lines.append(f"- Due Today: {', '.join(t['title'] for t in due_today_tasks[:3])}.")
    if active_reminders:
        lines.append(f"- Active Reminders: {len(active_reminders)} upcoming.")

    if high_priority:
        top = high_priority[0]
        lines.append(f"Suggested Focus: Start with \"{top['title']}\" ({top['category']}, ~{top['estimated_minutes']} min).")
    elif today_events:
        lines.append(f"Next up on calendar: \"{today_events[0]['title']}\" at {today_events[0]['start_time']}.")
    else:
        lines.append("Your calendar is open today — great time for deep work or clearing personal errands.")

    return {
        "date": today_str,
        "greeting": f"Good {_time_greeting(now)}",
        "summary": "\n".join(lines),
        "stats": {
            "pending_tasks": len(all_tasks),
            "completed_tasks": len(completed_tasks),
            "office_pending": len(office_tasks),
            "personal_pending": len(personal_tasks),
            "high_priority": len(high_priority),
            "overdue": len(overdue_tasks),
            "today_events": len(today_events),
            "scheduled_minutes": scheduled_minutes,
            "active_reminders": len(active_reminders),
        },
        "today_events": today_events,
        "high_priority_tasks": high_priority[:5],
        "overdue_tasks": overdue_tasks,
        "active_reminders": active_reminders[:5],
    }


def _time_greeting(now: datetime) -> str:
    if now.hour < 12:
        return "morning"
    if now.hour < 17:
        return "afternoon"
    return "evening"


def _local_assistant_reply(
    message: str,
    tz_offset_minutes: Optional[int] = None,
    db_path: Optional[str] = None,
) -> Tuple[str, List[Dict[str, Any]]]:
    now = _local_now(tz_offset_minutes)
    lower = message.lower().strip()

    # 1. Daily briefing / summary / plan my day
    if any(k in lower for k in ["briefing", "summary", "plan my day", "what's on my plate", "today's plan", "overview"]):
        briefing = build_briefing_data(tz_offset_minutes=tz_offset_minutes, db_path=db_path)
        return briefing["summary"], []

    # 2. Complete a task
    comp_match = re.search(r"(?:complete|finish|done with|mark done|check off)\s+(?:task\s*#?(\d+)|(?:task\s+)?(.+))", lower)
    if comp_match:
        tid, title_q = comp_match.groups()
        pending = db.list_tasks(completed=False, db_path=db_path)
        target = None
        if tid:
            target = next((t for t in pending if t["id"] == int(tid)), None)
        elif title_q:
            q = title_q.strip(" .!\"'")
            target = next((t for t in pending if q in t["title"].lower()), None)
        if target:
            executed = execute_actions([{"type": "complete_task", "data": {"id": target["id"]}}], db_path=db_path)
            return f"Marked \"{target['title']}\" as completed.", executed
        return "I couldn't find a matching pending task to complete. Try specifying the task title or ID.", []

    # 3. Create reminder
    if any(k in lower for k in ["remind me", "reminder", "alert me"]):
        date_str = _parse_relative_date(message, now)
        start_time, _ = _parse_time_range(message, default_start=(now + timedelta(hours=1)).strftime("%H:%M"))
        category = _detect_category(message)
        clean_title = re.sub(
            r"^(?:please\s+)?(?:remind me to|set a reminder to|set reminder for|add reminder|remind me)\s*",
            "",
            message.strip(),
            flags=re.IGNORECASE,
        )
        clean_title = re.sub(
            r"\b(?:today|tomorrow|day after tomorrow|on\s+20\d{2}-\d{2}-\d{2}|at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b",
            "",
            clean_title,
            flags=re.IGNORECASE,
        ).strip(" ,.-")
        if not clean_title:
            clean_title = "Follow-up reminder"
        remind_at = f"{date_str}T{start_time}"
        executed = execute_actions(
            [{"type": "create_reminder", "data": {"title": clean_title, "category": category, "remind_at": remind_at}}],
            db_path=db_path,
        )
        return f"Reminder set: \"{clean_title}\" ({category}) for {date_str} at {start_time}.", executed

    # 4. Schedule event / meeting / calendar
    if any(k in lower for k in ["schedule", "calendar", "meeting", "book ", "appointment", "time block"]):
        date_str = _parse_relative_date(message, now)
        start_time, end_time = _parse_time_range(message, default_start="10:00")
        category = _detect_category(message)
        clean_title = re.sub(
            r"^(?:please\s+)?(?:schedule|book|add to calendar|create event|set up)\s+(?:a\s+|an\s+)?(?:office\s+|personal\s+)?",
            "",
            message.strip(),
            flags=re.IGNORECASE,
        )
        clean_title = re.sub(
            r"\b(?:today|tomorrow|day after tomorrow|on\s+20\d{2}-\d{2}-\d{2}|from\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s*(?:to|-|–)\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)?|at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b",
            "",
            clean_title,
            flags=re.IGNORECASE,
        ).strip(" ,.-")
        if not clean_title:
            clean_title = "Scheduled Block"
        executed = execute_actions(
            [
                {
                    "type": "create_event",
                    "data": {
                        "title": clean_title,
                        "category": category,
                        "date": date_str,
                        "start_time": start_time,
                        "end_time": end_time,
                    },
                }
            ],
            db_path=db_path,
        )
        conflicts = executed[0].get("conflicts", []) if executed else []
        msg = f"Scheduled \"{clean_title}\" ({category}) on {date_str} from {start_time} to {end_time}."
        if conflicts:
            msg += f" Note: this overlaps with {len(conflicts)} existing event(s): {', '.join(c['title'] for c in conflicts)}."
        return msg, executed

    # 5. Add task / to-do
    if any(k in lower for k in ["add task", "new task", "todo", "to-do", "add an office task", "add a personal task", "need to ", "i have to "]):
        date_str = _parse_relative_date(message, now) if any(w in lower for w in ["today", "tomorrow", "202"]) else None
        category = _detect_category(message)
        priority = _detect_priority(message)
        clean_title = re.sub(
            r"^(?:please\s+)?(?:add\s+(?:an?\s+)?(?:office\s+|personal\s+)?(?:task|to-do|todo)\s*(?:to|:)?|new\s+task\s*:?|i\s+need\s+to|i\s+have\s+to)\s*",
            "",
            message.strip(),
            flags=re.IGNORECASE,
        )
        clean_title = re.sub(
            r"\b(?:high priority|low priority|medium priority|urgent|asap|office|personal)\b",
            "",
            clean_title,
            flags=re.IGNORECASE,
        ).strip(" ,.-")
        if not clean_title:
            clean_title = message.strip()
        executed = execute_actions(
            [
                {
                    "type": "create_task",
                    "data": {
                        "title": clean_title,
                        "category": category,
                        "priority": priority,
                        "due_date": date_str,
                        "estimated_minutes": 30,
                    },
                }
            ],
            db_path=db_path,
        )
        due_part = f", due {date_str}" if date_str else ""
        return f"Added {category} task: \"{clean_title}\" (priority: {priority}{due_part}).", executed

    # 6. Time management / what should I do next?
    if any(k in lower for k in ["what should i do", "prioritize", "focus", "time management", "free time"]):
        pending = db.list_tasks(completed=False, db_path=db_path)
        events = db.list_events(date=now.strftime("%Y-%m-%d"), db_path=db_path)
        if not pending:
            return "You have no pending tasks right now! Want me to add a task or schedule a focus block?", []
        top = pending[0]
        return (
            f"You have {len(pending)} pending task(s) and {len(events)} event(s) today. "
            f"Your top priority is \"{top['title']}\" ({top['category']}, {top['priority']} priority, ~{top['estimated_minutes']} min). "
            "Try running a 25-minute Focus Timer session on it now.",
            [],
        )

    # Default helpful response
    return (
        "I can help you manage your office and personal day! Try asking me to:\n"
        "- \"Add an office task to review the Q4 proposal tomorrow high priority\"\n"
        "- \"Schedule a personal gym session today from 18:00 to 19:00\"\n"
        "- \"Remind me to call Mom at 7pm today\"\n"
        "- \"Give me my daily briefing\"\n"
        "(Tip: Add your free Gemini API key in Settings for full conversational AI reasoning.)",
        [],
    )


async def process_chat(
    message: str,
    api_key: Optional[str] = None,
    tz_offset_minutes: Optional[int] = None,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    effective_key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
    now = _local_now(tz_offset_minutes)

    db.add_chat_message("user", message, db_path=db_path)

    if not effective_key:
        reply, executed = _local_assistant_reply(message, tz_offset_minutes=tz_offset_minutes, db_path=db_path)
        db.add_chat_message("assistant", reply, json.dumps(executed), db_path=db_path)
        return {"reply": reply, "actions_taken": executed, "mode": "local"}

    # Build live workspace context for Gemini
    tasks = db.list_tasks(completed=False, db_path=db_path)[:25]
    today_str = now.strftime("%Y-%m-%d")
    events = db.list_events(db_path=db_path)[:25]
    reminders = db.list_reminders(include_dismissed=False, db_path=db_path)[:20]

    system_prompt = (
        "You are DayFlow AI, a practical, concise personal and office productivity assistant.\n"
        f"Current local date & time: {now.strftime('%Y-%m-%d %H:%M (%A)')}.\n"
        "You help with: calendar scheduling, time management, reminders, to-do tasks (office & personal), and daily briefings.\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        "{\n"
        '  "reply": "Your helpful, concise response to the user",\n'
        '  "actions": [\n'
        '    {"type": "create_task", "data": {"title": "...", "category": "office|personal", "priority": "high|medium|low", "due_date": "YYYY-MM-DD or null", "estimated_minutes": 30}},\n'
        '    {"type": "complete_task", "data": {"id": 123}},\n'
        '    {"type": "create_event", "data": {"title": "...", "category": "office|personal", "date": "YYYY-MM-DD", "start_time": "HH:MM", "end_time": "HH:MM", "location": "", "notes": ""}},\n'
        '    {"type": "create_reminder", "data": {"title": "...", "category": "office|personal", "remind_at": "YYYY-MM-DDTHH:MM", "notes": ""}},\n'
        '    {"type": "dismiss_reminder", "data": {"id": 123}}\n'
        "  ]\n"
        "}\n"
        "Only include actions the user asked for or clearly implied. Use 24-hour HH:MM times.\n\n"
        f"Current pending tasks: {json.dumps(tasks)}\n"
        f"Current calendar events (today is {today_str}): {json.dumps(events)}\n"
        f"Active reminders: {json.dumps(reminders)}\n"
    )

    def _build_payload(model_id: str) -> Dict[str, Any]:
        gen_cfg: Dict[str, Any] = {
            "temperature": 0.3,
            "responseMimeType": "application/json",
            "maxOutputTokens": 600,
        }
        if "2.5" in model_id:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
        return {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": message}]}],
            "generationConfig": gen_cfg,
        }

    model_name = (os.environ.get("GEMINI_MODEL") or "").strip() or GEMINI_MODEL or "gemini-2.5-flash"
    models_to_try = [model_name]
    if model_name != "gemini-2.0-flash":
        models_to_try.append("gemini-2.0-flash")

    try:
        body = None
        async with httpx.AsyncClient(timeout=18.0) as client:
            for idx, m in enumerate(models_to_try):
                url = GEMINI_ENDPOINT.format(model=m)
                resp = await client.post(
                    url,
                    headers={"x-goog-api-key": effective_key, "Content-Type": "application/json"},
                    json=_build_payload(m),
                )
                if resp.status_code == 404 and idx < len(models_to_try) - 1:
                    continue
                resp.raise_for_status()
                body = resp.json()
                break

        raw_text = (
            body.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        parsed = json.loads(raw_text)
        reply = parsed.get("reply") or "Done!"
        actions = parsed.get("actions") or []
        executed = execute_actions(actions, db_path=db_path)
        db.add_chat_message("assistant", reply, json.dumps(executed), db_path=db_path)
        return {"reply": reply, "actions_taken": executed, "mode": "gemini"}
    except httpx.HTTPStatusError as exc:
        err_detail = f"HTTP {exc.response.status_code}"
        try:
            err_msg = exc.response.json().get("error", {}).get("message")
            if err_msg:
                err_detail += f": {err_msg}"
        except Exception:
            pass
        reply, executed = _local_assistant_reply(message, tz_offset_minutes=tz_offset_minutes, db_path=db_path)
        reply = f"(Gemini API fallback - {err_detail}) {reply}"
        db.add_chat_message("assistant", reply, json.dumps(executed), db_path=db_path)
        return {"reply": reply, "actions_taken": executed, "mode": "local-fallback"}
    except Exception as exc:
        # Graceful fallback to local engine if API key is invalid/rate-limited
        reply, executed = _local_assistant_reply(message, tz_offset_minutes=tz_offset_minutes, db_path=db_path)
        reply = f"(Gemini API fallback: {type(exc).__name__}) {reply}"
        db.add_chat_message("assistant", reply, json.dumps(executed), db_path=db_path)
        return {"reply": reply, "actions_taken": executed, "mode": "local-fallback"}
