"""ArthikSetu backend entry point.

All worker data lives behind the authenticated, per-user `/api/v1` API
(see `app/`). The remaining `/api/*` routes below are stateless legacy AI
and scheme helpers that hold no user data; they will be trimmed or moved
into `/api/v1` as the Income Passport rebuild progresses.

Run:  alembic upgrade head && uvicorn main:app --reload
"""

from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

from app.api import api_router  # noqa: E402
from app.config import get_settings  # noqa: E402
from gemini_service import (  # noqa: E402
    chat_with_ai_assistant,
    decode_financial_message,
    predict_income_risk,
    verify_document_with_ai,
)
from schemes import SCHEMES_DB, get_eligible_schemes, simplify_scheme_explanation  # noqa: E402

settings = get_settings()

app = FastAPI(title="ArthikSetu API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,  # auth uses Bearer tokens, not cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(api_router)


@app.get("/")
def read_root():
    return {"message": "ArthikSetu API is running", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Legacy stateless endpoints (no user data stored)
# ---------------------------------------------------------------------------

class UserProfile(BaseModel):
    age: int
    income: float  # annual income, supplied by the client
    occupation: str
    category: Optional[str] = None  # e.g. "General", "SC", "ST", "Women"


class ChatMessage(BaseModel):
    message: str
    history: List[Dict] = []  # kept on the client; the server stores no chat history


class EarningsHistory(BaseModel):
    data: List[Dict]  # [{"date": "2025-01", "amount": 45000}, ...]


class MessageDecodeRequest(BaseModel):
    message: str


class EarningsData(BaseModel):
    platform_data: Dict[str, float]
    total_earnings: float


@app.post("/api/recommend_schemes")
def recommend_schemes_endpoint(profile: UserProfile):
    try:
        recommendations = get_eligible_schemes(profile.model_dump())
        return {"schemes": recommendations, "count": len(recommendations)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/all_schemes")
def get_all_schemes():
    return {"schemes": SCHEMES_DB}


@app.post("/api/simplify_scheme")
async def simplify_scheme_endpoint(profile: UserProfile):
    try:
        recommendations = get_eligible_schemes(profile.model_dump())
        simplified = [
            {**scheme, "simple_explanation": simplify_scheme_explanation(scheme)}
            for scheme in recommendations
        ]
        return {"schemes": simplified, "count": len(simplified)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat")
async def chat_endpoint(request: ChatMessage):
    try:
        history = request.history[-20:]
        response = await chat_with_ai_assistant(request.message, history)
        return {"response": response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/predict_risk")
async def predict_risk_endpoint(request: EarningsHistory):
    try:
        return await predict_income_risk(request.data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/decode_message")
async def decode_message_endpoint(request: MessageDecodeRequest):
    try:
        return {"decoded_message": await decode_financial_message(request.message)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/unified_dashboard")
async def unified_dashboard_endpoint(request: EarningsData):
    platforms = list(request.platform_data)
    return {
        "total_earnings": request.total_earnings,
        "platform_breakdown": request.platform_data,
        "top_platform": max(request.platform_data, key=request.platform_data.get) if platforms else None,
        "platform_count": len(platforms),
        "average_per_platform": request.total_earnings / len(platforms) if platforms else 0,
    }


@app.post("/api/verify_document")
async def verify_document(file: UploadFile = File(...), doc_type: str = Form(...)):
    """Identity-document check via Gemini Vision.

    This is an AI reading of an image, not an official verification, and it
    no longer adds anything to income. Income now comes only from the
    source-labelled ledger (`/api/v1/ledger`, `/api/v1/ingest/*`).
    """
    if doc_type.lower() in {"income proof", "income_proof", "salary slip", "bank statement", "earning proof"}:
        raise HTTPException(
            status_code=410,
            detail="Income documents are no longer accepted here. Use /api/v1/ingest instead.",
        )
    try:
        file_bytes = await file.read()
        result = verify_document_with_ai(file_bytes, file.content_type or "image/jpeg", doc_type)
        confidence_score = {"high": 0.95, "medium": 0.75, "low": 0.5}.get(result.get("confidence", "medium"), 0.75)
        if result.get("is_valid"):
            return {
                "status": "ai_checked",
                "doc_type": doc_type,
                "extracted_id": result.get("extracted_id"),
                "message": f"{doc_type} looks valid to an automated AI check. This is not an official verification.",
                "confidence_score": confidence_score,
                "verification_source": "ai_upload",
                "reason": result.get("reason"),
            }
        return {
            "status": "rejected",
            "doc_type": doc_type,
            "message": f"{doc_type} could not be checked",
            "confidence_score": 0.2,
            "verification_source": "ai_upload",
            "reason": result.get("reason", f"Document does not appear to be a valid {doc_type}"),
            "suggestion": "Try verifying via DigiLocker for a government-backed result.",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
