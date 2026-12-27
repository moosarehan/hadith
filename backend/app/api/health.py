from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.deps import ServicesDep

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/ready")
async def ready(services: ServicesDep) -> JSONResponse:
    report = await services.readiness()
    return JSONResponse(report, 200 if report["ready"] else 503)
