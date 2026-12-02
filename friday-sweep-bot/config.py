# Friday Sweep config (non-secret IDs only)
# The Linear API key is NOT stored here - it comes from the LINEAR_API_KEY
# environment variable (a GitHub Actions secret).

# Only issues assigned to the authenticated user (the owner of LINEAR_API_KEY)
# are swept. The bot resolves that user from the API key on each run via the
# Linear `viewer` query, so there is no user ID to configure here.

# The "Done Inbox (achievement tracking)" document to append to.
# Parented to the "Performance 2026 to 2027" project.
# This may be EITHER:
#   - the document's full internal ID (UUID), e.g.
#     "63cf1740-aa8c-46ed-a43d-90dfd6d4179f", or
#   - the slug at the end of the document URL, e.g.
#     "done-inbox-achievement-tracking-8fe2ef7a82a8" (the part after the last
#     "/"). A full document URL also works.
# A slug is resolved to the UUID automatically at run time.
DONE_INBOX_DOCUMENT_ID = "63cf1740-aa8c-46ed-a43d-90dfd6d4179f"

# Name of the committed state file holding the lastSuccessfulRun timestamp.
# Stored next to bot.py and updated (and committed) only after a successful run.
STATE_FILENAME = "last_run.json"

# First-run cutoff: if there is no stored timestamp yet, sweep issues completed
# after this instant. Only used until the first successful run writes state.
FIRST_RUN_CUTOFF = "2026-11-23T00:00:00Z"
