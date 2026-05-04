"""
Confluence REST API v1 client.
Auth: HTTP Basic Auth (email + API token).
Generates pages matching the real "Regular Deployment" template used by the Officeless team.
"""
import re
import httpx
from datetime import date
from app.config import get_settings

# ---------------------------------------------------------------------------
# Real team member account IDs (used for @mentions in approval checkboxes)
# ---------------------------------------------------------------------------
_QA_AKMAR        = "712020:ff266fd0-99d2-4f27-bcea-677d3bb4980c"
_QA_RITA         = "712020:ff266fd0-99d2-4f27-bcea-677d3bb4980c"
_QA_NURMISARI    = "712020:ff266fd0-99d2-4f27-bcea-677d3bb4980c"       # optional
_EM_OKFRIANSYAH  = "712020:ff266fd0-99d2-4f27-bcea-677d3bb4980c"
_PROD_APRINAWATI = "712020:ff266fd0-99d2-4f27-bcea-677d3bb4980c"
_PROD_RESTU      = "712020:ff266fd0-99d2-4f27-bcea-677d3bb4980c"

# _QA_AKMAR        = "5b2c6fd3d85e5b59b067520c"
# _QA_RITA         = "712020:35fb42fb-8c1e-4906-91e1-c6977583e5ac"
# _QA_NURMISARI    = "62b004dc84d73c72016618be"       # optional
# _EM_OKFRIANSYAH  = "6253b068cdc240007049d28e"
# _PROD_APRINAWATI = "60b4968448b8950069495804"
# _PROD_RESTU      = "712020:41e39d8c-a76b-4201-92a0-5cbdcdc5dfa8"

# Atlassian Cloud ID for jurnal.atlassian.net (used in Jira datasource smart links)
_CLOUD_ID  = "a3bbc8c1-dff1-447e-8d87-2faba3380518"
_JIRA_DS_ID = "d8b75300-dfda-4519-b6cd-e49abbd50401"


def _auth() -> tuple[str, str]:
    s = get_settings()
    return (s.atlassian_email, s.atlassian_api_token)


def _base() -> str:
    return get_settings().atlassian_base_url


def _mention(account_id: str) -> str:
    return f'<ac:link><ri:user ri:account-id="{account_id}"/></ac:link>'


def _task(body_html: str) -> str:
    return (
        "<ac:task>"
        "<ac:task-status>incomplete</ac:task-status>"
        f"<ac:task-body>{body_html}</ac:task-body>"
        "</ac:task>"
    )


def _status_macro(colour: str, title: str) -> str:
    return (
        f'<ac:structured-macro ac:name="status">'
        f'<ac:parameter ac:name="colour">{colour}</ac:parameter>'
        f'<ac:parameter ac:name="title">{title}</ac:parameter>'
        f'</ac:structured-macro>'
    )


def _decrement_minor(branch_name: str) -> str:
    """release/v.X.Y.Z or release/vX.Y.Z → same format with Y-1 for compare URLs."""
    m = re.match(r"^release/v\.?(\d+)\.(\d+)\.(\d+)$", branch_name)
    if not m:
        return branch_name
    major, minor = int(m.group(1)), int(m.group(2))
    has_dot = branch_name.startswith("release/v.")
    prefix = "release/v." if has_dot else "release/v"
    return f"{prefix}{major}.{max(0, minor - 1)}.0"



def _toc_macro() -> str:
    """Table of Contents macro (style=none for plain text links)."""
    return (
        '<ac:structured-macro ac:name="toc" ac:schema-version="1">'
        '<ac:parameter ac:name="style">none</ac:parameter>'
        '</ac:structured-macro>'
    )


def _jira_datasource_link(service_name: str, branch: str) -> str:
    """Generate a Confluence Jira Smart Link (datasource block) for a service+branch."""
    import json, urllib.parse
    version_str = branch.replace("release/", "", 1)  # e.g. "v.1.70.0"
    jql = f'(fixVersion = "{service_name} {version_str}")  ORDER BY key ASC'
    ds = {
        "id": _JIRA_DS_ID,
        "parameters": {
            "cloudId": _CLOUD_ID,
            "jql": jql,
        },
        "views": [{
            "type": "table",
            "properties": {
                "columns": [
                    {"key": "issuetype"},
                    {"key": "key"},
                    {"key": "summary"},
                    {"key": "assignee"},
                    {"key": "status"},
                ]
            }
        }]
    }
    ds_json = json.dumps(ds, ensure_ascii=False).replace('"', '&quot;')
    jql_url = urllib.parse.quote(jql, safe="")
    href = f"https://jurnal.atlassian.net/issues/?jql={jql_url}"
    return f'<a href="{href}" data-card-appearance="block" data-datasource="{ds_json}">{href}</a>'


def build_release_page_storage(
    services: list[str],
    branch_names: dict[str, str],   # repo_slug -> branch_name
    jira_keys: str,
    deployment_date: str,
    pic_account_id: str = "",
    pic_qa_account_id: str = "",
) -> str:
    """
    Confluence Storage Format (XHTML) matching the Officeless Regular Deployment template.
    """
    s = get_settings()
    workspace = s.bitbucket_workspace
    atlassian_base = s.atlassian_base_url

    jira_links_html = " ".join(
        f'<a href="{atlassian_base}/browse/{k.strip()}">{k.strip()}</a>'
        for k in jira_keys.split(",")
        if k.strip()
    ) if jira_keys.strip() else ""

    # ------------------------------------------------------------------
    # Per-service sections
    # ------------------------------------------------------------------
    service_sections = ""
    for repo in services:
        branch = branch_names.get(repo, "")
        prev_branch = _decrement_minor(branch)
        branch_url = f"https://bitbucket.org/{workspace}/{repo}/branch/{branch}?dest=master"
        compare_url = (
            f"https://bitbucket.org/{workspace}/{repo}/branches/compare/"
            f"{branch.replace('/', '%2F')}%0D{prev_branch.replace('/', '%2F')}"
        )
        version_match = re.match(r"^release/v\.?(.+)$", branch)
        version = version_match.group(1) if version_match else branch

        service_sections += f"""
<h3>{repo} {_status_macro("Blue", version)}</h3>
<table><tbody>
  <tr><td class="highlight-grey" data-highlight-colour="grey" style="width:220px"><strong>Release Branch</strong></td><td><a href="{branch_url}">{repo}: {branch}</a></td></tr>
  <tr><td class="highlight-grey" data-highlight-colour="grey"><strong>Changes From Last Release Branch</strong></td><td><a href="{compare_url}">{workspace}/{repo}</a></td></tr>
  <tr><td class="highlight-grey" data-highlight-colour="grey"><strong>New / Changes VAULT</strong></td><td></td></tr>
  <tr><td colspan="2" class="highlight-grey" data-highlight-colour="grey" style="text-align:center"><strong>List of Jira</strong></td></tr>
  <tr><td colspan="2">{_jira_datasource_link(repo, branch)}</td></tr>
  <tr><td colspan="2" class="highlight-grey" data-highlight-colour="grey" style="text-align:center"><strong>Additional</strong></td></tr>
  <tr><td colspan="2"></td></tr>
</tbody></table>
<hr/>
"""


    # ------------------------------------------------------------------
    # Build Deployment Steps and Rollback Steps HTML (dynamic rowspan)
    # ------------------------------------------------------------------
    pic_cell = _mention(pic_account_id) if pic_account_id else ""
    qa_pic   = _mention(pic_qa_account_id) if pic_qa_account_id else _mention(_QA_AKMAR)

    date_picker = f'<time datetime="{deployment_date}" />'

    def _cb(text: str) -> str:
        """Inline checkbox task item for use inside a table cell."""
        return (
            "<ac:task-list>"
            "<ac:task><ac:task-status>incomplete</ac:task-status>"
            f"<ac:task-body>{text}</ac:task-body></ac:task>"
            "</ac:task-list>"
        )

    n_svc = len(services)

    release_docs_link = (
        '<a href="https://docs.google.com/spreadsheets/d/'
        '1UvGtYjKblkkHyViWIX8_VD1Ja-7kPX-FQIh6d36UVig/edit?gid=0#gid=0">Release Docs</a>'
    )

    # Pre Deployment: 3 pre-check rows
    pre_check_rows = (
        f'<tr><td rowspan="3"><h3>Pre Deployment</h3></td>'
        f'<td>{_cb("Checklist testrun staging (check)")}</td><td>{qa_pic}</td><td></td></tr>\n'
        f'<tr><td>{_cb("Automation test staging")}</td><td>{qa_pic}</td><td></td></tr>\n'
        f'<tr><td>{_cb("sanity test staging")}</td><td>{qa_pic}</td><td></td></tr>\n'
    )

    # Deployment: N rows (1 per service), first row carries the rowspan label
    _deploy_cells = [
        f'<td>{_cb("Run pipeline deploy to <strong>" + r + "</strong>")}</td>'
        f'<td>{pic_cell}</td><td></td></tr>\n'
        for r in services
    ]
    deploy_rows = (
        f'<tr><td rowspan="{n_svc}"><h3>Deployment</h3></td>' + _deploy_cells[0]
        + "".join('<tr>' + c for c in _deploy_cells[1:])
    ) if n_svc > 0 else ""

    # Rollout: N rows (1 per service)
    _rollout_cells = [
        f'<td>{_cb("Run pipeline rollout to production <strong>" + r + "</strong>")}</td>'
        f'<td>{qa_pic}</td><td></td></tr>\n'
        for r in services
    ]
    rollout_rows = (
        f'<tr><td rowspan="{n_svc}"><h3>Rollout</h3></td>' + _rollout_cells[0]
        + "".join('<tr>' + c for c in _rollout_cells[1:])
    ) if n_svc > 0 else ""

    # Post Deployment: 4 fixed rows
    post_dep_rows = (
        f'<tr><td rowspan="4"><h3>Post Deployment</h3></td>'
        f'<td>{_cb("Sanity Testing production - <em>(provide test run)</em>")}</td>'
        f'<td>{qa_pic}</td><td></td></tr>\n'
        f'<tr><td>{_cb("Automation test production - <em>(provide result)</em>")}</td>'
        f'<td>{qa_pic}</td><td></td></tr>\n'
        f'<tr><td>{_cb("Update Document Release Status")}</td><td>{pic_cell}</td><td></td></tr>\n'
        f'<tr><td>{_cb("Update " + release_docs_link)}</td><td>{pic_cell}</td><td></td></tr>\n'
    )
    deployment_steps_html = (
        '<h2>Deployment Steps</h2>'
        '<table style="width:100%"><thead><tr>'
        '<th><strong>Step</strong></th><th><strong>Status</strong></th>'
        '<th><strong>PIC</strong></th><th><strong>Result</strong></th>'
        '</tr></thead><tbody>\n'
        + pre_check_rows
        + deploy_rows
        + rollout_rows
        + post_dep_rows
        + '</tbody></table>\n'
    )

    _failed_status = _status_macro("Red", "Failed")
    rollback_steps_html = (
        f'<h2>Rollback Steps</h2>'
        f'<table style="width:100%"><thead><tr>'
        f'<th><strong>Steps</strong></th><th><strong>PIC</strong></th>'
        f'<th><strong>Remarks</strong></th>'
        f'</tr></thead><tbody>\n'
        f'<tr><td>{_cb("Rollback <strong>&lt;service_name&gt;</strong> to previous version")}</td>'
        f'<td>{pic_cell}</td><td></td></tr>\n'
        f'<tr><td>{_cb(f"Update Release Status Document to {_failed_status}")}</td>'
        f'<td>{pic_cell}</td><td></td></tr>\n'
        f'</tbody></table>'
    )

    return f"""<p><strong>Status:</strong> {_status_macro("Green", "success")} {_status_macro("Red", "rollback")} {_status_macro("Yellow", "In progress")} {_status_macro("Grey", "dRAFT")}</p>

<table><tbody>
  <tr><td class="highlight-grey" data-highlight-colour="grey" style="width:220px"><strong>Deployment Date</strong></td><td>{date_picker}</td></tr>
  <tr><td class="highlight-grey" data-highlight-colour="grey"><strong>Deployment PIC</strong></td><td>{pic_cell}</td></tr>
  <tr><td class="highlight-grey" data-highlight-colour="grey"><strong>Deployment Status</strong></td><td>{_status_macro("Grey", "dRAFT")}</td></tr>
</tbody></table>

<ac:structured-macro ac:name="toc" ac:schema-version="1"><ac:parameter ac:name="style">none</ac:parameter></ac:structured-macro>

<h2>Deployment Details</h2>
{service_sections}

<h2>Approval</h2>

<p><strong>EM</strong></p>
<ac:task-list>
  {_task(_mention(_EM_OKFRIANSYAH))}
</ac:task-list>

<p><strong>QA</strong></p>
<ac:task-list>
  {_task(_mention(_QA_AKMAR))}
  {_task(_mention(_QA_RITA))}
  {_task(f'{_mention(_QA_NURMISARI)} (optional)')}
</ac:task-list>

<p><strong>Product</strong> <em>(*One of the following is required)</em></p>
<ac:task-list>
  {_task(_mention(_PROD_APRINAWATI))}
  {_task(_mention(_PROD_RESTU))}
</ac:task-list>

<hr/>

{deployment_steps_html}

{rollback_steps_html}
"""


async def create_release_page(
    title: str,
    services: list[str],
    branch_names: dict[str, str],
    jira_keys: str,
    pic_account_id: str = "",
    pic_qa_account_id: str = "",
) -> dict:
    """Create a Confluence page and return the response JSON."""
    s = get_settings()
    deployment_date = date.today().isoformat()
    storage_body = build_release_page_storage(
        services=services,
        branch_names=branch_names,
        jira_keys=jira_keys,
        deployment_date=deployment_date,
        pic_account_id=pic_account_id,
        pic_qa_account_id=pic_qa_account_id,
    )

    payload = {
        "type": "page",
        "title": title,
        "space": {"key": s.confluence_space_key},
        "ancestors": [{"id": s.confluence_parent_page_id}] if s.confluence_parent_page_id else [],
        "body": {
            "storage": {
                "value": storage_body,
                "representation": "storage",
            }
        },
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{_base()}/wiki/rest/api/content",
            json=payload,
            auth=_auth(),
            timeout=20,
        )
        if not resp.is_success:
            import logging
            logging.error("Confluence 400 body: %s", resp.text[:2000])
        resp.raise_for_status()
        return resp.json()


def page_url(page_id: str) -> str:
    return f"{_base()}/wiki/pages/{page_id}"

