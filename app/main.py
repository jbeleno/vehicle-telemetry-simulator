"""
Main FastAPI application for Telemetry Simulator
"""
import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.routes import router
from app.api.stream import Broadcaster
from app.config import Settings
from app.simulator.fleet import Fleet

logger = logging.getLogger(__name__)

PANEL = Path(__file__).parent / "panel"


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    logging.basicConfig(
        level=config.LOG_LEVEL, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    fleet = Fleet(config.imeis, config.EMIT_INTERVAL, config.SEED, config.fault_rates)

    app = FastAPI(
        title="Telemetry Simulator",
        description="Servicio de simulación de telemetría vehicular en tiempo real",
        version=__version__,
        lifespan=_emit_while_running,
    )
    app.state.settings = config
    app.state.broadcaster = Broadcaster(fleet)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])
    app.include_router(router)
    app.mount("/panel", StaticFiles(directory=PANEL, html=True), name="panel")
    return app


@asynccontextmanager
async def _emit_while_running(app: FastAPI) -> AsyncIterator[None]:
    broadcaster: Broadcaster = app.state.broadcaster
    logger.info(
        "Simulando %d vehículo(s), un paquete cada %g s por vehículo, SEED=%s",
        len(broadcaster.fleet), broadcaster.fleet.interval_s, app.state.settings.SEED,
    )
    emission = app.state.emission = asyncio.create_task(broadcaster.run())
    emission.add_done_callback(_log_failure)
    yield
    emission.cancel()
    with suppress(asyncio.CancelledError):
        await emission


def _log_failure(emission: asyncio.Task[None]) -> None:
    if not emission.cancelled() and (error := emission.exception()):
        logger.error("La emisión se ha detenido", exc_info=error)


app = create_app()
