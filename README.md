# DrivenSync

A lightweight Flask web app for tracking member participation, activities, and scores — built for **Driven Ecclesia** but designed to be configurable for other organizations.

DrivenSync replaces spreadsheet-based attendance and scoring with a simple, server-rendered dashboard: manage a member directory, log activities, record scores, generate a leaderboard, and even mark attendance automatically from a scanned sign-in sheet using OCR.

## Features

- **Dashboard** — at-a-glance counts of members, activities, and scores recorded.
- **Member management** — add, edit, and delete members (name, gender, date of birth, email, phone, address), listed alphabetically.
- **Bulk import** — upload a `.csv` or `.xlsx` file of members, with:
  - A downloadable import template with the correct column headers.
  - Automatic cleanup of phone numbers, emails, and dates.
  - A preview screen that flags rows as **Ready**, **Duplicate**, or **Invalid** before anything is written to the database.
- **Activities** — create and delete activities, each with a category, date, description, and max score.
- **Score entry** — record a score per member for a given activity in one form.
- **OCR attendance** — upload a photo of a sign-in sheet; DrivenSync extracts the names (via EasyOCR) and fuzzy-matches them against the member list so attendance can be confirmed and saved in bulk.
- **Leaderboard** — ranks members by total score across all activities, with an Excel export.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Flask |
| Database | PostgreSQL (via [Supabase](https://supabase.com)), accessed with `psycopg2` and a connection pool |
| Data handling | pandas, openpyxl |
| OCR | EasyOCR + Pillow (loaded lazily, only when the OCR route is used) |
| Server | Gunicorn |

## Project structure

```
.
├── app.py             # Flask routes and request handling
├── database.py        # All database access (connection pool + queries)
├── requirements.txt   # Python dependencies
├── Procfile            # Process definition for deployment (gunicorn)
└── templates/          # Jinja2 HTML templates (not included in this listing)
```

## Getting started

### Prerequisites

- Python 3.10+
- A PostgreSQL database (the project is set up for Supabase's connection pooler, but any Postgres instance works)

### Installation

```bash
git clone <repo-url>
cd drivensync
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Configuration

DrivenSync needs two secrets to run: a database connection string and a Flask session secret key. **Set these as environment variables rather than hardcoding them** — see [Security notes](#security-notes) below.

```bash
export DATABASE_URL="postgresql://<user>:<password>@<host>:<port>/<database>"
export FLASK_SECRET_KEY="a-long-random-string"
```

### Database schema

DrivenSync expects the following tables to already exist:

- `members` (`MemberID`, `FullName`, `Gender`, `DateOfBirth`, `Email`, `PhoneNumber`, `HouseAddress`)
- `activities` (`ActivityID`, `ActivityName`, `Category`, `ActivityDate`, `MaxScore`, `Description`)
- `scores` (`ScoreID`, `MemberID`, `ActivityID`, `Score`)

### Run locally

```bash
python app.py
```

The app starts at `http://127.0.0.1:5000`.

### Deploy

A `Procfile` is included for platforms like Heroku or Render:

```
web: gunicorn app:app
```

## Usage overview

1. **Add members** individually via `/members`, or in bulk via `/import-members` (download the template first from the dashboard, fill it in, upload, review the preview, then confirm).
2. **Create an activity** under `/activities`.
3. **Record scores** by opening an activity and entering a score per member — or use `/ocr` to upload a photo of the sign-in sheet and auto-match attendees.
4. **View the leaderboard** at `/leaderboard`, and export it to Excel at any time.

## Security notes

Before deploying or open-sourcing this repository:

- **Move the database credentials out of `database.py`.** The Supabase connection string (including the password) is currently hardcoded and should be loaded from an environment variable (e.g. `os environ["DATABASE_URL"]`), especially since it's visible in this file as committed.
- **Move the Flask `secret_key` out of `app.py`** the same way — it's currently a hardcoded placeholder value.
- Consider adding basic authentication in front of the app, since it currently has no login or access control.

## Roadmap

Per the current build priorities, the Activities module is the focus before Scores, Leaderboard, Reports, and an AI-assisted scoring module ("PollScore") are hardened further.

## License

Add a license of your choosing (e.g. MIT) here.
