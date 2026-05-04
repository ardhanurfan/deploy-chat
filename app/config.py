import os
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # Google Chat
    google_chat_project_number: str = os.getenv("GOOGLE_CHAT_PROJECT_NUMBER", "")

    # Atlassian — one email + API token shared by Confluence, Jira AND Bitbucket
    atlassian_base_url: str = os.getenv("ATLASSIAN_BASE_URL", "https://jurnal.atlassian.net")
    atlassian_email: str = os.getenv("ATLASSIAN_EMAIL", "")
    atlassian_api_token: str = os.getenv("ATLASSIAN_API_TOKEN", "")

    # Bitbucket — uses atlassian_email as username, but requires its own API Token
    # Create at: https://bitbucket.org/account/settings/personal-access-tokens/
    bitbucket_workspace: str = os.getenv("BITBUCKET_WORKSPACE", "jojocoders")
    bitbucket_api_token: str = os.getenv("BITBUCKET_API_TOKEN", "")

    # Confluence
    confluence_space_key: str = os.getenv("CONFLUENCE_SPACE_KEY", "Officeless")
    confluence_parent_page_id: str = os.getenv("CONFLUENCE_PARENT_PAGE_ID", "")

    # Jira
    jira_project_key: str = os.getenv("JIRA_PROJECT_KEY", "CR")


@lru_cache
def get_settings() -> Settings:
    return Settings()
