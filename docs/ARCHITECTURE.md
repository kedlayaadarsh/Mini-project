
# Medi AI – System Architecture

## 1. Project Overview

Medi AI is an AI-powered prescription recognition and personal healthcare management platform.

It provides:
- Handwritten prescription recognition.
- Medicine name and dosage extraction.
- Medicine information management.
- Medication reminders.
- Healthcare records management.
- Hospital receipt and medical document processing.
- Nearby hospitals, clinics and pharmacies.

## 2. Architecture Style

Use a modular monolithic architecture.

The backend will be a single FastAPI application divided into independent functional modules.

Do not introduce microservices at this stage.

## 3. Technology Stack

### Frontend
- React
- Vite
- TypeScript
- Tailwind CSS
- React Router
- Axios

### Backend
- Python 3.11
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic

### Database
- PostgreSQL

### AI and Document Processing
- PyTorch
- Hugging Face Transformers
- Microsoft TrOCR
- OpenCV
- Pillow
- spaCy or custom NLP rules
- RapidFuzz

### External Integrations
- Google Maps Platform
- Google Places API
- Hugging Face model repository

## 4. High-Level Architecture

Frontend:
React application
    |
    | HTTPS / REST API
    |
Backend:
FastAPI application
    |
    |-- Authentication module
    |-- Prescription module
    |-- OCR processing module
    |-- Medicine module
    |-- Healthcare records module
    |-- Document processing module
    |-- Reminder module
    |-- Nearby facilities module
    |
    |-- PostgreSQL database
    |
    |-- Private document storage
    |
    |-- External Maps and Places APIs

## 5. Backend Modules

### Authentication
- Registration
- Login
- Logout
- User profile
- Access control

### Prescriptions
- Upload prescription
- Process prescription
- Extract medicine details
- Verify extracted information
- Save prescription

### Medicine Management
- Medicine catalogue
- Medicine aliases
- Medicine search
- Medicine information retrieval

### Healthcare Records
- Manual healthcare record entry
- Hospital visit history
- Record editing
- Record deletion
- Record search

### Document Processing
- Receipt upload
- Medical document upload
- OCR extraction
- Document type identification
- Editable extraction results
- Verified record creation

### Reminders
- Create reminders
- Update reminders
- Delete reminders
- Reminder history

### Nearby Facilities
- Location permission
- Nearby facility search
- Hospital, clinic and pharmacy categories
- Map results
- Directions

## 6. AI Processing Pipelines

### Prescription Pipeline

Upload
    |
Image preprocessing
    |
TrOCR handwriting recognition
    |
NLP and rule-based extraction
    |
Medicine name matching
    |
User verification
    |
Save structured prescription

### Healthcare Document Pipeline

Upload document
    |
File validation
    |
Document type identification
    |
OCR processing
    |
Document-specific information extraction
    |
Editable verification screen
    |
Save verified healthcare record

## 7. Database

Use PostgreSQL as the primary relational database.

Initial tables:

- users
- patient_profiles
- prescriptions
- prescription_medicines
- medicines
- medicine_aliases
- healthcare_records
- healthcare_documents
- reminders
- reminder_logs

Use SQLAlchemy for database operations and Alembic for migrations.

## 8. File Storage

Store uploaded prescriptions, receipts and medical documents in private storage.

During local development, use a dedicated local upload directory.

Do not commit uploaded medical documents to GitHub.

Store document metadata and storage paths in PostgreSQL.

## 9. Security

- Hash passwords securely.
- Authenticate protected API requests.
- Enforce user-level data ownership.
- Validate uploaded files.
- Protect medical documents.
- Store secrets in environment variables.
- Never expose private medical documents through public URLs.
- Never automatically accept uncertain OCR results.

## 10. Development Principles

- Use clean and modular code.
- Keep API routes separate from business logic.
- Use Pydantic schemas for validation.
- Use SQLAlchemy models for database entities.
- Use environment variables for configuration.
- Write tests for important functionality.
- Avoid unnecessary dependencies.
- Do not implement fake functionality.
- Document API contracts.
- Keep frontend and backend responsibilities separate.

## 11. Development Order

1. Project structure and configuration.
2. Database design and connection.
3. Authentication.
4. Prescription upload.
5. OCR and medicine extraction.
6. Prescription verification.
7. Medicine catalogue.
8. Healthcare records.
9. Healthcare document OCR.
10. Medication reminders.
11. Nearby healthcare facilities.
12. Dashboard integration.
13. Testing and deployment.
