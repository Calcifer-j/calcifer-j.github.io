# Friday Sweep

A simple GitHub Action that runs every Friday at 23:59 UTC. It copies the issues
I completed that week into the Linear "Done Inbox (achievement tracking)"
document, verbatim with their comments. The intelligent review happens later, by
hand, in a review chat.

**No AI.** It does no summarising, scoring or mapping, and it does NOT use
Linear's own AI (no Loops, no Agent) — it consumes zero Linear AI credits. It's a
plain, dumb copy using the Linear GraphQL API.

## What it does

**Every Friday 23:59 UTC:**
1. Finds all issues where assignee = me, status type = completed (Done), and
   `completedAt` falls within the current week (Mon 00:00 → Fri 23:59 UTC).
   Everything that matches is included, including personal/admin issues.
2. For each matching issue, copies verbatim: ID + title, completed date, team,
   project, URL, full description, and all comments (author + body). Comment
   bodies and the description are copied exactly as raw markdown, each on its
   own line beneath a plain label — never wrapped in `>` blockquotes. Nothing is
   stripped, unwrapped, escaped, reformatted, or extracted into a separate list.
   The inline links are the whole point of capturing comments, so fidelity of
   links and formatting wins over visual styling. The `---` between issues does
   all the visual separation.
3. Appends each issue as a raw block to the end of the Done Inbox document. It
   never overwrites or deletes existing inbox content.

### Idempotency

Before appending, it checks whether the document already contains a
`## <ID> —` heading for that issue, and skips it if so. Re-runs are safe and a
week can be swept twice without creating duplicates.

### What it does NOT do

- No summarising, rewording, scoring, behaviours or GDaD mapping (that's done
  later, by hand, in a review chat).
- No writing to Obsidian.
- No deleting from the inbox (removal happens at review time).

## Setup

### 1. Create a Linear API key
- Go to Linear → Settings → API → Personal API keys
- Create a new key with: read issues + comments, read/update documents
- Copy it

### 2. Add the GitHub secret
In the repo → Settings → Secrets and variables → Actions:
- `FRIDAY_SWEEP_LINEAR_API_KEY` — your Linear personal API key

### 3. Config
Non-secret IDs live in `config.py`:
- `ASSIGNEE_USER_ID` — my Linear user ID
- `DONE_INBOX_DOCUMENT_ID` — the Done Inbox document ID

## Manual run

From GitHub: repo → **Actions** tab → **Friday Sweep** → **Run workflow**.

## Local testing

```bash
export LINEAR_API_KEY="your-key"
python bot.py
```

Run from inside the `friday-sweep-bot/` folder so `config.py` imports correctly.
