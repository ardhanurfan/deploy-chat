"""
Jira REST API v3 client.
Auth: HTTP Basic Auth (username + API token).
"""
import httpx
from app.config import get_settings


def _auth() -> tuple[str, str]:
    s = get_settings()
    return (s.atlassian_email, s.atlassian_api_token)


def _base() -> str:
    return get_settings().atlassian_base_url


async def create_release_issue(
    summary: str,
    branch_name: str,
    confluence_page_url: str,
) -> dict:
    """
    Create a Jira issue of type 'Release' (or 'Task' as fallback) in the
    configured project, linked to the Confluence deployment doc.
    """
    s = get_settings()
    payload = {
        "fields": {
            "project": {"key": s.jira_project_key},
            "summary": summary,
            "issuetype": {"name": "Task"},
            "description": {
                "version": 1,
                "type": "doc",
                "content": [
                    {
                        "type": "paragraph",
                        "content": [
                            {
                                "type": "text",
                                "text": f"Branch: {branch_name}\nDeployment Doc: {confluence_page_url}",
                            }
                        ],
                    }
                ],
            },
        }
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{_base()}/rest/api/3/issue",
            json=payload,
            auth=_auth(),
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json()


def issue_url(issue_key: str) -> str:
    return f"{_base()}/browse/{issue_key}"
