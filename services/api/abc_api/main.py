from typing import Annotated, Literal

import psycopg
from fastapi import Depends, FastAPI, Response, status
from pydantic import BaseModel

from abc_api.analysis import router as analysis_router
from abc_api.backtests import router as backtests_router
from abc_api.notifications import router as notifications_router
from abc_api.operations import router as operations_router
from abc_api.reports import router as reports_router
from abc_api.risks import router as risks_router
from abc_api.series import router

app = FastAPI(title="파산방지위원회 (Anti-Broke Committee)", version="0.1.0")


class Health(BaseModel):
    status: Literal["ok", "unavailable"]
    database: Literal["up", "down"]


def database_ready() -> bool:
    try:
        with psycopg.connect(
            connect_timeout=3, options="-c statement_timeout=2000"
        ) as conn:
            return conn.execute("SELECT 1").fetchone() == (1,)
    except psycopg.Error:
        return False


@app.get("/health", include_in_schema=False)
@app.get("/api/v1/health", responses={503: {"model": Health}})
def health(
    response: Response, ready: Annotated[bool, Depends(database_ready)]
) -> Health:
    response.headers["Cache-Control"] = "no-store"
    if ready:
        return Health(status="ok", database="up")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Health(status="unavailable", database="down")


app.include_router(router)
app.include_router(analysis_router)
app.include_router(risks_router)
app.include_router(backtests_router)
app.include_router(reports_router)
app.include_router(notifications_router)
app.include_router(operations_router)
