from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from predictor import predict_staleness_probability

app = FastAPI(
    title="TRAUMA-LINK Staleness Prediction Service",
    description="Estimates probability of hospital capability status change (Prototype Model)",
    version="1.0.0"
)

class CapabilityUpdatePayload(BaseModel):
    capability_type: str = Field(..., description="Type of hospital resource (e.g., ICU_Bed, CT_Scanner)")
    hour_of_day: int = Field(..., ge=0, le=23, description="Hour of day (0-23)")
    day_of_week: int = Field(..., ge=0, le=6, description="Day of week (0-6)")
    minutes_since_update: int = Field(..., ge=0, description="Minutes elapsed since status check")
    previous_status_changes: int = Field(..., ge=0, description="Count of historical changes in the sequence")
    historical_checkin_frequency: float = Field(..., gt=0.0, description="Average historical updates per day")
    previous_status: str = Field(..., description="Previous reported state (e.g., Available, Full)")

@app.post("/predict")
def get_staleness_estimation(payload: CapabilityUpdatePayload):
    try:
        input_dict = payload.model_dump()
        result = predict_staleness_probability(input_dict)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Prediction failed: {str(e)}")
