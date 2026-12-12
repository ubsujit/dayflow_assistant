# DayFlow AI — Office & Personal Assistant

A full-stack AI assistant web app for managing day-to-day **office** and **personal** tasks, **calendar scheduling**, **time management** (Focus/Pomodoro timer + conflict detection), **reminders**, and **daily briefings**, powered by the **Gemini API free tier** and ready for **free cloud hosting**.

## Features
- **AI Chat Assistant**: Natural language commands to add tasks, schedule events, set reminders, complete tasks, and generate daily briefings. Works with your free **Gemini API key** (`gemini-2.5-flash`) and includes a built-in **Local Smart Engine** fallback if no key is set.
- **Office & Personal Workspaces**: Filter tasks, calendar events, reminders, and briefings by `All`, `Office`, or `Personal`.
- **Calendar & Conflict Detection**: Schedule events with start/end times and automatic overlap warnings.
- **Time Management**: Built-in 25m / 15m / 5m Focus Timer + estimated task duration tracking.
- **Reminders & Alerts**: Due-time tracking with in-app toasts and optional Browser Notifications.

## Run Locally
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

## Get a Free Gemini API Key
1. Visit Google AI Studio (`https://aistudio.google.com/apikey`) and sign in with your Google account.
2. Click **Create API Key** (free tier includes generous daily requests for `gemini-2.5-flash`).
3. Either set `GEMINI_API_KEY` in your hosting environment variables, or paste it in the app's **Settings & Gemini Key** modal.

## Deploy for Free

### Option 1: Render (Recommended for persistent web service)
1. Push this folder to a GitHub repository.
2. In Render (`https://render.com`), click **New + -> Blueprint** (or **Web Service**), connect your repo, and Render will automatically detect `render.yaml` (`plan: free`).
3. Add `GEMINI_API_KEY` in Environment Variables and deploy.

### Option 2: Vercel (Free Serverless)
1. Install Vercel CLI (`npm i -g vercel`) or import your GitHub repo on `https://vercel.com`.
2. Vercel uses `vercel.json` and `api/index.py` automatically (SQLite stores temporary runtime data in `/tmp/dayflow.db` on serverless).
3. Add `GEMINI_API_KEY` in Project Settings -> Environment Variables and deploy.

### Option 3: Hugging Face Spaces / Koyeb / Fly.io (Docker)
Use the included `Dockerfile` on any free Docker-capable host.

## Run End-to-End Tests
```bash
python3 -m unittest discover -s tests -v
```
