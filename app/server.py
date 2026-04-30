"""
app/server.py

Future FastAPI server stub. Not wired in MVP.

When ready, run with:
    uvicorn app.server:app --reload

The single POST /run endpoint accepts a question and optional config overrides,
runs the MAGI orchestrator, and returns the full MAGIResult as JSON.
"""

from __future__ import annotations

# Stub — uncomment and implement when attaching a frontend UI.

# from fastapi import FastAPI, HTTPException
# from pydantic import BaseModel
# from dotenv import load_dotenv
#
# from magi.config_loader import load_config
# from magi.core.orchestrator import MAGIOrchestrator
# from magi.providers.openrouter import OpenRouterProvider
#
# load_dotenv()
#
# app = FastAPI(title="MAGI API", version="0.1.0")
#
#
# class RunRequest(BaseModel):
#     question: str
#     mode: str | None = None          # "vote" | "judge"
#     config_dir: str | None = None
#
#
# @app.post("/run")
# def run_magi(req: RunRequest):
#     try:
#         config = load_config(req.config_dir)
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=f"Config error: {exc}")
#
#     if req.mode:
#         config.decision_mode = req.mode
#         if req.mode == "judge":
#             config.judge.enabled = True
#
#     try:
#         provider = OpenRouterProvider.from_env()
#         orchestrator = MAGIOrchestrator(config, provider)
#         result = orchestrator.run(req.question)
#         provider.close()
#     except Exception as exc:
#         raise HTTPException(status_code=500, detail=str(exc))
#
#     return result.model_dump()
