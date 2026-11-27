import os
import sys
import requests
from datetime import datetime, timedelta, timezone
from config import ASSIGNEE_USER_ID, DONE_INBOX_DOCUMENT_ID

# Force unbuffered output
sys.stdout.reconfigure(line_buffering=True)

LINEAR_API_KEY = os.environ["LINEAR_API_KEY"]

LINEAR_API = "https://api.linear.app/graphql"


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


def get_week_window(now: datetime = None):
    """Return (monday_start, friday_end) as UTC datetimes for the week of `now`.

    Monday 00:00:00 to Friday 23:59:59 UTC. If run on the Friday at 23:59 (the
    scheduled time), this covers that same week's Mon->Fri.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    # Monday is weekday 0
    monday = now - timedelta(days=now.weekday())
    monday_start = monday.replace(hour=0, minute=0, second=0, microsecond=0)
    friday_end = (monday_start + timedelta(days=4)).replace(
        hour=23, minute=59, second=59, microsecond=0
    )
    return monday_start, friday_end


def format_completed_date(completed_at: str) -> str:
    """Format an ISO completedAt timestamp as 'DD MMM YYYY', e.g. '25 Nov 2026'."""
    # Linear returns ISO 8601, e.g. "2026-11-25T14:03:21.123Z"
    iso = completed_at.replace("Z", "+00:00")
    dt = datetime.fromisoformat(iso)
    return dt.strftime("%d %b %Y")


def fetch_completed_issues(monday_start: datetime, friday_end: datetime):
    """Fetch all issues assigned to me, completed within the week window.

    Server-side filter on assignee, completed state type and completedAt range.
    Pages through results and through each issue's comments.
    """
    query = """
    query CompletedThisWeek($filter: IssueFilter!, $after: String) {
      issues(filter: $filter, first: 50, after: $after) {
        pageInfo {
          hasNextPage
          endCursor
        }
        nodes {
          id
          identifier
          title
          url
          description
          completedAt
          team { name }
          project { name }
          comments(first: 100) {
            pageInfo { hasNextPage endCursor }
            nodes {
              body
              user { name displayName }
            }
          }
        }
      }
    }
    """

    issue_filter = {
        "assignee": {"id": {"eq": ASSIGNEE_USER_ID}},
        "state": {"type": {"eq": "completed"}},
        "completedAt": {
            "gte": monday_start.isoformat(),
            "lte": friday_end.isoformat(),
        },
    }

    issues = []
    after = None
    while True:
        result = linear_query(query, {"filter": issue_filter, "after": after})
        block = result.get("data", {}).get("issues", {})
        issues.extend(block.get("nodes", []))
        page = block.get("pageInfo", {})
        if page.get("hasNextPage"):
            after = page.get("endCursor")
        else:
            break

    # Fetch any remaining comment pages for issues with more than 100 comments
    for issue in issues:
        comments = issue.get("comments", {})
        page = comments.get("pageInfo", {})
        after_c = page.get("endCursor") if page.get("hasNextPage") else None
        while after_c:
            after_c = fetch_more_comments(issue, after_c)

    return issues


def fetch_more_comments(issue: dict, after: str):
    """Fetch an additional page of comments for a single issue. Returns the next
    cursor, or None when there are no more pages."""
    query = """
    query MoreComments($id: String!, $after: String!) {
      issue(id: $id) {
        comments(first: 100, after: $after) {
          pageInfo { hasNextPage endCursor }
          nodes {
            body
            user { name displayName }
          }
        }
      }
    }
    """
    result = linear_query(query, {"id": issue["id"], "after": after})
    block = result.get("data", {}).get("issue", {}).get("comments", {})
    issue["comments"]["nodes"].extend(block.get("nodes", []))
    page = block.get("pageInfo", {})
    return page.get("endCursor") if page.get("hasNextPage") else None


def comment_author(comment: dict) -> str:
    """Return the comment author's name, falling back to displayName, else ''.

    Never fail over a missing author - an empty string means output the body
    on its own.
    """
    user = comment.get("user") or {}
    return user.get("name") or user.get("displayName") or ""


def format_issue_block(issue: dict) -> str:
    """Build the raw markdown block for one issue, verbatim. No summarising.

    Nothing is ever added inside the description or comment text - no
    blockquotes, no escaping, no reformatting. Author on its own line, then the
    raw body beneath it, untouched. The --- between issues does the visual
    separation.
    """
    identifier = issue.get("identifier", "")
    title = issue.get("title", "")
    completed = format_completed_date(issue["completedAt"]) if issue.get("completedAt") else ""
    team = (issue.get("team") or {}).get("name", "")
    project = (issue.get("project") or {}).get("name", "") or "None"
    url = issue.get("url", "")
    description = issue.get("description") or "None"

    lines = []
    lines.append(f"## {identifier} — {title}")
    lines.append(f"- Completed: {completed}")
    lines.append(f"- Team: {team}")
    lines.append(f"- Project: {project}")
    lines.append(f"- Issue: {url}")
    lines.append("")
    lines.append("Description:")
    lines.append(description)
    lines.append("")
    lines.append("Comments:")

    comments = (issue.get("comments") or {}).get("nodes", [])
    if not comments:
        lines.append("None")
    else:
        for comment in comments:
            author = comment_author(comment)
            # Copy the comment body EXACTLY as returned, as raw markdown. Do not
            # strip, unwrap, escape or reformat links inside it, and do not
            # extract links into a separate list. The inline links in comment
            # bodies are the whole point of capturing comments.
            body = comment.get("body") or ""
            if author:
                lines.append(f"{author}:")
            lines.append(body)

    lines.append("")
    lines.append("---")
    return "\n".join(lines)


def get_document_content() -> str:
    """Fetch the current markdown content of the Done Inbox document."""
    query = """
    query GetDocument($id: String!) {
      document(id: $id) {
        id
        title
        content
      }
    }
    """
    result = linear_query(query, {"id": DONE_INBOX_DOCUMENT_ID})
    doc = result.get("data", {}).get("document")
    if not doc:
        raise Exception(f"Document {DONE_INBOX_DOCUMENT_ID} not found")
    return doc.get("content") or ""


def update_document_content(content: str):
    """Save new markdown content to the Done Inbox document (plain write)."""
    query = """
    mutation UpdateDocument($id: String!, $content: String!) {
      documentUpdate(id: $id, input: { content: $content }) {
        success
      }
    }
    """
    result = linear_query(
        query, {"id": DONE_INBOX_DOCUMENT_ID, "content": content}
    )
    success = result.get("data", {}).get("documentUpdate", {}).get("success")
    if not success:
        raise Exception("documentUpdate did not report success")


def run():
    """Main sweep logic - runs every Friday 23:59 UTC."""
    print("🧹 Friday Sweep running...")

    monday_start, friday_end = get_week_window()
    print(f"  Week window: {monday_start.isoformat()} → {friday_end.isoformat()}")

    issues = fetch_completed_issues(monday_start, friday_end)
    print(f"  Found {len(issues)} completed issue(s) assigned to me this week")

    if not issues:
        print("  Nothing to sweep. Done.")
        return

    # Fetch current inbox content once, for dedupe + append
    existing_content = get_document_content()

    new_blocks = []
    for issue in issues:
        identifier = issue.get("identifier", "")
        heading = f"## {identifier} —"
        if heading in existing_content:
            print(f"  Skipping {identifier} - already in inbox")
            continue
        print(f"  Appending {identifier} - {issue.get('title', '')}")
        new_blocks.append(format_issue_block(issue))

    if not new_blocks:
        print("  All matching issues already in inbox. Nothing to append.")
        return

    # Append to the end; never overwrite existing inbox content.
    separator = "\n\n" if existing_content.strip() else ""
    updated_content = existing_content + separator + "\n\n".join(new_blocks)

    update_document_content(updated_content)
    print(f"\n✅ Done! Appended {len(new_blocks)} issue(s) to the Done Inbox.")


if __name__ == "__main__":
    run()
