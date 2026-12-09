from fastapi import FastAPI, UploadFile, File, HTTPException
from pathlib import Path
from PIL import Image
from io import BytesIO
import uuid
from .ocr_service import extract_handwritten_text
app = FastAPI(
    title="Prescription Recognition System",
    description="Backend for Intelligent Handwritten Prescription Recognition and Medicine Information"
)

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

@app.get("/")
def home():
    return {
        "message": "Prescription Recognition Backend is running!",
        "status": "success"
    }


@app.post("/upload-prescription")
async def upload_prescription(file: UploadFile = File(...)):

    allowed_types = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp"
    }

    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Only JPG, PNG and WEBP images are allowed"
        )

    image_data = await file.read()

    if len(image_data) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail="Image size must be below 5 MB"
        )

    try:
        image = Image.open(BytesIO(image_data))
        image.verify()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid image file"
        )

    filename = str(uuid.uuid4()) + allowed_types[file.content_type]

    file_path = UPLOAD_DIR / filename
    file_path.write_bytes(image_data)

    return {
        "message": "Prescription uploaded successfully",
        "filename": filename,
        "status": "uploaded"
    }
