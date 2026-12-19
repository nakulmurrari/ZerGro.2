import os

from fastapi import FastAPI, Query, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Literal
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

from src.integration.engine_service import EngineService, WorkflowConflict

CORS_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]
if not CORS_ORIGINS:
    CORS_ORIGINS = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]
if "https://zergro2.vercel.app" not in CORS_ORIGINS:
    CORS_ORIGINS.append("https://zergro2.vercel.app")

app = FastAPI(
    title="ZerGro Intelligence Engine",
    description="ML and multi-agent inventory optimization API",
    version="1.5.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["*"]
)


engine = EngineService()


@app.get("/")
def root():

    return {
        "application": "ZerGro Intelligence Engine",
        "status": "running",
        "mode": "simulation",
        "version": "1.5.0"
    }


@app.get("/api/engine/health")
def health():

    return {**engine.get_health(), "approval_api_enabled": True,
            "approval_manager_initialized": engine.approval_manager is not None}


@app.get("/api/engine/inventory")
def get_inventory():

    return engine.get_inventory()


@app.post("/api/engine/predict")
def predict(
    temperature: float = Query(
        default=32.0,
        ge=-10,
        le=60
    )
):

    return engine.generate_predictions(
        temperature=temperature
    )


@app.get("/api/engine/forecasts")
def forecasts():

    return engine.get_forecasts()


@app.get("/api/engine/freshness")
def freshness():

    return engine.get_freshness()


@app.get("/api/engine/risks")
def risks():

    return engine.get_risks()


@app.get("/api/engine/replenishment")
def replenishment():

    return engine.get_replenishment()


@app.get("/api/engine/purchase-orders")
def purchase_orders():
    return engine.get_purchase_orders()


@app.get("/api/engine/markdown")
def markdown():

    return engine.get_markdown()


@app.get("/api/engine/transfers")
def transfers():

    return engine.get_transfers()


@app.post("/api/engine/optimize")
def optimize():

    return engine.optimize()


@app.get("/api/engine/recommendations")
def recommendations():

    return engine.get_recommendations()


class ApprovalRequest(BaseModel):
    planner: str = Field(min_length=1, max_length=100)

class RejectionRequest(ApprovalRequest):
    reason: str = Field(min_length=1, max_length=1000)

class ModificationRequest(RejectionRequest):
    new_value: int = Field(gt=0, strict=True)

@app.exception_handler(WorkflowConflict)
async def workflow_error(request: Request, exc: WorkflowConflict):
    return JSONResponse(status_code=409, content={"success": False, "message": str(exc)})

def check_result(result):
    if not result["success"]:
        raise HTTPException(status_code=409, detail=result["message"])
    return result

@app.get("/api/engine/actions")
def actions(status: Literal["Pending", "Approved", "Rejected"] | None = None):
    return engine.get_actions(status)

@app.get("/api/engine/actions/{action_id}")
def action_details(action_id: str):
    action = engine.get_action(action_id)
    if action is None:
        raise HTTPException(status_code=404, detail="Action not found.")
    return action

@app.post("/api/engine/actions/{action_id}/approve")
def approve(action_id: str, request: ApprovalRequest):
    return check_result(engine.approve_action(action_id, request.planner))

@app.post("/api/engine/actions/{action_id}/reject")
def reject(action_id: str, request: RejectionRequest):
    return check_result(engine.reject_action(action_id, request.planner, request.reason))

@app.post("/api/engine/actions/{action_id}/modify")
def modify(action_id: str, request: ModificationRequest):
    return check_result(engine.modify_action(action_id, request.planner, request.new_value, request.reason))

@app.post("/api/engine/actions/{action_id}/execute")
def execute(action_id: str):
    return check_result(engine.execute_action(action_id))

@app.get("/api/engine/approval/summary")
def approval_summary():
    return engine.get_approval_summary()

@app.get("/api/engine/approval/audit")
def approval_audit(action_id: str | None = None):
    return engine.get_approval_audit(action_id)


@app.get("/api/engine/llm/health")
def llm_health():
    return engine.get_llm_health()

@app.post("/api/engine/actions/{action_id}/explain")
def explain_action(action_id: str, use_llm: bool = Query(default=True)):
    result = engine.explain_action(action_id, use_llm=use_llm)
    if result is None:
        raise HTTPException(status_code=404, detail="Action not found.")
    if result.get("status") == "error":
        raise HTTPException(status_code=422, detail=result.get("error", "Explanation generation failed."))
    return result

@app.post("/api/engine/explain-plan")
def explain_plan(use_llm: bool = Query(default=True), max_llm_actions: int = Query(default=3, ge=0, le=3)):
    return engine.explain_plan(use_llm=use_llm, max_llm_actions=max_llm_actions)

from src.integration import digital_twin_service as twin

@app.get('/api/engine/digital-twin/{kind}')
def digital_twin_result(kind: Literal['summary','comparison','daily','forecast-accuracy','decisions'], run_id: str = 'validated'):
    return twin.get_result(kind, run_id)

@app.post('/api/engine/digital-twin/run')
def digital_twin_run(days: int = Query(default=2, ge=1, le=14)):
    return twin.run(days)


class AdvanceDayRequest(BaseModel):
    expected_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")

@app.post("/api/engine/simulation/advance-day")
def advance_day(request: AdvanceDayRequest):
    return engine.advance_day(request.expected_date)

@app.get("/api/engine/simulation/archived-plans")
def archived_plans():
    return engine.get_archived_plans()
