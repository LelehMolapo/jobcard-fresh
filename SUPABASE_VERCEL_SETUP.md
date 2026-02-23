# Supabase + Vercel Setup Guide

This project is now configured to use `DATABASE_URL` first (PostgreSQL/Supabase), with SQLite only as local fallback.

## 1. Create Supabase Project
1. Go to https://supabase.com and create a new project.
2. Wait until project provisioning is complete.
3. Open `Project Settings -> Database`.
4. Copy a PostgreSQL connection string (prefer the Transaction Pooler URL for serverless).

## 2. Get the Right Connection String
Use a URL in this format:

`postgresql://USER:PASSWORD@HOST:PORT/DATABASE?sslmode=require`

Notes:
- If Supabase gives `postgres://...`, this app converts it automatically.
- Keep `sslmode=require` in production.

## 3. Add Environment Variables in Vercel
In Vercel project settings, add:
- `DATABASE_URL` = your Supabase connection string
- `SECRET_KEY` = a strong random secret

Recommended: add these in `Production`, `Preview`, and `Development` environments.

## 4. Local Development (Optional)
You can also put this in local `.env`:

```env
DATABASE_URL=postgresql://USER:PASSWORD@HOST:PORT/DATABASE?sslmode=require
SECRET_KEY=change-me
```

If `DATABASE_URL` is missing, local SQLite (`database.db`) is used.

## 5. Deploy
1. Push code to your git remote.
2. Trigger a Vercel deploy.
3. On first run, Flask will create tables automatically via `db.create_all()`.

## 6. Data Migration (If you already have SQLite data)
If you need existing SQLite data moved to Supabase, do this as a separate migration step.
Recommended options:
- Use a one-off migration script/tool (safe for repeatable migration).
- Export/import per table with admin tools.

If you want, I can build a dedicated migration script for this codebase in the next step.
