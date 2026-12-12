import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from prometheus_fastapi_instrumentator import Instrumentator


app = FastAPI(title="Auth Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:3000"
    ).split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class UserLogin(BaseModel):
    username: str


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "auth_service"}


@app.post("/login")
def login(user: UserLogin):
    return {"message": f"Utilisateur {user.username} connecté", "token": "fake-jwt-token-us05"}


Instrumentator(
    excluded_handlers=["^/metrics$", "^/health$"],
).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
