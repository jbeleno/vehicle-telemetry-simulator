"""
WebSocket endpoint for real-time telemetry data streaming
"""
import asyncio
import json
import logging
from typing import List

from fastapi import WebSocket, WebSocketDisconnect

from app.simulator.generator import TelemetryGenerator

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages WebSocket connections and broadcasts telemetry data"""
    
    def __init__(self):
        """Initialize with empty connections list"""
        self.active_connections: List[WebSocket] = []
        self.generator = TelemetryGenerator()
        self.broadcast_task = None
    
    async def connect(self, websocket: WebSocket):
        """Accept new WebSocket connection"""
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"Nueva conexión WebSocket establecida. Total: {len(self.active_connections)}")
        
        # A task of its own, so every client's handler keeps reading its socket
        if self.broadcast_task is None or self.broadcast_task.done():
            self.broadcast_task = asyncio.create_task(self._broadcast_loop())
    
    def disconnect(self, websocket: WebSocket):
        """Remove WebSocket connection"""
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"Conexión WebSocket cerrada. Total: {len(self.active_connections)}")
        
        # Stop broadcasting if no connections
        if not self.active_connections and self.broadcast_task is not None:
            self._stop_broadcasting()
    
    async def _broadcast_loop(self):
        """Broadcast telemetry data every 5 seconds"""
        logger.info("Iniciando transmisión de datos de telemetría cada 5 segundos...")

        try:
            while self.active_connections:
                # Generate new telemetry data
                telemetry_packet = self.generator.generate_response()

                # Log packet info
                imei = telemetry_packet.get("imei", "UNKNOWN")
                timestamp = telemetry_packet.get("timestamp", "UNKNOWN")
                logger.info(f"📡 Enviando paquete - IMEI: {imei}, TS: {timestamp}")

                # Convert to JSON
                message = json.dumps(telemetry_packet, default=str)

                # Broadcast to all connected clients
                await self._broadcast(message)

                # Wait 5 seconds before next transmission
                await asyncio.sleep(5)

        except Exception as e:
            logger.error(f"Error en broadcasting: {str(e)}")
        finally:
            logger.info("Broadcasting detenido")

    def _stop_broadcasting(self):
        """Stop the broadcasting loop"""
        self.broadcast_task.cancel()
        self.broadcast_task = None
        logger.info("Solicitud de detener broadcasting")

    async def _broadcast(self, message: str):
        """Send message to all connected clients"""
        if not self.active_connections:
            return
        
        # Broadcast to all clients
        disconnected = []
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
            except Exception as e:
                logger.warning(f"Error enviando mensaje a cliente: {str(e)}")
                disconnected.append(connection)
        
        # Remove disconnected clients
        for conn in disconnected:
            self.disconnect(conn)


# Global connection manager instance
manager = ConnectionManager()


async def websocket_telemetry_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for telemetry data streaming
    
    Usage:
        Connect to: ws://localhost:8000/ws/telemetria
        Receive JSON data every 5 seconds
    """
    await manager.connect(websocket)
    
    try:
        # Keep connection alive and handle any incoming messages
        while True:
            # Wait for any message from client (keep-alive, ping, etc.)
            data = await websocket.receive_text()
            
            # Log received message (if any)
            if data:
                logger.debug(f"Mensaje recibido del cliente: {data}")
            
            # You can add custom message handling here if needed
            # For now, just keep the connection alive
            
    except WebSocketDisconnect:
        logger.info("Cliente desconectado del WebSocket")
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"Error en WebSocket: {str(e)}")
        manager.disconnect(websocket)
        await websocket.close()

