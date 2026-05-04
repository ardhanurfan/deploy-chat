"""
Test endpoints — bypass Google Chat auth for local development.

These endpoints replicate the deployment workflow so you can test Bitbucket
and Confluence integration directly via curl / Postman WITHOUT needing the
full Google Cloud Console + Chat App setup.

WARNING: These endpoints are for local development only.
         Disable them (or restrict by IP) before deploying to production.
"""
import asyncio
import logging
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import state
from app.integrations import bitbucket, confluence

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/test", tags=["test"])


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class TestDeployRequest(BaseModel):
    services: list[str]
    branch: str = ""          # leave empty to auto-detect from Bitbucket
    pic_account_id: str = ""  # Engineer PIC (Atlassian account ID)
    pic_qa_account_id: str = ""  # QA PIC (Atlassian account ID); defaults to Akmar
    thread_id: str = "test-thread-001"   # used as session key


class TestDeployResponse(BaseModel):
    thread_id: str
    branch: str
    services: list[str]
    confluence_url: str
    confluence_title: str
    bitbucket_results: list[dict]


class TestPipelineRequest(BaseModel):
    thread_id: str = "test-thread-001"
    branch: str
    service: str
    pipeline_pattern: str # e.g. 'deploy-staging' or 'deploy-production'


class TestPipelineResponse(BaseModel):
    service: str
    pipeline_pattern: str
    pipeline_url: str


# ---------------------------------------------------------------------------
# POST /test/deploy — create branches + Confluence page
# ---------------------------------------------------------------------------

@router.post("/deploy", response_model=TestDeployResponse)
async def test_deploy(req: TestDeployRequest):
    """
    Runs the full release setup:
    1. Auto-detect latest Bitbucket release branch (if branch not provided)
    2. Increment minor version → new branch name
    3. Create that branch in each requested service repo
    4. Create Confluence deployment doc page

    curl example:
        curl -X POST http://localhost:8000/test/deploy \\
             -H "Content-Type: application/json" \\
             -d '{"services": ["mekari-builder-dashboard", "nocode-rpc"]}'
    """
    services = req.services
    if not services:
        raise HTTPException(status_code=400, detail="'services' list must not be empty")

    # --- Determine branch per service ---
    if req.branch:
        # Use explicit branch for all services if provided
        branch_names = {svc: req.branch for svc in services}
    else:
        # Auto-detect latest branch per service and increment individually
        branch_names = {}
        for svc in services:
            try:
                latest = await bitbucket.get_latest_release_branch(svc)
                branch_names[svc] = bitbucket.increment_minor_version(latest)
            except Exception as exc:
                raise HTTPException(
                    status_code=502,
                    detail=f"Failed to auto-detect branch for {svc}: {exc}",
                )

    # For display — use the first service's branch as the "primary" branch
    primary_branch = branch_names[services[0]] if branch_names else req.branch or "unknown"

    today = date.today().isoformat()
    page_title = f"[{today}] Regular Deployment"

    # --- Run Bitbucket branch creation + Confluence concurrently ---
    branch_tasks = [bitbucket.create_branch(svc, branch_names[svc]) for svc in services]
    confluence_task = confluence.create_release_page(
        title=page_title,
        services=services,
        branch_names=branch_names,
        jira_keys="",
        pic_account_id=req.pic_account_id,
        pic_qa_account_id=req.pic_qa_account_id,
    )

    results = await asyncio.gather(*branch_tasks, confluence_task, return_exceptions=True)

    # Collect branch creation results (all but the last one which is Confluence)
    bitbucket_results = []
    for svc, result in zip(services, results[:-1]):
        if isinstance(result, Exception):
            bitbucket_results.append({"service": svc, "error": str(result)})
        else:
            bitbucket_results.append({"service": svc, "branch": branch_names[svc], "status": "created"})

    confluence_result = results[-1]
    if isinstance(confluence_result, Exception):
        raise HTTPException(
            status_code=502,
            detail=f"Confluence page creation failed: {confluence_result}",
        )

    conf_url = confluence.page_url(confluence_result["id"])

    # Persist session so /test/pipeline can reuse it
    session = state.new_session(
        thread_name=req.thread_id,
        space_name="spaces/test",
        card_message_name="messages/test-card",
    )
    session["selected_services"] = services
    session["proposed_branch"] = primary_branch
    session["custom_branch"] = primary_branch
    session["confluence_page_url"] = conf_url
    session["confluence_page_title"] = page_title
    state.set_session(session)

    return TestDeployResponse(
        thread_id=req.thread_id,
        branch=primary_branch,
        services=services,
        confluence_url=conf_url,
        confluence_title=page_title,
        bitbucket_results=bitbucket_results,
    )


# ---------------------------------------------------------------------------
# POST /test/pipeline — trigger a pipeline for a service
# ---------------------------------------------------------------------------

@router.post("/pipeline", response_model=TestPipelineResponse)
async def test_pipeline(req: TestPipelineRequest):
    """
    Triggers a Bitbucket pipeline for one service using the branch specified
    in the request.

    curl example (staging):
        curl -X POST http://localhost:8000/test/pipeline \\
             -H "Content-Type: application/json" \\
             -d '{"service": "mekari-builder-dashboard", "pipeline_pattern": "deploy-staging", "branch": "your-branch-name"}'

    curl example (production):
        curl -X POST http://localhost:8000/test/pipeline \\
             -H "Content-Type: application/json" \\
             -d '{"service": "mekari-builder-dashboard", "pipeline_pattern": "deploy-production", "branch": "your-branch-name"}'
    """

    try:
        pipeline_id = await bitbucket.trigger_pipeline(
            repo_slug=req.service,
            branch=req.branch,
            pipeline_pattern=req.pipeline_pattern,
            variables={},
        )
        pipeline_link = bitbucket.pipeline_url(req.service, pipeline_id)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Pipeline trigger failed for {req.service}: {exc}",
        )

    return TestPipelineResponse(
        service=req.service,
        pipeline_pattern=req.pipeline_pattern,
        pipeline_url=pipeline_link,
    )
