# QUADCORE — New Starter Project

A clean, separate starter implementation using React + Vite, FastAPI, SQLAlchemy and PostgreSQL-compatible configuration.

## Requirements
- Python 3.10+
- Node.js 18+
- PostgreSQL (optional for first launch; SQLite is the default)

## 1. Backend setup (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

Backend: http://127.0.0.1:8000  
Swagger: http://127.0.0.1:8000/docs  
Health: http://127.0.0.1:8000/health

By default, the app creates `backend/quadcore.db` (SQLite) so it can start without PostgreSQL credentials.

### Use PostgreSQL
1. Create a database named `quadcore` in PostgreSQL.
2. Set the environment variable before starting the backend:

```powershell
$env:DATABASE_URL="postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/quadcore"
uvicorn main:app --reload
```

Use your own local password. Do not commit credentials.

## 2. Frontend setup (new terminal)

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

## Workflow
1. Upload a ZIP containing a Flask Python project.
2. Analyze the project.
3. Migrate supported routes.
4. Run the generated FastAPI app.
5. Run target endpoint smoke tests.
6. Download the generated project ZIP.

## Important scope and limitations
This is a fresh starter/MVP, not a drop-in update of an existing QUADCORE installation.
- Migration supports Flask routes using GET, POST, PUT and DELETE with static literal `jsonify({...})` responses.
- Request parameters, request bodies, dynamic logic, authentication, templates, ORM/database behavior and external service integrations are not translated.
- Verification currently performs target endpoint smoke tests. It does not compare source and target responses.
- The run-process registry is in memory and is intended for local development, not multi-worker or production deployment.
- ZIP extraction has basic traversal, file-count, size and encrypted-archive checks; production use needs further hardening and isolation.

Review generated code before running projects you do not trust.
