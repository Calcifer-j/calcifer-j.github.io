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
   `completedAt` falls in the sweep window — since the last successful run up to
   now (`completedAt > lastSuccessfulRun` and `<= now`). Everything that matches
   is included, including personal/admin issues.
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

### Time window: since the last successful run

The sweep is not a fixed calendar window. Each run covers
`completedAt > lastSuccessfulRun` and `completedAt <= now`.

- `lastSuccessfulRun` is persisted in `last_run.json` (committed back by the
  workflow after a successful run).
- On the very first run, when no timestamp is stored yet, the cutoff defaults to
  `2026-11-23T00:00:00Z` (set as `FIRST_RUN_CUTOFF` in `config.py`).
- The timestamp is advanced to `now` **only if the whole run succeeds** (issues
  fetched AND the document updated without error). On any failure it is left
  unchanged, so the next run retries the same period and nothing is missed.

### Idempotency

Before appending, it builds the set of issue IDs already in the document and
skips any issue already present. It detects an ID in any stored form: plain text
(`AIG-65`), embed attribute (`label="AIG-65"`), and the issue URL
(`/issue/AIG-65/`) — Linear auto-converts a bare ID into an embed, so matching on
the heading text alone is not reliable. The issue ID in the heading is written
wrapped in backticks (`` ## `AIG-65` — title ``) so Linear keeps it as literal
text and the stored format stays stable for future dedupe checks. Issues are
also de-duplicated within a single run. Re-runs are safe and a period can be
swept twice without creating duplicates.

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
- `DONE_INBOX_DOCUMENT_ID` — the Done Inbox document ID. This accepts either
  the document's full internal ID (UUID), or the slug at the end of the document
  URL (the part after the last `/`, e.g. `done-inbox-achievement-tracking-8fe2ef7a82a8`).
  A slug is resolved to the UUID automatically on each run.

The user whose completed issues get swept is resolved automatically from the
API key (via Linear's `viewer` query), so there's no user ID to set.

## Manual run

From GitHub: repo → **Actions** tab → **Friday Sweep** → **Run workflow**.

## Local testing

```bash
export LINEAR_API_KEY="your-key"
python bot.py
```

Run from inside the `friday-sweep-bot/` folder so `config.py` imports correctly.
