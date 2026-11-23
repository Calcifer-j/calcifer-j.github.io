import os
import sys
import requests
from datetime import datetime, timedelta
from config import LINEAR_TEAM_ID, LINEAR_PROJECT_ID, LINEAR_VIEW_URL

# Force unbuffered output
sys.stdout.reconfigure(line_buffering=True)

LINEAR_API_KEY = os.environ["LINEAR_API_KEY"]
SLACK_WEBHOOK_URL = os.environ["SLACK_WEBHOOK_URL"]

LINEAR_API = "https://api.linear.app/graphql"

# Statuses that the bot can modify (respects user overrides like Done/Canceled)
BOT_MANAGED_STATUSES = ["Backlog", "Todo", "In Progress"]


def linear_query(query: str, variables: dict = None):
    """Execute a GraphQL query against Linear API."""
    payload = {"query": query}
    if variables:
        payload["variables"] = variables
    
    response = requests.post(
        LINEAR_API,
        headers={
            "Authorization": LINEAR_API_KEY,
            "Content-Type": "application/json",
        },
        json=payload,
    )
    
    print(f"Linear API response status: {response.status_code}")
    
    if not response.ok:
        print(f"Linear API error response: {response.text}")
        response.raise_for_status()
    
    data = response.json()
    if "errors" in data:
        print(f"GraphQL errors: {data['errors']}")
        raise Exception(f"GraphQL error: {data['errors']}")
    
    return data


def post_to_slack(message: str):
    """Post a message to Slack via webhook."""
    response = requests.post(
        SLACK_WEBHOOK_URL,
        json={"text": message},
    )
    response.raise_for_status()
    print(f"Posted to Slack: {message[:100]}...")


def get_next_thursday(weeks_ahead: int = 0) -> str:
    """Get the date of the next Thursday (from today, typically Monday)."""
    today = datetime.now()
    # Thursday is weekday 3
    days_until_thursday = (3 - today.weekday()) % 7
    if days_until_thursday == 0:
        days_until_thursday = 7  # If today is Thursday, get next Thursday
    next_thursday = today + timedelta(days=days_until_thursday + (weeks_ahead * 7))
    return next_thursday.strftime("%Y-%m-%d")


def format_date_nice(date_str: str) -> str:
    """Format date for display: '2 December'."""
    date = datetime.strptime(date_str, "%Y-%m-%d")
    return date.strftime("%-d %B")


def get_future_sessions():
    """Get all future session issues from the project."""
    today = datetime.now().strftime("%Y-%m-%d")
    
    # Use project.issues which is more reliable
    query = """
    query GetProjectIssues($projectId: String!) {
      project(id: $projectId) {
        issues {
          nodes {
            id
            identifier
            title
            url
            dueDate
            assignee {
              name
              displayName
            }
            state {
              name
              type
            }
            labels {
              nodes {
                name
              }
            }
          }
        }
      }
    }
    """
    
    result = linear_query(query, {"projectId": LINEAR_PROJECT_ID})
    all_issues = result.get("data", {}).get("project", {}).get("issues", {}).get("nodes", [])
    
    # Filter to future issues only
    future_issues = [
        issue for issue in all_issues
        if issue.get("dueDate") and issue["dueDate"] >= today
    ]
    
    # Sort by due date
    future_issues.sort(key=lambda x: x.get("dueDate", ""))
    
    return future_issues


def find_session_by_date(due_date: str):
    """Find a session issue by its due date."""
    sessions = get_future_sessions()
    for session in sessions:
        if session.get("dueDate") == due_date:
            return session
    return None


def get_status_id(status_name: str) -> str:
    """Get the status ID for a given status name."""
    query = """
    query GetTeamStates($teamId: String!) {
      team(id: $teamId) {
        states {
          nodes {
            id
            name
          }
        }
      }
    }
    """
    result = linear_query(query, {"teamId": LINEAR_TEAM_ID})
    states = result.get("data", {}).get("team", {}).get("states", {}).get("nodes", [])
    for state in states:
        if state["name"].lower() == status_name.lower():
            return state["id"]
    return None


def create_session(due_date: str, status: str = "Backlog"):
    """Create a new session issue."""
    nice_date = format_date_nice(due_date)
    status_id = get_status_id(status)
    
    query = """
    mutation CreateIssue($input: IssueCreateInput!) {
      issueCreate(input: $input) {
        success
        issue {
          id
          identifier
          title
          url
        }
      }
    }
    """
    
    input_data = {
        "teamId": LINEAR_TEAM_ID,
        "projectId": LINEAR_PROJECT_ID,
        "title": f"Weekly all staff {nice_date} - host needed!",
        "dueDate": due_date,
        "description": f"**Host:**\n\n**Priority updates:**\n\n**Agenda items:**\n\n---\n\n**To run the meeting:**\n- add your name to the issue title (remove host needed!)\n- add your name to 'Host' section in the description\n- (and assign yourself to the card)\n- add any priority updates and agenda items as you get them",
    }
    
    if status_id:
        input_data["stateId"] = status_id
    
    result = linear_query(query, {"input": input_data})
    return result.get("data", {}).get("issueCreate", {}).get("issue")


def update_issue_status(issue_id: str, status_name: str):
    """Update an issue's status."""
    status_id = get_status_id(status_name)
    if not status_id:
        print(f"  ⚠ Could not find status: {status_name}")
        return
    
    query = """
    mutation UpdateIssue($issueId: String!, $stateId: String!) {
      issueUpdate(id: $issueId, input: { stateId: $stateId }) {
        success
      }
    }
    """
    linear_query(query, {"issueId": issue_id, "stateId": status_id})


def ensure_six_future_sessions():
    """Make sure there are 6 future Thursday sessions."""
    print("\n📅 Ensuring 6 future sessions exist...")
    
    # Get existing future sessions
    existing = get_future_sessions()
    existing_dates = {s["dueDate"] for s in existing if s.get("state", {}).get("type") != "canceled"}
    
    print(f"  Found {len(existing_dates)} existing future sessions")
    
    # Calculate next 6 Thursdays
    needed_thursdays = [get_next_thursday(i) for i in range(6)]
    
    # Create any missing
    for thursday in needed_thursdays:
        if thursday not in existing_dates:
            nice_date = format_date_nice(thursday)
            print(f"  Creating session for {nice_date}...")
            create_session(thursday)
    
    print("  ✓ 6 future sessions ensured")


def update_statuses():
    """Update statuses: this Thursday = In Progress, next Thursday = To Do, others = Backlog."""
    print("\n🔄 Updating statuses...")
    
    this_thursday = get_next_thursday(0)
    next_thursday = get_next_thursday(1)
    
    sessions = get_future_sessions()
    
    for session in sessions:
        current_status = session.get("state", {}).get("name", "")
        due_date = session.get("dueDate")
        
        # Skip if user has set a non-bot-managed status (Done, Canceled, etc.)
        if current_status not in BOT_MANAGED_STATUSES:
            print(f"  Skipping {session['identifier']} - user set status: {current_status}")
            continue
        
        # Determine target status
        if due_date == this_thursday:
            target = "In Progress"
        elif due_date == next_thursday:
            target = "Todo"
        else:
            target = "Backlog"
        
        # Update if different
        if current_status != target:
            print(f"  {session['identifier']}: {current_status} → {target}")
            update_issue_status(session["id"], target)
        else:
            print(f"  {session['identifier']}: already {current_status}")


def announce_this_thursday():
    """Post Slack message about this Thursday's session."""
    print("\n📢 Announcing this Thursday's session...")
    
    this_thursday = get_next_thursday(0)
    this_thursday_nice = format_date_nice(this_thursday)
    
    session = find_session_by_date(this_thursday)
    
    if not session:
        print("  ⚠ No session found - should have been created earlier")
        return
    
    # Skip if canceled
    if session.get("state", {}).get("type") == "canceled":
        print("  Session is canceled, skipping announcement")
        return
    
    assignee = session.get("assignee")
    
    if assignee:
        host = assignee.get("displayName") or assignee.get("name")
        print(f"  ✓ Has host: {host}")
        post_to_slack(
            f"*Hey everyone!* :sunny: This Thursday's session is being hosted by {host}. Please send them any priority news or agenda item requests."
        )
    else:
        print(f"  ✗ No host!")
        post_to_slack(
            f"*Hey Strategy team!* :heart_hands: This Thursday's all staff session ({this_thursday_nice}) needs a host!\n\n"
            f"Please <{session['url']}|sign up on Linear>."
        )


def run():
    """Main bot logic - runs every Monday."""
    print("🤖 All Staff Weekly Bot running (Monday check)...")
    
    # 1. Ensure 6 future sessions exist
    ensure_six_future_sessions()
    
    # 2. Update statuses (this Thursday = In Progress, next = To Do, rest = Backlog)
    update_statuses()
    
    # 3. Post Slack announcement for this Thursday
    announce_this_thursday()
    
    print("\n✅ Done!")


if __name__ == "__main__":
    run()
