"""Telephony transport endpoints (Telnyx call control + media stream WebSocket)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from telephony.bidirectional_session import BidirectionalSession
from telephony.telnyx_adapter import TelnyxCallHandler, TelnyxMediaStreamHandler, _validate_telnyx_webhook
from utils.logger import get_logger

router = APIRouter(prefix="/telephony", tags=["telephony"])
logger = get_logger(__name__)


@router.post("/telnyx/inbound")
async def telnyx_inbound_webhook(request: Request) -> JSONResponse:
    """Receive Telnyx Call Control webhooks (call.initiated, call.answered, etc.).

    Validates the Telnyx webhook signature for authenticity, then dispatches
    the event to the call handler for synchronous command responses.
    """
    body = await request.body()

    if not _validate_telnyx_webhook(dict(request.headers), body):
        logger.warning("telnyx_webhook_validation_failed")
        return JSONResponse(status_code=401, content={"error": "Invalid webhook signature"})

    try:
        payload = json.loads(body)
    except Exception:
        return JSONResponse(status_code=400, content={"error": "Invalid JSON"})

    handler: TelnyxCallHandler = request.app.state.telnyx_call_handler
    public_url = request.app.state.public_url

    try:
        commands = await handler.handle_webhook(payload, public_url)
        return JSONResponse(content=commands)
    except Exception as exc:
        logger.exception("telnyx_webhook_error", extra={"error": str(exc)})
        return JSONResponse(status_code=500, content={"error": "Internal server error"})


@router.post("/telnyx/outbound")
async def telnyx_outbound_call(request: Request) -> JSONResponse:
    """Initiate an outbound phone call via Telnyx Call Control API.

    Request body:
        {
            "destination": "+1234567890",
            "caller_id": "+1234567890"
        }
    """
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "Invalid JSON"})

    destination = body.get("destination", "")
    caller_id = body.get("caller_id", "")

    if not destination:
        return JSONResponse(status_code=400, content={"error": "destination is required"})
    if not caller_id:
        return JSONResponse(status_code=400, content={"error": "caller_id is required"})

    handler: TelnyxCallHandler = request.app.state.telnyx_call_handler

    try:
        result = await handler.start_outbound_call(destination, caller_id)
        return JSONResponse(content=result, status_code=201)
    except RuntimeError as run_err:
        logger.error("outbound_call_failed", extra={"error": str(run_err), "destination": destination})
        return JSONResponse(status_code=502, content={"error": str(run_err)})
    except Exception:
        logger.exception("outbound_call_error", extra={"destination": destination})
        return JSONResponse(status_code=500, content={"error": "Internal server error"})


@router.websocket("/telnyx/media-stream/{call_control_id}")
async def telnyx_media_stream(websocket: WebSocket, call_control_id: str) -> None:
    """Handle a Telnyx Media Stream WebSocket connection."""
    await websocket.accept()
    logger.info(
        "telnyx_media_ws_connected",
        extra={"call_control_id": call_control_id},
    )

    agent = websocket.app.state.ai_agent
    settings = websocket.app.state.settings
    call_handler: TelnyxCallHandler = websocket.app.state.telnyx_call_handler
    opposite_lang = call_handler.get_opposite_language(call_control_id)
    session = BidirectionalSession(configured_opposite=opposite_lang)
    handler = TelnyxMediaStreamHandler(
        agent=agent,
        settings=settings,
        call_control_id=call_control_id,
        session=session,
    )

    try:
        await handler.handle_websocket(websocket)
    except WebSocketDisconnect:
        logger.info(
            "telnyx_media_ws_disconnected",
            extra={"call_control_id": call_control_id},
        )
    except Exception as exc:
        logger.exception(
            "telnyx_media_ws_error",
            extra={"call_control_id": call_control_id, "error": str(exc)},
        )
    finally:
        handler.stop()
        logger.info(
            "telnyx_media_ws_closed",
            extra={"call_control_id": call_control_id},
        )
