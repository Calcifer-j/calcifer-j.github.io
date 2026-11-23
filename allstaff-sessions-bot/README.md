# All Staff Weekly Bot

A simple GitHub Action that runs every Monday to manage All Staff Weekly sessions.

## What it does

**Every Monday:**
1. Ensures 6 future Thursday sessions exist in Linear
2. Updates statuses (this Thursday = In Progress, next = To Do, rest = Backlog)
3. Posts to Slack:
   - If this Thursday's session has a host → reminder with host name
   - If no host → asks for a host

## Setup

### 1. Create a Linear API key
- Go to Linear → Settings → API → Personal API keys
- Create a new key, copy it

### 2. Create a Slack webhook
- Go to https://api.slack.com/apps
- Create an app (or use existing)
- Add "Incoming Webhooks" feature
- Create a webhook for your channel
- Copy the webhook URL

### 3. Add GitHub secrets
In your repo → Settings → Secrets and variables → Actions:
- `ALL_STAFF_LINEAR_API_KEY` - your Linear API key
- `ALL_STAFF_SLACK_WEBHOOK_URL` - your Slack webhook URL

### 4. Update config
Edit `config.py`:
- `LINEAR_TEAM_ID` - your team ID
- `LINEAR_PROJECT_ID` - your All Staff Weekly project ID
- `LINEAR_VIEW_URL` - link to the project issues view
- `SLACK_CHANNEL_NAME` - for display in messages

## Manual run
You can trigger the action manually from the Actions tab in GitHub.

## Local testing
```bash
export LINEAR_API_KEY="your-key"
export SLACK_WEBHOOK_URL="your-webhook"
python bot.py
```
