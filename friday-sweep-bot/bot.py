import json
import os
import re
import sys
import requests
from datetime import datetime, timezone
from config import (
    DONE_INBOX_DOCUMENT_ID,
    STATE_FILENAME,
    FIRST_RUN_CUTOFF,
)

STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), STATE_FILENAME)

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


UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def resolve_document_id(value: str) -> str:
    """Resolve DONE_INBOX_DOCUMENT_ID to Linear's internal document UUID.

    DONE_INBOX_DOCUMENT_ID may be given in either of two forms:
      - Linear's full internal UUID, e.g. "63cf1740-aa8c-46ed-a43d-90dfd6d4179f"
        (used directly, exactly as before), or
      - the URL slug copied from the end of the document URL, e.g.
        "done-inbox-achievement-tracking-8fe2ef7a82a8" (the part after the last
        "/"). This is what the setup guide tells users to copy.

    Linear's `document(id:)` query only accepts the UUID, so a slug is resolved
    to the UUID here before any document query runs. The slug's final
    hyphen-delimited segment is Linear's `slugId`, which we match against.
    """
    value = (value or "").strip()
    if not value:
        raise Exception(
            "DONE_INBOX_DOCUMENT_ID is empty. Set it to the document's full ID "
            "(UUID) or the slug from the end of the document URL."
        )

    # Already a UUID: use it directly, as before.
    if UUID_RE.match(value):
        return value

    # Otherwise treat it as a slug. Tolerate a full URL being pasted by taking
    # the part after the last "/", then the slugId is its final "-" segment.
    slug = value.rstrip("/").rsplit("/", 1)[-1]
    slug_id = slug.rsplit("-", 1)[-1]

    query = """
    query Documents($after: String) {
      documents(first: 50, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { id slugId url }
      }
    }
    """
    after = None
    while True:
        result = linear_query(query, {"after": after})
        block = result.get("data", {}).get("documents", {})
        for doc in block.get("nodes", []):
            doc_slug_id = doc.get("slugId") or ""
            doc_url = doc.get("url") or ""
            if (
                doc_slug_id == slug_id
                or doc_slug_id == slug
                or doc_url.rstrip("/").endswith("/" + slug)
            ):
                print(f"  Resolved document slug '{value}' to ID {doc['id']}")
                return doc["id"]
        page = block.get("pageInfo", {})
        if page.get("hasNextPage"):
            after = page.get("endCursor")
        else:
            break

    raise Exception(
        f"Could not resolve DONE_INBOX_DOCUMENT_ID '{value}' to a Linear "
        "document. Paste the slug from the end of the document URL (the part "
        "after the last '/'), the full document URL, or the full document ID "
        "(UUID) into config.py."
    )


def parse_iso(ts: str) -> datetime:
    """Parse an ISO 8601 timestamp (accepting a trailing 'Z') to a UTC datetime."""
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def read_last_successful_run(now: datetime):
    """Return the lastSuccessfulRun cutoff, or None for no lower bound.

    Reads the committed state file; falls back to FIRST_RUN_CUTOFF when there is
    no stored timestamp yet (first run). If FIRST_RUN_CUTOFF is blank/empty on a
    first run, returns None, meaning sweep ALL completed issues with no lower
    bound on completedAt (only completedAt <= now). This captures the whole
    history by default; the run then writes last_run.json as normal, so every
    later run only picks up work completed since the previous run.
    """
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r") as f:
                state = json.load(f)
            stored = state.get("lastSuccessfulRun")
            if stored:
                print(f"  lastSuccessfulRun (from state file): {stored}")
                return parse_iso(stored)
        except (json.JSONDecodeError, OSError) as exc:
            print(f"  ⚠ Could not read state file ({exc}); using first-run cutoff")
    if FIRST_RUN_CUTOFF and FIRST_RUN_CUTOFF.strip():
        print(f"  No stored timestamp; using first-run cutoff: {FIRST_RUN_CUTOFF}")
        return parse_iso(FIRST_RUN_CUTOFF)
    print("  No stored timestamp and no first-run cutoff set; sweeping all history")
    return None


def write_last_successful_run(now: datetime):
    """Persist the lastSuccessfulRun timestamp. Called ONLY after a fully
    successful run (issues fetched and document updated without error)."""
    iso = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(STATE_PATH, "w") as f:
        json.dump({"lastSuccessfulRun": iso}, f, indent=2)
        f.write("\n")
    print(f"  Wrote lastSuccessfulRun: {iso}")


def format_completed_date(completed_at: str) -> str:
    """Format an ISO completedAt timestamp as 'DD MMM YYYY', e.g. '25 Nov 2026'."""
    # Linear returns ISO 8601, e.g. "2026-11-25T14:03:21.123Z"
    iso = completed_at.replace("Z", "+00:00")
    dt = datetime.fromisoformat(iso)
    return dt.strftime("%d %b %Y")


def fetch_viewer_id() -> str:
    """Return the authenticated user's ID, resolved from LINEAR_API_KEY.

    The API key identifies the user, so the assignee filter always matches the
    key's owner - there is nothing to configure and nothing to mismatch.
    """
    query = """
    query Viewer {
      viewer {
        id
        name
      }
    }
    """
    result = linear_query(query)
    viewer = result.get("data", {}).get("viewer")
    if not viewer or not viewer.get("id"):
        raise Exception("Could not resolve authenticated user from API key")
    print(f"  Authenticated as: {viewer.get('name', '')} ({viewer['id']})")
    return viewer["id"]


def fetch_completed_issues(assignee_user_id: str, cutoff, now: datetime):
    """Fetch all issues assigned to me, completed up to `now`.

    Server-side filter on assignee, completed state type and completedAt range.
    When `cutoff` is a datetime, only issues with completedAt > cutoff AND
    completedAt <= now are returned. When `cutoff` is None (first run with a
    blank FIRST_RUN_CUTOFF), there is no lower bound: all completed issues with
    completedAt <= now are returned. Pages through results and through each
    issue's comments.
    """
    query = """
    query CompletedSince($filter: IssueFilter!, $after: String) {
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

    completed_at_filter = {"lte": now.isoformat()}
    if cutoff is not None:
        completed_at_filter["gt"] = cutoff.isoformat()

    issue_filter = {
        "assignee": {"id": {"eq": assignee_user_id}},
        "state": {"type": {"eq": "completed"}},
        "completedAt": completed_at_filter,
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
    # Wrap the identifier in backticks so Linear keeps it as literal inline-code
    # text instead of auto-converting it into an issue embed. This keeps the
    # stored heading stable so future dedupe checks still find the ID.
    lines.append(f"## `{identifier}` — {title}")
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


def get_document_content(document_id: str) -> str:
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
    result = linear_query(query, {"id": document_id})
    doc = result.get("data", {}).get("document")
    if not doc:
        raise Exception(f"Document {document_id} not found")
    return doc.get("content") or ""


def update_document_content(document_id: str, content: str):
    """Save new markdown content to the Done Inbox document (plain write)."""
    query = """
    mutation UpdateDocument($id: String!, $content: String!) {
      documentUpdate(id: $id, input: { content: $content }) {
        success
      }
    }
    """
    result = linear_query(
        query, {"id": document_id, "content": content}
    )
    success = result.get("data", {}).get("documentUpdate", {}).get("success")
    if not success:
        raise Exception("documentUpdate did not report success")


def issue_id_present(identifier: str, content: str) -> bool:
    """True if `identifier` already appears in the document content in ANY form.

    Linear may store the ID as plain text (`AIG-65`), as an embed attribute
    (`label="AIG-65"`), or inside the issue URL (`/issue/AIG-65/`). We match on
    the identifier itself, not on a heading format. The plain-text match uses a
    word boundary so `AIG-6` can't false-match `AIG-65`.
    """
    if not identifier:
        return False
    esc = re.escape(identifier)
    patterns = [
        rf"\b{esc}\b",            # plain text, whole token
        rf'label="{esc}"',        # embed attribute
        rf"/issue/{esc}/",        # issue URL
    ]
    return any(re.search(p, content) for p in patterns)


def run():
    """Main sweep logic - runs every Friday 23:15 UTC.

    Sweeps issues completed since the last successful run. Only advances the
    stored timestamp if the whole run succeeds, so a failure retries the same
    period and nothing is silently missed.
    """
    print("🧹 Friday Sweep running...")

    now = datetime.now(timezone.utc)
    assignee_user_id = fetch_viewer_id()
    document_id = resolve_document_id(DONE_INBOX_DOCUMENT_ID)
    cutoff = read_last_successful_run(now)
    if cutoff is None:
        print(f"  Window: all completed issues up to <= {now.isoformat()}")
    else:
        print(f"  Window: completedAt > {cutoff.isoformat()} and <= {now.isoformat()}")

    issues = fetch_completed_issues(assignee_user_id, cutoff, now)
    print(f"  Found {len(issues)} completed issue(s) assigned to me in window")

    # Fetch current inbox content once, for dedupe + append
    existing_content = get_document_content(document_id)

    new_blocks = []
    seen = set()  # de-dupe within this run
    for issue in issues:
        identifier = issue.get("identifier", "")
        if identifier in seen:
            print(f"  Skipping {identifier} - duplicate within this run")
            continue
        if issue_id_present(identifier, existing_content):
            print(f"  Skipping {identifier} - already in inbox")
            continue
        seen.add(identifier)
        print(f"  Appending {identifier} - {issue.get('title', '')}")
        new_blocks.append(format_issue_block(issue))

    if new_blocks:
        # Append to the end; never overwrite existing inbox content.
        separator = "\n\n" if existing_content.strip() else ""
        updated_content = existing_content + separator + "\n\n".join(new_blocks)
        update_document_content(document_id, updated_content)
        print(f"\n✅ Appended {len(new_blocks)} issue(s) to the Done Inbox.")
    else:
        print("  Nothing new to append.")

    # Only reached if everything above succeeded (fetch + any document update
    # raise on failure). Advance the cutoff so the next run starts from here.
    write_last_successful_run(now)
    print("✅ Done!")


if __name__ == "__main__":
    run()
