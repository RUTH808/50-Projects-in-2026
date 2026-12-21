"""FastAPI application. Admin writes require an API key; evaluation reads are public."""
import os
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from .core import Store, Conflict, Invalid, Missing, decision

class FlagInput(BaseModel):
    enabled: bool = True
    percentage: int = Field(ge=0, le=100)
    countries: list[str] = Field(default_factory=list)
    denied_users: list[str] = Field(default_factory=list)
    expected_version: int | None = None

class Subject(BaseModel):
    user: str = Field(min_length=1, max_length=256)
    country: str | None = None

class Rollback(BaseModel):
    target_version: int = Field(ge=1)
    expected_version: int = Field(ge=1)

def create_app(db_path="data/flags.db", admin_token=None):
    token = admin_token if admin_token is not None else os.getenv("ROLLOUTLAB_ADMIN_TOKEN")
    if not token: raise RuntimeError("Set ROLLOUTLAB_ADMIN_TOKEN before starting the API")
    store=Store(db_path)
    app=FastAPI(title="RolloutLab", version="1.0")
    app.state.store=store

    def admin(x_admin_token: str | None = Header(default=None)):
        if x_admin_token != token: raise HTTPException(status_code=401, detail="admin token required")

    def invoke(fn, *args, **kwargs):
        try:return fn(*args, **kwargs)
        except Conflict as exc: raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Missing as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Invalid as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/health")
    def health():return {"status":"ok"}

    @app.post("/flags/{key}", dependencies=[Depends(admin)])
    def create(key: str, spec: FlagInput):
        if spec.expected_version is not None:raise HTTPException(422,"create requires no expected_version")
        try:store.get(key)
        except Missing:pass
        else:raise HTTPException(409,"flag already exists")
        return invoke(store.put,key,enabled=spec.enabled,percentage=spec.percentage,
                      countries=spec.countries,denied_users=spec.denied_users).public()

    @app.put("/flags/{key}", dependencies=[Depends(admin)])
    def update(key: str, spec: FlagInput):
        if spec.expected_version is None:raise HTTPException(422,"expected_version required")
        return invoke(store.put,key,enabled=spec.enabled,percentage=spec.percentage,
                      countries=spec.countries,denied_users=spec.denied_users,
                      expected_version=spec.expected_version).public()

    @app.post("/flags/{key}/rollback", dependencies=[Depends(admin)])
    def rollback(key: str, spec: Rollback):
        return invoke(store.rollback,key,spec.target_version,spec.expected_version).public()

    @app.get("/flags/{key}", dependencies=[Depends(admin)])
    def get(key: str):return invoke(store.get,key).public()

    @app.get("/flags/{key}/history", dependencies=[Depends(admin)])
    def history(key: str):return store.history(key)

    @app.get("/flags/{key}/exposures", dependencies=[Depends(admin)])
    def exposures(key: str):return store.exposure_count(key)

    @app.post("/evaluate/{key}")
    def evaluate(key: str, subject: Subject):
        return invoke(lambda:decision(store.get(key),subject.user,subject.country))

    @app.post("/expose/{key}")
    def expose(key: str, subject: Subject):
        return invoke(store.exposure,key,subject.user,subject.country)

    return app

# CLI entry point: uvicorn rolloutlab.api:app
app=create_app() if os.getenv("ROLLOUTLAB_ADMIN_TOKEN") else None
