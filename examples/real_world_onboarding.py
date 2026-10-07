"""Sign-up check with a real-time Receita Federal lookup (FastAPI).

pip install cpfhub fastapi uvicorn
CPFHUB_API_KEY=your_key uvicorn examples.real_world_onboarding:app --reload
"""

import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from cpfhub import AsyncCPFHub, APITimeoutError, CPFHubError, UnprocessableEntityError

app = FastAPI()
cpfhub = AsyncCPFHub(api_key=os.environ["CPFHUB_API_KEY"])


class OnboardingRequest(BaseModel):
    cpf: str
    birth_date: str  # DD/MM/AAAA


@app.post("/api/onboarding/verify")
async def verify(req: OnboardingRequest):
    try:
        # 1.5 credits, only on success; about 1 s typical.
        r = await cpfhub.lookup_realtime(req.cpf, req.birth_date)
    except UnprocessableEntityError:
        # Birth date does not match Receita Federal records (not billed).
        raise HTTPException(status_code=422, detail="birth_date_mismatch")
    except APITimeoutError:
        # May have completed and been billed: do not retry automatically.
        raise HTTPException(status_code=504, detail="verification_timeout")
    except CPFHubError as e:
        raise HTTPException(status_code=502, detail=f"verification_failed ({e.status})")

    # Decide on situation. death_year None is NOT proof of life.
    if r.situation != "REGULAR":
        return {"approved": False, "situation": r.situation}
    return {"approved": True, "name": r.name, "situation": r.situation, "control_code": r.control_code}
