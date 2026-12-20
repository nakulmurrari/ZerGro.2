
import os
import sqlite3

import httpx
import ollama
import psycopg
from psycopg.types.json import Jsonb
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

if __package__:
    from .auth import authenticate_user, create_session, initialize_auth_database, revoke_session
else:
    from auth import authenticate_user, create_session, initialize_auth_database, revoke_session

OLLAMA_API_MODE = os.getenv("OLLAMA_API_MODE", "local").strip().lower()
if OLLAMA_API_MODE not in {"local", "cloud"}:
    raise ValueError("OLLAMA_API_MODE must be 'local' or 'cloud'.")

MODEL = os.getenv(
    "OLLAMA_MODEL",
    "gemma4:31b" if OLLAMA_API_MODE == "cloud" else "qwen3.5:4b",
)
OLLAMA_HOST = os.getenv(
    "OLLAMA_HOST",
    "https://ollama.com" if OLLAMA_API_MODE == "cloud" else "http://localhost:11434",
)
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY")
DATABASE_URL = os.getenv("DATABASE_URL")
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
for origin in ("https://zergro2.vercel.app", "http://localhost:5173"):
    if origin not in CORS_ORIGINS:
        CORS_ORIGINS.append(origin)

def create_ollama_client(
    host: str,
    api_key: str | None,
) -> ollama.Client:
    headers = (
        {"Authorization": f"Bearer {api_key}"}
        if api_key
        else None
    )
    return ollama.Client(host=host, headers=headers)


client = create_ollama_client(OLLAMA_HOST, OLLAMA_API_KEY)

app = FastAPI(title="ZERGRO AI Agents")

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# PostgreSQL Database Connection
def get_database_connection():
    if not DATABASE_URL:
        raise HTTPException(
            status_code=503,
            detail="DATABASE_URL is not configured.",
        )

    try:
        return psycopg.connect(DATABASE_URL)

    except psycopg.Error as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Unable to connect to PostgreSQL: {exc}",
        ) from exc


# Initialize Database
def initialize_database() -> None:
    with get_database_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS zergro_app_state (
                    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
                    state JSONB NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )


# Agent Request Model
class AgentRunRequest(BaseModel):
    workspace_context: str = Field(default="", max_length=12000)
    sales_data: str = Field(min_length=1)
    holiday: str
    weather: str
    price: str
    product: str = Field(min_length=1)
    printed_expiry: str
    fridge_temp_c: float = Field(ge=-40, le=50)
    storage_hours: float = Field(ge=0)
    batch_age_hours: float = Field(ge=0)
    inventory_data: str
    product_days_left: float = Field(ge=0)
    demand: str
    sale_price_per_unit: float = Field(ge=0)
    from_store: str = Field(min_length=1)
    to_store: str = Field(min_length=1)
    distance_km: float = Field(ge=0)
    destination_demand: str = Field(min_length=1)
    transfer_qty: float = Field(gt=0)
    transport_cost: float = Field(ge=0)
    benefit_per_unit: float = Field(ge=0)


# Workspace Context
def workspace_context_prompt(data: AgentRunRequest) -> str:
    if not data.workspace_context:
        return ""

    return f"\nActive dashboard context:\n{data.workspace_context}"


# Ollama Communication
def ask_llm(prompt: str) -> str:
    grounded_prompt = (
        "DATA-GROUNDING RULES (mandatory):\n"
        "Use only the values explicitly present in the supplied data or active user inputs. "
        "Do not invent products, quantities, stores, dates, historical figures, weather values, "
        "transport costs, demand, or prices. If a field is missing or unavailable, state 'Unavailable' "
        "and do not replace it with demo or estimated values. Recommendations must be derived only "
        "from the loaded inventory, orders, plans, and supplied state. Stores are S1 through S5. "
        "The Demand Planner never creates store orders; it only replies to orders or sends transfer inquiries.\n\n"
        f"{prompt}"
    )
    response = client.chat(
        model=MODEL,
        messages=[
            {
                "role": "user",
                "content": grounded_prompt,
            }
        ],
    )

    content = response.message.content.strip()

    if not content:
        raise HTTPException(
            status_code=502,
            detail=f"Ollama returned an empty response for {MODEL}.",
        )

    return content


# Forecast Agent
def forecast_agent(data: AgentRunRequest) -> str:
    return ask_llm(
        "You are ZERGRO's Forecast Agent. Estimate tomorrow's sales in kg using "
        "past sales, holiday/event, weather, and price. Give a numeric estimate and "
        "a brief reason; state uncertainty when the inputs are insufficient.\n"
        f"Past sales: {data.sales_data}\n"
        f"Holiday/event: {data.holiday}\n"
        f"Weather: {data.weather}\n"
        f"Price: {data.price}"
        f"{workspace_context_prompt(data)}"
    )


# Freshness Agent
def freshness_agent(data: AgentRunRequest) -> str:
    return ask_llm(
        "You are ZERGRO's Freshness Agent. Assess likely remaining shelf life from "
        "the provided product, printed expiry, fridge temperature, storage duration, "
        "and batch age. Give an estimated expiry and label the urgency Safe, Urgent, "
        "or Spoiled, explaining uncertainty. Do not present this estimate as a "
        "food-safety certification; advise checking the product and local guidance.\n"
        f"Product: {data.product}\n"
        f"Printed expiry: {data.printed_expiry}\n"
        f"Fridge temperature: {data.fridge_temp_c} °C\n"
        f"Stored for: {data.storage_hours} hours\n"
        f"Batch age: {data.batch_age_hours} hours"
        f"{workspace_context_prompt(data)}"
    )


# Inventory Agent
def inventory_agent(data: AgentRunRequest) -> str:
    return ask_llm(
        "You are ZERGRO's Inventory Agent. Review stock by store, product, quantity, "
        "and status. Identify surplus locations, shortage locations, and any useful "
        "batch or expiry details. Do not invent missing quantities.\n"
        f"Stock data:\n{data.inventory_data}"
        f"{workspace_context_prompt(data)}"
    )


# Markdown Agent
def markdown_agent(data: AgentRunRequest) -> str:
    return ask_llm(
        "You are ZERGRO's Markdown Agent. Recommend exactly 0%, 30%, or 50% off "
        "to sell the product before expiry. Use days left, demand, and price; "
        "typically reserve 50% for very urgent stock (about 6 hours or less) and "
        "30% for short-dated stock (about a day), but explain your choice.\n"
        f"Product: {data.product}\n"
        f"Days left: {data.product_days_left}\n"
        f"Demand: {data.demand}\n"
        f"Price per unit: Rs.{data.sale_price_per_unit}"
        f"{workspace_context_prompt(data)}"
    )


# Transfer Agent
def transfer_agent(data: AgentRunRequest) -> str:
    return ask_llm(
        "You are ZERGRO's Transfer Agent. Decide if moving the stock is worthwhile. "
        "Calculate estimated benefit as quantity × benefit per unit, then subtract "
        "transport cost. Recommend YES only when the net benefit is positive and "
        "the stock can arrive before expiry; otherwise recommend NO or state which "
        "missing input prevents a reliable decision. Show the calculation.\n"
        f"Product: {data.product}\n"
        f"From: {data.from_store}\n"
        f"To: {data.to_store}\n"
        f"Distance: {data.distance_km} km\n"
        f"Destination demand: {data.destination_demand}\n"
        f"Quantity: {data.transfer_qty}\n"
        f"Benefit per unit: Rs.{data.benefit_per_unit}\n"
        f"Transport cost: Rs.{data.transport_cost}\n"
        f"Days left: {data.product_days_left}"
        f"{workspace_context_prompt(data)}"
    )


# Boss Agent
def boss_agent(
    agent_results: dict[str, str],
    workspace_context: str = "",
) -> str:

    findings = "\n".join(
        f"{name}: {result}"
        for name, result in agent_results.items()
    )

    return ask_llm(
        "You are ZERGRO's Boss Agent. Reconcile all five specialist findings below "
        "and give exactly one primary decision: TRANSFER, DISCOUNT, DONATE, or DO "
        "NOTHING. Briefly explain the decision and cite the relevant agent findings. "
        "Treat the findings as estimates, not verified facts.\n"
        f"Active dashboard context:\n{workspace_context}\n"
        f"Specialist findings:\n{findings}"
    )


# Existing Agent Workflow
def run_agent_workflow(data: AgentRunRequest) -> dict[str, object]:

    agents = {
        "forecast": forecast_agent(data),
        "freshness": freshness_agent(data),
        "inventory": inventory_agent(data),
        "markdown": markdown_agent(data),
        "transfer": transfer_agent(data),
    }

    return {
        "agents": agents,
        "final_decision": boss_agent(
            agents,
            data.workspace_context,
        ),
    }


# Application State Model
class AppState(BaseModel):
    state: dict[str, object]


class LoginRequest(BaseModel):
    role: str = Field(min_length=1, max_length=32)
    access_code: str = Field(min_length=1, max_length=32)
    identifier: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict[str, object]:
    try:
        account = authenticate_user(
            payload.role,
            payload.access_code,
            payload.identifier,
            payload.password,
        )
        if account is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid access code, ID, or password.",
            )

        role = "planner" if account["role"] == "demand_planner" else "supermarket"
        store_id = account["store_id"]
        session_token = create_session(account["user_id"])
        return {
            "access_token": session_token,
            "token_type": "bearer",
            "user": {
                "id": account["user_id"],
                "name": account["name"],
                "email": account["identifier"],
                "organization": "ZERGRO Planning Workspace"
                if role == "planner"
                else "ZERGRO Shop Network",
                "role": role,
                "location": "Chain-wide access" if store_id is None else f"Branch {store_id}",
            },
        }
    except HTTPException:
        raise
    except (psycopg.Error, sqlite3.Error) as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is unavailable.",
        ) from exc


@app.post("/api/auth/logout")
def logout(authorization: str | None = Header(default=None)) -> dict[str, str]:
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
        if token:
            try:
                revoke_session(token)
            except (psycopg.Error, sqlite3.Error) as exc:
                raise HTTPException(
                    status_code=503,
                    detail="Authentication service is unavailable.",
                ) from exc
    return {"status": "signed_out"}


# Startup Event
@app.on_event("startup")
def on_startup() -> None:
    initialize_auth_database()
    if DATABASE_URL:
        initialize_database()


# Retrieve Application State
@app.get("/api/state")
def get_app_state() -> dict[str, object]:

    with get_database_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute(
                "SELECT state FROM zergro_app_state WHERE id = 1"
            )

            row = cursor.fetchone()

    return row[0] if row else {}


# Save Application State
@app.put("/api/state")
def save_app_state(payload: AppState) -> dict[str, object]:

    with get_database_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute(
                """
                INSERT INTO zergro_app_state (
                    id,
                    state,
                    updated_at
                )
                VALUES (1, %s, NOW())
                ON CONFLICT (id) DO UPDATE
                SET state = EXCLUDED.state,
                    updated_at = EXCLUDED.updated_at
                """,
                (Jsonb(payload.state),),
            )

    return {"status": "saved"}


# Health Check
@app.get("/api/health")
def health() -> dict[str, object]:

    try:
        installed_models = client.list().models

    except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Unable to check Ollama at {OLLAMA_HOST}: {exc}",
        ) from exc

    model_available = any(
        model.model == MODEL
        for model in installed_models
    )

    return {
        "status": "ok" if model_available else "model_missing",
        "model": MODEL,
        "model_available": model_available,
    }


# Existing Agent API
@app.post("/api/agents/run")
def run_agents(data: AgentRunRequest) -> dict[str, object]:

    try:
        return run_agent_workflow(data)

    except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Unable to get a response from Ollama using {MODEL}: {exc}",
        ) from exc
