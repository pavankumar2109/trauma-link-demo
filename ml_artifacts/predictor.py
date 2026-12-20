# -*- coding: utf-8 -*-
import joblib
import pandas as pd
import numpy as np
import os

# Load the serialised pipeline envelope
MODEL_PATH = os.path.join(os.path.dirname(__file__), 'freshness_model.joblib') if '__file__' in globals() else 'freshness_model.joblib'
payload = joblib.load(MODEL_PATH)
pipeline = payload['model_pipeline']
optimal_threshold = payload['optimal_threshold']

def predict_staleness_probability(payload_dict: dict) -> dict:
    """
    Predicts the probability that a hospital capability's status has changed.
    This model is built to support the deterministic freshness engine.
    """
    # Formulate input DataFrame matching the exact training schema
    input_df = pd.DataFrame([payload_dict])
    
    # Class prediction & probability generation
    prob = pipeline.predict_proba(input_df)[0][1]
    prediction = int(prob >= optimal_threshold)
    
    return {
        "predicted_probability": float(prob),
        "predicted_class": prediction,
        "applied_decision_threshold": float(optimal_threshold),
        "disclaimer": "SYNTHETIC PROTOTYPE - NOT FOR CLINICAL EVALUATION"
    }
