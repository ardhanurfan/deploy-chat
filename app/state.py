from typing import TypedDict, Optional
from datetime import datetime


class ServiceDeployState(TypedDict):
    """Per-service deployment state."""
    repo_slug: str
    branch_name: str
    staging_pipeline_id: Optional[str]
    staging_pipeline_url: Optional[str]
    production_pipeline_id: Optional[str]
    production_pipeline_url: Optional[str]
    staging_deployed: bool
    production_deployed: bool


class DeploymentSession(TypedDict):
    """Full in-memory deployment session, keyed by thread_name."""
    thread_name: str          # e.g. spaces/SPACE_ID/threads/THREAD_ID
    space_name: str           # e.g. spaces/SPACE_ID
    card_message_name: str    # name of the original card message (for UPDATE_MESSAGE)
    selected_services: list[str]          # repo slugs selected by the user
    proposed_branch: str      # e.g. release/v1.2.0
    custom_branch: Optional[str]          # user-overridden branch name from Dialog
    jira_keys: Optional[str]              # comma-separated keys e.g. "CR-123,CR-124"
    confluence_page_url: Optional[str]
    confluence_page_title: Optional[str]
    services: dict[str, ServiceDeployState]  # key = repo_slug
    created_at: str           # ISO timestamp


def new_session(
    thread_name: str,
    space_name: str,
    card_message_name: str,
) -> DeploymentSession:
    return DeploymentSession(
        thread_name=thread_name,
        space_name=space_name,
        card_message_name=card_message_name,
        selected_services=[],
        proposed_branch="",
        custom_branch=None,
        jira_keys=None,
        confluence_page_url=None,
        confluence_page_title=None,
        services={},
        created_at=datetime.utcnow().isoformat(),
    )


# In-memory store: thread_name -> DeploymentSession
SESSION_STORE: dict[str, DeploymentSession] = {}


def get_session(thread_name: str) -> Optional[DeploymentSession]:
    return SESSION_STORE.get(thread_name)


def set_session(session: DeploymentSession) -> None:
    SESSION_STORE[session["thread_name"]] = session


def delete_session(thread_name: str) -> None:
    SESSION_STORE.pop(thread_name, None)
