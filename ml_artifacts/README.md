# TRAUMA-LINK ML Artifact Directory

`app.py` and `predictor.py` are retained only as development-only references for the original serialized staleness model experiment.

They are not the main TRAUMA-LINK application and skip the safety checks implemented in `services/predictor.py`, including strict capability mapping, unsupported capability fallback, feature validation, and advisory-only integration rules.

Do not deploy `ml_artifacts/app.py` or `ml_artifacts/predictor.py` as clinical, production, or emergency-response services. Use the FastAPI application in the project root, which loads and validates these artifacts through the main predictor service.
