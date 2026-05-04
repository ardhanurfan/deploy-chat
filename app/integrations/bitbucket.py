"""
Bitbucket REST API v2 client.
Auth: HTTP Basic Auth (username + app password).
"""
import re
import httpx
from app.config import get_settings

BITBUCKET_API = "https://api.bitbucket.org/2.0"
# Both formats used in jojocoders: release/v1.X.Y.Z (no dot) and release/v.X.Y.Z (with dot)
RELEASE_BRANCH_PATTERN = re.compile(r"^release/v\.?(\d+)\.(\d+)\.(\d+)$")


def _auth() -> tuple[str, str]:
    s = get_settings()
    # Bitbucket Cloud: Basic Auth with email + Bitbucket API Token (scoped)
    # Create token at: https://bitbucket.org/account/settings/personal-access-tokens/
    return (s.atlassian_email, s.bitbucket_api_token)


async def get_latest_release_branch(repo_slug: str) -> str:
    """
    Fetch all branches for repo_slug and return the latest release branch by semver.
    Handles both release/v1.X.Y.Z (no dot) and release/v.X.Y.Z (with dot) formats.
    Falls back to 'release/v.1.0.0' if none found.
    """
    s = get_settings()
    url = f"{BITBUCKET_API}/repositories/{s.bitbucket_workspace}/{repo_slug}/refs/branches"
    release_branches: list[str] = []
    page_url: str | None = url
    params = {"q": 'name ~ "release/v"', "pagelen": 100}

    async with httpx.AsyncClient() as client:
        while page_url:
            resp = await client.get(
                page_url,
                params=params if page_url == url else None,
                auth=_auth(),
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            for b in data.get("values", []):
                if RELEASE_BRANCH_PATTERN.match(b["name"]):
                    release_branches.append(b["name"])
            page_url = data.get("next")

    if not release_branches:
        return "release/v.1.0.0"

    def version_key(branch: str):
        m = RELEASE_BRANCH_PATTERN.match(branch)
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))

    return max(release_branches, key=version_key)


def increment_minor_version(branch_name: str) -> str:
    """
    Given 'release/v.X.Y.Z' or 'release/v1.X.Y.Z', return the same format with Y+1.
    Handles v.1.9.0 -> v.1.10.0 correctly.
    Falls back to 'release/v.1.1.0' for unrecognised patterns.
    """
    m = RELEASE_BRANCH_PATTERN.match(branch_name)
    if not m:
        return "release/v.1.1.0"
    major, minor = int(m.group(1)), int(m.group(2))
    return f"release/v.{major}.{minor + 1}.0"



async def create_branch(repo_slug: str, new_branch: str, source_branch: str = "master") -> dict:
    """Create a new branch in the given repo from source_branch."""
    s = get_settings()
    url = f"{BITBUCKET_API}/repositories/{s.bitbucket_workspace}/{repo_slug}/refs/branches"
    payload = {"name": new_branch, "target": {"hash": source_branch}}

    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json=payload, auth=_auth(), timeout=15)
        resp.raise_for_status()
        return resp.json()


async def trigger_pipeline(
    repo_slug: str,
    branch: str,
    pipeline_pattern: str,
    variables: list[dict],
) -> dict:
    """
    Trigger a Bitbucket Pipeline using a custom selector.

    pipeline_pattern: e.g. 'deploy-staging' or 'deploy-production'
    variables: list of {"key": "...", "value": "..."}
    """
    s = get_settings()
    url = f"{BITBUCKET_API}/repositories/{s.bitbucket_workspace}/{repo_slug}/pipelines/"
    payload = {
        "target": {
            "ref_type": "branch",
            "type": "pipeline_ref_target",
            "ref_name": branch,
            "selector": {
                "type": "custom",
                "pattern": pipeline_pattern,
            },
        }
    }
    if variables:
        payload["variables"] = variables

    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json=payload, auth=_auth(), timeout=15)
        resp.raise_for_status()
        return resp.json()


def pipeline_url(repo_slug: str, pipeline_id: str) -> str:
    s = get_settings()
    return (
        f"https://bitbucket.org/{s.bitbucket_workspace}/{repo_slug}"
        f"/addon/pipelines/home#!/results/{pipeline_id}"
    )


def compare_branches_url(repo_slug: str, new_branch: str, old_branch: str) -> str:
    """Returns a Bitbucket compare URL between two release branches."""
    s = get_settings()
    new_enc = new_branch.replace("/", "%2F")
    old_enc = old_branch.replace("/", "%2F")
    return (
        f"https://bitbucket.org/{s.bitbucket_workspace}/{repo_slug}"
        f"/branches/compare/{new_enc}%0D{old_enc}"
    )
