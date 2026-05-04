# Google Chat App — Setup Guide

## Step 1: Create a Google Cloud Project

1. Open [https://console.cloud.google.com](https://console.cloud.google.com)
2. Click the project dropdown at the top → **New Project**
3. Enter a project name (e.g. `deploy-chat-app`) → **Create**
4. After creation, note the **Project Number** (shown on the project dashboard under "Project info")
   - This goes into `GOOGLE_CHAT_PROJECT_NUMBER` in your `.env`

---

## Step 2: Enable the Google Chat API

1. In the Cloud Console, go to **APIs & Services → Library**
2. Search for `Google Chat API` → Click it → **Enable**

---

## Step 3: Configure the Google Chat App

1. Go to **APIs & Services → Google Chat API → Configuration**
2. Fill in:
   - **App name**: `Deploy Chat`
   - **Avatar URL**: any image URL (e.g. a Google Cloud Storage public image)
   - **Description**: `Automates deployment workflows`
3. Under **Functionality**:
   - ✅ Enable **Receive 1:1 messages**
   - ✅ Enable **Join spaces and group conversations**
4. Under **Connection settings**:
   - Select **HTTP endpoint URL**
   - Enter your ngrok URL (see Step 5): `https://xxxx.ngrok-free.app/webhook`
5. Under **Slash commands** → **Add a slash command**:
   - **Command name**: `/deploy`
   - **Command ID**: `1`
   - **Description**: `Start a deployment workflow`
   - **Opens a dialog**: ☐ (leave unchecked)
6. Under **App status** → set to **LIVE** (or keep **DEVELOPMENT** for testing)
7. Click **Save**

---

## Step 4: Create a Service Account (for posting back to threads)

The backend needs to post messages _back_ to Google Chat asynchronously (e.g. after pipeline triggers). This requires a service account.

1. Go to **IAM & Admin → Service Accounts** → **Create Service Account**
2. Name: `deploy-chat-bot`
3. Click **Create and Continue** → skip role assignment → **Done**
4. Click the service account → **Keys** tab → **Add Key → Create new key → JSON**
5. Download the JSON file and save it as `service-account.json` in your project root
6. **Do NOT commit this file** — add it to `.gitignore`

---

## Step 5: Local Development with ngrok

### Install ngrok

```bash
brew install ngrok       # macOS
# or download from https://ngrok.com/download
```

### Start your Docker container

```bash
docker compose up --build
```

### Expose port 8000

```bash
ngrok http 8000
```

ngrok will show a URL like:

```
Forwarding  https://abc123.ngrok-free.app -> http://localhost:8000
```

Copy the HTTPS URL and paste it as the **HTTP endpoint URL** in Google Chat API configuration (Step 3, item 4) with `/webhook` appended:

```
https://abc123.ngrok-free.app/webhook
```

### Tip: Use a free static domain

```bash
ngrok config add-authtoken <your-token>
ngrok http --domain=your-static-name.ngrok-free.app 8000
```

This gives you the same URL every session — you only need to configure it once in Cloud Console.

---

## Step 6: Test in Chat (Development Mode — No Admin Needed)

1. In the Google Chat API configuration, under **App status**, keep it as **DEVELOPMENT**
2. Only accounts listed as testers can see the app
3. Open [https://chat.google.com](https://chat.google.com)
4. Click **Start a chat** → Search for your app name (`Deploy Chat`)
5. Open a DM with the app → type `/deploy`

### Testing in a Space

1. Open a Google Chat Space
2. Click **Add people & apps** → search for `Deploy Chat`
3. Add it to the space
4. Type `/deploy` in the space

---

## Step 7: Fill in `.env`

Copy `.env.example` to `.env` and fill in all values:

```bash
cp .env.example .env
```

```env
GOOGLE_CHAT_PROJECT_NUMBER=123456789012   # from Cloud Console dashboard

# One credential set for Confluence, Jira, AND Bitbucket
ATLASSIAN_EMAIL=your.email@company.com
ATLASSIAN_API_TOKEN=xxxx                  # https://id.atlassian.com/manage-profile/security/api-tokens

BITBUCKET_WORKSPACE=jojocoders            # Bitbucket auth uses ATLASSIAN_EMAIL + ATLASSIAN_API_TOKEN

CONFLUENCE_SPACE_KEY=Officeless
CONFLUENCE_PARENT_PAGE_ID=51162808438    # parent page ID

JIRA_PROJECT_KEY=CR
```

---

## Quick Start Summary

```bash
# 1. Install ngrok and start it
ngrok http 8000

# 2. Update the endpoint URL in Google Cloud Console to:
#    https://<your-ngrok-id>.ngrok-free.app/webhook

# 3. Start the app
cp .env.example .env   # fill in credentials
cp /path/to/service-account.json .
docker compose up --build

# 4. Test in Google Chat — type /deploy in a space or DM with the app
```

---

## Checklist to Hand Off to Company Admin (if you're not admin)

If you're not a Google Workspace admin, share this list with your IT/DevOps admin:

- [ ] Google Cloud Project ID: `deploy-chat-app` (or whichever you created)
- [ ] HTTP endpoint URL: `https://your-production-url.com/webhook`
- [ ] Slash command: `/deploy` (Command ID: 1)
- [ ] Required OAuth scope: `https://www.googleapis.com/auth/chat.bot`
- [ ] Change App status from DEVELOPMENT → LIVE in Google Chat API settings
- [ ] Approve the app for installation in company Workspaces
