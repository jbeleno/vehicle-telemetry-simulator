"""
HTTP and WebSocket routes
"""
from fastapi import APIRouter, Request, Response, WebSocket, status

from app import __version__
from app.api.stream import Broadcaster
from app.config import Settings

router = APIRouter()


@router.get("/")
async def root() -> dict[str, str]:
    """Service information"""
    return {
        "service": "Telemetry Simulator",
        "version": __version__,
        "description": "Servicio de simulación de telemetría vehicular",
        "websocket_endpoint": "/ws/telemetria",
        "documentation": "/docs",
        "panel": "/panel/",
    }


@router.get("/health")
async def health(request: Request, response: Response) -> dict[str, object]:
    """503 once the emission has stopped, so an orchestrator can restart the service"""
    state = request.app.state
    settings: Settings = state.settings
    emitting = not state.emission.done()
    if not emitting:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "healthy" if emitting else "unhealthy",
        "service": "Telemetry Simulator",
        "imei_config": {
            "configured_imeis": len(settings.configured_imeis),
            "allow_generate_imei": settings.ALLOW_GENERATE_IMEI,
            "imeis_preview": state.broadcaster.fleet.imeis[:3],
        },
    }


@router.get("/stats")
async def stats(request: Request) -> dict[str, object]:
    """What was really simulated, to compare with what the system under test stored"""
    broadcaster: Broadcaster = request.app.state.broadcaster
    fleet = broadcaster.fleet
    return {
        "vehicles": len(fleet),
        "interval_s": fleet.interval_s,
        "seed": request.app.state.settings.SEED,
        "target_packets_per_s": round(1 / fleet.spacing_s, 2),
        "packets": {
            "generated": fleet.generated,
            "published": broadcaster.published,
            "behind_schedule": broadcaster.behind,
            "in_transit": fleet.faults.in_transit,
            **fleet.faults.counts,
        },
        "clients": {
            "connected": len(broadcaster.clients),
            "dropped_for_slowness": broadcaster.slow_clients,
        },
    }


@router.websocket("/ws/telemetria")
async def telemetry(websocket: WebSocket) -> None:
    broadcaster: Broadcaster = websocket.app.state.broadcaster
    await broadcaster.serve(websocket)
