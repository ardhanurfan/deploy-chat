"""
Core event handlers for the Google Chat App deployment workflow.
"""
import asyncio
import logging
from datetime import date

import httpx

from app import cards, state
from app.integrations import bitbucket, confluence

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helper: post a new message into the thread via Google Chat REST API
# (used for async follow-up messages after returning the immediate response)
# ---------------------------------------------------------------------------

async def _post_to_thread(space_name: str, thread_name: str, payload: dict) -> None:
    """
    Post a message back into the thread using Google Chat REST API.
    Requires the GOOGLE_APPLICATION_CREDENTIALS env var pointing to a
    service account JSON key that has the 'chat.messages.create' scope.
    """
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2 import service_account
    import google.auth

    SCOPES = ["https://www.googleapis.com/auth/chat.bot"]
    credentials, _ = google.auth.default(scopes=SCOPES)
    credentials.refresh(GoogleRequest())

    thread_key = thread_name.split("/")[-1]
    url = f"https://chat.googleapis.com/v1/{space_name}/messages?messageReplyOption=REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD&threadKey={thread_key}"

    async with httpx.AsyncClient() as client:
        await client.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {credentials.token}"},
            timeout=15,
        )


# ---------------------------------------------------------------------------
# Step 1 — /deploy slash command
# ---------------------------------------------------------------------------

async def handle_deploy_command(event: dict) -> dict:
    """
    Triggered by /deploy slash command.
    Replies with the service selection Card in the current thread.
    """
    message = event.get("message", {})
    space = event.get("space", {})
    thread = message.get("thread", {})

    thread_name = thread.get("name", "")
    space_name = space.get("name", "")
    message_name = message.get("name", "")

    # Initialise a fresh session for this thread
    session = state.new_session(
        thread_name=thread_name,
        space_name=space_name,
        card_message_name=message_name,
    )
    state.set_session(session)

    return cards.service_selection_card()


# ---------------------------------------------------------------------------
# Step 2 — "Next" button clicked (CARD_CLICKED)
# ---------------------------------------------------------------------------

async def handle_next_button(event: dict) -> dict:
    """
    User selected services and clicked "Next".
    Fetches the latest release branch from Bitbucket and opens the customisation Dialog.
    """
    message = event.get("message", {})
    thread = message.get("thread", {})
    space = event.get("space", {})

    thread_name = thread.get("name", "")
    space_name = space.get("name", "")

    # Extract selected services from the form inputs
    common_event_object = event.get("commonEventObject", {})
    form_inputs = common_event_object.get("formInputs", {})
    selected = form_inputs.get("selected_services", {}).get("stringInputs", {}).get("value", [])

    if not selected:
        return {
            "actionResponse": {"type": "NEW_MESSAGE"},
            **cards.error_card(
                "Please select at least one service before clicking Next.",
                retry_function="handle_deploy_command",
            ),
        }

    session = state.get_session(thread_name)
    if not session:
        session = state.new_session(
            thread_name=thread_name,
            space_name=space_name,
            card_message_name=message.get("name", ""),
        )

    session["selected_services"] = selected

    try:
        # Fetch latest branch per service and increment individually
        branch_tasks_bb = [bitbucket.get_latest_release_branch(svc) for svc in selected]
        latest_branches = await asyncio.gather(*branch_tasks_bb, return_exceptions=True)

        # Use first successful result as the proposed branch for the dialog
        proposed = "release/v.1.1.0"
        for latest in latest_branches:
            if not isinstance(latest, Exception):
                proposed = bitbucket.increment_minor_version(latest)
                break
    except Exception as exc:
        logger.error("Bitbucket branch fetch failed: %s", exc)
        session["proposed_branch"] = "release/v.1.1.0"
        state.set_session(session)
        return {
            "actionResponse": {"type": "NEW_MESSAGE"},
            **cards.error_card(
                f"Failed to fetch latest branch from Bitbucket: {exc}",
                retry_function="handle_next_button",
            ),
        }

    session["proposed_branch"] = proposed
    state.set_session(session)

    return cards.customization_dialog(proposed, selected)


# ---------------------------------------------------------------------------
# Step 4 — Dialog submitted (DIALOG_SUBMISSION)
# ---------------------------------------------------------------------------

async def handle_dialog_submission(event: dict, background_tasks) -> dict:
    """
    User submitted the customisation dialog.
    Immediately returns a processing ACK, then in background:
      - Creates Bitbucket branches
      - Creates Confluence page
      - Creates Jira Release issue
    """
    message = event.get("message", {})
    thread = message.get("thread", {})
    space = event.get("space", {})

    thread_name = thread.get("name", "")
    space_name = space.get("name", "")

    common_event_object = event.get("commonEventObject", {})
    form_inputs = common_event_object.get("formInputs", {})
    branch_name = form_inputs.get("branch_name", {}).get("stringInputs", {}).get("value", [""])[0].strip()
    jira_keys = form_inputs.get("jira_keys", {}).get("stringInputs", {}).get("value", [""])[0].strip()

    session = state.get_session(thread_name)
    if not session:
        return {"actionResponse": {"type": "DIALOG", "dialogAction": {"actionStatus": "OK"}}}

    session["custom_branch"] = branch_name or session["proposed_branch"]
    session["jira_keys"] = jira_keys
    state.set_session(session)

    background_tasks.add_task(
        _run_release_setup,
        thread_name=thread_name,
        space_name=space_name,
    )

    # Close the dialog and notify
    return {
        "actionResponse": {
            "type": "DIALOG",
            "dialogAction": {"actionStatus": "OK"},
        }
    }


async def _run_release_setup(thread_name: str, space_name: str) -> None:
    """Background task: create branch + Confluence page + Jira ticket concurrently."""
    session = state.get_session(thread_name)
    if not session:
        return

    branch = session["custom_branch"] or session["proposed_branch"]
    services = session["selected_services"]
    jira_keys_raw = session.get("jira_keys") or ""
    today = date.today().isoformat()
    page_title = f"[{today}] Regular Deployment"

    try:
        # Fetch per-service latest branch and increment; fall back to the dialog branch
        per_service_branches: dict[str, str] = {}
        for svc in services:
            try:
                latest = await bitbucket.get_latest_release_branch(svc)
                per_service_branches[svc] = bitbucket.increment_minor_version(latest)
            except Exception:
                # Fall back to the branch the user typed in the dialog
                per_service_branches[svc] = branch
        # Run Bitbucket branch creation for all services + Confluence concurrently
        branch_tasks = [
            bitbucket.create_branch(svc, per_service_branches[svc])
            for svc in services
        ]
        # Per-service branch names dict for Confluence template
        branch_names = per_service_branches
        confluence_task = confluence.create_release_page(
            title=page_title,
            services=services,
            branch_names=branch_names,
            jira_keys=jira_keys_raw,
        )
        results = await asyncio.gather(
            *branch_tasks,
            confluence_task,
            return_exceptions=True,
        )

        # Last result is Confluence
        confluence_result = results[-1]
        if isinstance(confluence_result, Exception):
            raise confluence_result

        conf_page_id = confluence_result["id"]
        conf_url = confluence.page_url(conf_page_id)

        session["confluence_page_url"] = conf_url
        session["confluence_page_title"] = page_title
        state.set_session(session)

        # Post success card to thread
        payload = cards.success_card(
            services=services,
            branch_name=branch,
            confluence_url=conf_url,
            confluence_title=page_title,
        )
        payload["text"] = f"[{today}] Core - Regular Deployment\nDeployment doc: {conf_url}"

        await _post_to_thread(space_name, thread_name, payload)

    except Exception as exc:
        logger.error("Release setup failed for thread %s: %s", thread_name, exc)
        error_payload = {
            "actionResponse": {"type": "NEW_MESSAGE"},
            **cards.error_card(
                f"Release setup failed: {exc}",
                retry_function="handle_dialog_submission",
            ),
        }
        await _post_to_thread(space_name, thread_name, error_payload)


# ---------------------------------------------------------------------------
# Step 6 — "Deploy Staging" button clicked
# ---------------------------------------------------------------------------

async def handle_deploy_staging(event: dict, background_tasks) -> dict:
    message = event.get("message", {})
    thread = message.get("thread", {})
    space = event.get("space", {})

    thread_name = thread.get("name", "")
    space_name = space.get("name", "")

    action = event.get("action", {})
    params = {p["key"]: p["value"] for p in action.get("parameters", [])}
    service = params.get("service", "")

    background_tasks.add_task(
        _trigger_pipeline_task,
        thread_name=thread_name,
        space_name=space_name,
        service=service,
        pipeline_pattern="deploy-staging",
    )

    return {"actionResponse": {"type": "NEW_MESSAGE"}, **cards.processing_message()}


# ---------------------------------------------------------------------------
# Step 8 — "Deploy Production" button clicked → show confirmation dialog
# ---------------------------------------------------------------------------

async def handle_deploy_production(event: dict) -> dict:
    message = event.get("message", {})
    thread = message.get("thread", {})
    thread_name = thread.get("name", "")

    action = event.get("action", {})
    params = {p["key"]: p["value"] for p in action.get("parameters", [])}
    service = params.get("service", "")

    session = state.get_session(thread_name)
    branch = ""
    if session:
        branch = session.get("custom_branch") or session.get("proposed_branch", "")

    return cards.production_confirm_dialog(service, branch)


async def handle_deploy_production_confirmed(event: dict, background_tasks) -> dict:
    message = event.get("message", {})
    thread = message.get("thread", {})
    space = event.get("space", {})

    thread_name = thread.get("name", "")
    space_name = space.get("name", "")

    action = event.get("action", {})
    params = {p["key"]: p["value"] for p in action.get("parameters", [])}
    service = params.get("service", "")

    background_tasks.add_task(
        _trigger_pipeline_task,
        thread_name=thread_name,
        space_name=space_name,
        service=service,
        pipeline_pattern="deploy-production",
    )

    return {
        "actionResponse": {"type": "DIALOG", "dialogAction": {"actionStatus": "OK"}},
    }


async def _trigger_pipeline_task(
    thread_name: str,
    space_name: str,
    service: str,
    pipeline_pattern: str,
) -> None:
    """Background task: trigger a Bitbucket Pipeline and post result to thread."""
    session = state.get_session(thread_name)
    if not session:
        return

    branch = session.get("custom_branch") or session.get("proposed_branch", "main")

    try:
        result = await bitbucket.trigger_pipeline(
            repo_slug=service,
            branch=branch,
            pipeline_pattern=pipeline_pattern,
            variables=[
                {"key": "BRANCH_NAME", "value": branch},
                {"key": "SERVICE", "value": service},
            ],
        )
        pipeline_id = result.get("uuid", result.get("build_number", "unknown"))
        pipeline_link = bitbucket.pipeline_url(service, str(pipeline_id))

        emoji = "🚀" if pipeline_pattern == "deploy-staging" else "✅"
        env = "Staging" if pipeline_pattern == "deploy-staging" else "Production"
        text = f"{emoji} {env} deployment started for *{service}*. Monitor: {pipeline_link}"

        await _post_to_thread(space_name, thread_name, {"text": text})

    except Exception as exc:
        logger.error("Pipeline trigger failed (%s / %s): %s", service, pipeline_pattern, exc)
        error_payload = {
            **cards.error_card(
                f"Pipeline trigger failed for {service}: {exc}",
                retry_function=(
                    "handle_deploy_staging" if pipeline_pattern == "deploy-staging"
                    else "handle_deploy_production"
                ),
                retry_params=[{"key": "service", "value": service}],
            )
        }
        await _post_to_thread(space_name, thread_name, error_payload)
