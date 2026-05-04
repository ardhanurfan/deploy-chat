"""
Google Chat Card v2 builders.
All functions return plain Python dicts that can be serialised to JSON.
"""
from datetime import date

# ---------------------------------------------------------------------------
# Step 1 — Service selection card (reply to /deploy)
# ---------------------------------------------------------------------------

AVAILABLE_SERVICES = [
    {"label": "mekari-builder-dashboard", "value": "mekari-builder-dashboard"},
    {"label": "nocode-rpc", "value": "nocode-rpc"},
    {"label": "mekari-apps-dashboard", "value": "mekari-apps-dashboard"},
    {"label": "apps-dashboard", "value": "apps-dashboard"},
    {"label": "studio-dashboard", "value": "studio-dashboard"},
    {"label": "tools-dashboard", "value": "tools-dashboard"},
    {"label": "company-settings", "value": "company-settings"},
]


def service_selection_card() -> dict:
    return {
        "cardsV2": [
            {
                "cardId": "deploy_select",
                "card": {
                    "header": {
                        "title": "🚀 Deploy Release",
                        "subtitle": f"Date: {date.today().isoformat()}",
                    },
                    "sections": [
                        {
                            "header": "Select services to deploy",
                            "widgets": [
                                {
                                    "selectionInput": {
                                        "name": "selected_services",
                                        "label": "Services",
                                        "type": "CHECK_BOX",
                                        "items": AVAILABLE_SERVICES,
                                    }
                                },
                                {
                                    "buttonList": {
                                        "buttons": [
                                            {
                                                "text": "Next →",
                                                "onClick": {
                                                    "action": {
                                                        "function": "handle_next_button",
                                                    }
                                                },
                                            }
                                        ]
                                    }
                                },
                            ],
                        }
                    ],
                },
            }
        ]
    }


# ---------------------------------------------------------------------------
# Step 3 — Customisation dialog (branch name + Jira keys)
# ---------------------------------------------------------------------------

def customization_dialog(proposed_branch: str, services: list[str]) -> dict:
    services_preview = ", ".join(services) if services else "—"
    return {
        "actionResponse": {
            "type": "DIALOG",
            "dialogAction": {
                "dialog": {
                    "body": {
                        "sections": [
                            {
                                "header": "Release Customisation",
                                "widgets": [
                                    {
                                        "textInput": {
                                            "name": "branch_name",
                                            "label": "Release Branch",
                                            "hintText": "e.g. release/v1.2.0",
                                            "value": proposed_branch,
                                        }
                                    },
                                    {
                                        "textInput": {
                                            "name": "jira_keys",
                                            "label": "Jira Ticket Keys (comma-separated)",
                                            "hintText": "e.g. CR-123, CR-124",
                                            "value": "",
                                        }
                                    },
                                    {
                                        "textParagraph": {
                                            "text": f"<b>Services:</b> {services_preview}"
                                        }
                                    },
                                    {
                                        "textParagraph": {
                                            "text": (
                                                "Clicking <b>Create Release Setup</b> will:\n"
                                                "• Create the release branch on Bitbucket\n"
                                                "• Generate a Confluence deployment doc\n"
                                                "• Create a Jira Release ticket"
                                            )
                                        }
                                    },
                                ],
                            }
                        ],
                        "fixedFooter": {
                            "primaryButton": {
                                "text": "Create Release Setup",
                                "onClick": {
                                    "action": {
                                        "function": "handle_dialog_submission",
                                    }
                                },
                            },
                            "secondaryButton": {
                                "text": "Cancel",
                                "onClick": {"action": {"function": "handle_dialog_cancel"}},
                            },
                        },
                    }
                }
            },
        }
    }


# ---------------------------------------------------------------------------
# Step 5 — Success card after branch/doc/ticket creation
# ---------------------------------------------------------------------------

def success_card(
    services: list[str],
    branch_name: str,
    confluence_url: str,
    confluence_title: str,
) -> dict:
    deploy_buttons = [
        {
            "text": f"🚀 Deploy Staging — {svc}",
            "onClick": {
                "action": {
                    "function": "handle_deploy_staging",
                    "parameters": [{"key": "service", "value": svc}],
                }
            },
        }
        for svc in services
    ]

    return {
        "cardsV2": [
            {
                "cardId": "deploy_success",
                "card": {
                    "header": {"title": "✅ Release Setup Complete"},
                    "sections": [
                        {
                            "widgets": [
                                {
                                    "decoratedText": {
                                        "topLabel": "Branch",
                                        "text": branch_name,
                                        "startIcon": {"knownIcon": "BOOKMARK"},
                                    }
                                },
                                {
                                    "decoratedText": {
                                        "topLabel": "Confluence Doc",
                                        "text": f'<a href="{confluence_url}">{confluence_title}</a>',
                                        "startIcon": {"knownIcon": "DESCRIPTION"},
                                    }
                                },
                            ]
                        },
                        {
                            "header": "Deploy Actions",
                            "widgets": [{"buttonList": {"buttons": deploy_buttons}}],
                        },
                    ],
                },
            }
        ]
    }


# ---------------------------------------------------------------------------
# Step 8 — Production confirmation dialog
# ---------------------------------------------------------------------------

def production_confirm_dialog(service: str, branch_name: str) -> dict:
    return {
        "actionResponse": {
            "type": "DIALOG",
            "dialogAction": {
                "dialog": {
                    "body": {
                        "sections": [
                            {
                                "header": "⚠️ Confirm Production Deployment",
                                "widgets": [
                                    {
                                        "textParagraph": {
                                            "text": (
                                                f"You are about to deploy <b>{service}</b> "
                                                f"branch <b>{branch_name}</b> to <b>PRODUCTION</b>.\n\n"
                                                "Make sure staging has been verified."
                                            )
                                        }
                                    }
                                ],
                            }
                        ],
                        "fixedFooter": {
                            "primaryButton": {
                                "text": "✅ Confirm Deploy Production",
                                "onClick": {
                                    "action": {
                                        "function": "handle_deploy_production_confirmed",
                                        "parameters": [{"key": "service", "value": service}],
                                    }
                                },
                            },
                            "secondaryButton": {
                                "text": "Cancel",
                                "onClick": {"action": {"function": "handle_dialog_cancel"}},
                            },
                        },
                    }
                }
            },
        }
    }


# ---------------------------------------------------------------------------
# Utility cards
# ---------------------------------------------------------------------------

def processing_message() -> dict:
    return {"text": "⏳ Processing... please wait."}


def error_card(message: str, retry_function: str, retry_params: list[dict] | None = None) -> dict:
    return {
        "cardsV2": [
            {
                "cardId": "error_card",
                "card": {
                    "header": {"title": "❌ Error"},
                    "sections": [
                        {
                            "widgets": [
                                {"textParagraph": {"text": message}},
                                {
                                    "buttonList": {
                                        "buttons": [
                                            {
                                                "text": "🔄 Retry",
                                                "onClick": {
                                                    "action": {
                                                        "function": retry_function,
                                                        "parameters": retry_params or [],
                                                    }
                                                },
                                            }
                                        ]
                                    }
                                },
                            ]
                        }
                    ],
                },
            }
        ]
    }
