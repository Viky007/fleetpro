# FleetPro – Vehicle Fleet & Business Management System

FleetPro is a full-stack web application built for rental and tourist vehicle businesses (5–10 vehicles) to manage vehicles, drivers, customers, bookings, trips, income & payments, fuel, maintenance, driver payroll, general business expenses, notifications, reports, and true accrual Profit & Loss vs Cash Flow in **Indian Rupees (INR ₹)**.

## Technology Stack

- **Frontend:** React 18, TypeScript, Tailwind CSS, Lucide React, Recharts, React Router, React Hook Form, Zod
- **Backend:** Python FastAPI, SQLAlchemy 2.0 ORM, Pydantic v2, JWT + Bcrypt authentication, ReportLab (PDF), OpenPyXL (Excel)
- **Database:** PostgreSQL with Alembic migrations (24+ normalized tables, `NUMERIC(12,2)` money precision)

## Quick Start

### 1. Environment Configuration

Copy `.env.example` to `.env` in the root directory and configure your PostgreSQL credentials and `SECRET_KEY`:

```bash
cp .env.example .env
```

### 2. Supabase PostgreSQL Setup

1. Create a project at [supabase.com](https://supabase.com).
2. Open **Connect** (top bar) or **Project Settings → Database → Connection string** and select **Session pooler** (port `5432`, IPv4 compatible with Alembic & SQLAlchemy).
3. Put your Supabase URI and password into `.env`:

```env
DATABASE_URL="postgresql+psycopg://postgres.<PROJECT_REF>:<YOUR_DB_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require"
```

*(FleetPro automatically normalizes `postgres://` or `postgresql://` URLs and enables `sslmode=require` for Supabase.)*

### 3. Backend Setup & Migrations

```bash
cd backend
python -m venv .venv
# Windows:
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Run Alembic database migrations:
.\.venv\Scripts\python.exe -m alembic upgrade head
# Start FastAPI server:
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 4. Initialize Owner Account

Option A (Web UI): Open the app in the browser—on first launch with an empty `users` table, FleetPro shows the **First-Time Owner Setup** form. Once created, public registration is permanently disabled.

Option B (CLI):

```bash
cd backend
.\.venv\Scripts\python.exe -m app.cli init-owner --username admin --email owner@fleetpro.in --name "Fleet Owner"
```

### 5. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Running Automated Tests

```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
