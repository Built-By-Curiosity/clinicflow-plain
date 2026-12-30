# BMAD vs PLAIN — delivery metrics

One row per story / ticket. Track = BMAD or PLAIN. Rework cycle = each time the human
asks for changes or re-prompts a fix.

| Jira | Type | Track | Start | PR merged | Rework cycles | AC met 1st try (Y/N) | Defects after merge | Docs produced | Human review mins | Notes |
| ---- | ---- | ----- | ----- | --------- | ------------- | -------------------- | ------------------- | ------------- | ----------------- | ----- |
| CLIN-101 | Epic | PLAIN | 2026-12-24 | — (not merged yet) | 0 | TBD (pending human review) | — | docs/scheduling.md (new); README.md, .env.example, ticket Decisions + Activity (updated) | — (to fill after review) | One PR for the whole epic (API + web + tests). 7 clarifying questions (ticket Q1–Q6 + delivery scope) answered before coding; not counted as rework. 97 pytest + 3 Playwright passing locally. |
