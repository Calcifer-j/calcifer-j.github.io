# Friday Sweep config (non-secret IDs only)
# The Linear API key is NOT stored here - it comes from the LINEAR_API_KEY
# environment variable (a GitHub Actions secret).

# Jenny Bradley's Linear user ID - only issues assigned to this user are swept.
ASSIGNEE_USER_ID = "90190f3e-ed02-4557-a2fd-34e471573470"

# The "Done Inbox (achievement tracking)" document to append to.
# Parented to the "Performance 2026 to 2027" project.
DONE_INBOX_DOCUMENT_ID = "63cf1740-aa8c-46ed-a43d-90dfd6d4179f"

# Name of the committed state file holding the lastSuccessfulRun timestamp.
# Stored next to bot.py and updated (and committed) only after a successful run.
STATE_FILENAME = "last_run.json"

# First-run cutoff: if there is no stored timestamp yet, sweep issues completed
# after this instant. Only used until the first successful run writes state.
FIRST_RUN_CUTOFF = "2026-11-23T00:00:00Z"
