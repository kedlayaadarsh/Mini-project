# Medi AI

Medi AI is a healthcare application for prescription recognition and personal healthcare management. The architecture is a modular monolith: a React frontend communicates with a FastAPI backend, with AI and document processing organized in a separate `ai_engine/` package.

## Repository layout

- `frontend/` — React, Vite, and TypeScript client scaffold.
- `backend/` — Python 3.11 and FastAPI application scaffold, including API, configuration, database, model, schema, service, and test areas.
- `ai_engine/` — planned modules for prescription OCR, document OCR, medicine extraction, and medicine matching.
- `docs/` — architecture and project documentation.

## Local setup

Install the frontend dependencies with `cd frontend && npm install`, then start its development server with `npm run dev`.

For the backend, create and activate a Python 3.11 virtual environment, then install dependencies with `pip install -r requirements.txt`. Copy `backend/.env.example` to `backend/.env` and set local configuration values before running the API with `uvicorn app.main:app --reload` from `backend/`.

This repository currently contains project scaffolding only. Database setup, AI model installation, external integrations, and application features are not configured yet. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the intended system design.
