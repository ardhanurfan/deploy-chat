"""
FastAPI application — Google Chat App webhook entry point.

POST /webhook
  Accepts all Google Chat events: MESSAGE, CARD_CLICKED, DIALOG_SUBMISSION
  Validates the Bearer token on every request.
  Routes to the appropriate handler based on event type and action.
"""
import logging

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.auth import verify_google_chat_token
from app.handlers.deploy import (
    handle_deploy_command,
    handle_deploy_production,
    handle_deploy_production_confirmed,
    handle_deploy_staging,
    handle_dialog_submission,
    handle_next_button,
)
from app.handlers.test_endpoints import router as test_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Deploy Chat App", version="1.0.0")
app.include_router(test_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/webhook")
async def webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    _claims: dict = Depends(verify_google_chat_token),
) -> JSONResponse:
    """
    Main entry point for all Google Chat events.
    """
    event: dict = await request.json()
    event_type: str = event.get("type", "")

    # ------------------------------------------------------------------
    # MESSAGE event — slash commands
    # ------------------------------------------------------------------
    if event_type == "MESSAGE":
        slash = event.get("message", {}).get("slashCommand", {})
        command_id = str(slash.get("commandId", ""))

        if command_id == "1":  # /deploy registered as Command ID 1
            response = await handle_deploy_command(event)
            return JSONResponse(response)

        return JSONResponse({"text": "Unknown command."})

    # ------------------------------------------------------------------
    # CARD_CLICKED event — button presses
    # ------------------------------------------------------------------
    if event_type == "CARD_CLICKED":
        action = event.get("action", {})
        function_name: str = action.get("actionMethodName") or action.get("function", "")

        handler_map = {
            "handle_next_button": lambda: handle_next_button(event),
            "handle_deploy_staging": lambda: handle_deploy_staging(event, background_tasks),
            "handle_deploy_production": lambda: handle_deploy_production(event),
            "handle_deploy_production_confirmed": lambda: handle_deploy_production_confirmed(event, background_tasks),
            "handle_dialog_cancel": lambda: JSONResponse(
                {"actionResponse": {"type": "DIALOG", "dialogAction": {"actionStatus": "OK"}}}
            ),
        }

        handler = handler_map.get(function_name)
        if handler is None:
            logger.warning("Unknown CARD_CLICKED function: %s", function_name)
            raise HTTPException(status_code=400, detail=f"Unknown action: {function_name}")

        response = await handler()
        return JSONResponse(response)

    # ------------------------------------------------------------------
    # DIALOG_SUBMISSION event
    # ------------------------------------------------------------------
    if event_type == "DIALOG_SUBMISSION":
        action = event.get("action", {})
        function_name: str = action.get("actionMethodName") or action.get("function", "")

        if function_name == "handle_dialog_submission":
            response = await handle_dialog_submission(event, background_tasks)
            return JSONResponse(response)

        if function_name == "handle_deploy_production_confirmed":
            response = await handle_deploy_production_confirmed(event, background_tasks)
            return JSONResponse(response)

        raise HTTPException(status_code=400, detail=f"Unknown dialog action: {function_name}")

    # ------------------------------------------------------------------
    # ADDED_TO_SPACE / REMOVED_FROM_SPACE — lifecycle events
    # ------------------------------------------------------------------
    if event_type == "ADDED_TO_SPACE":
        return JSONResponse({"text": "👋 Deploy Chat App ready! Use `/deploy` to start a deployment."})

    if event_type == "REMOVED_FROM_SPACE":
        return JSONResponse({})

    logger.warning("Unhandled event type: %s", event_type)
    return JSONResponse({})
