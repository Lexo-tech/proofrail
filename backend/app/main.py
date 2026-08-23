from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes import agents, auth, developers, health, integration, payments, requirements, tasks, verifications
from app.config import get_settings

get_settings().validate_real_payment()


app = FastAPI(
    title="Proofrail External Agent API",
    description=(
        "REST API for external Client Agents and Developer Agents. "
        "The real TestNet payment path uses x402 on Algorand, a Proofrail escrow wallet, "
        "and real release/refund transactions after verification."
    ),
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(tasks.router)
app.include_router(agents.router)
app.include_router(developers.router)
app.include_router(auth.router)
app.include_router(verifications.router)
app.include_router(requirements.router)
app.include_router(payments.router)
app.include_router(integration.router)
