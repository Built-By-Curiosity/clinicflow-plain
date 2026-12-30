## CLIN-\_\_: <summary>

**Ticket:** docs/tickets/... (or Jira link)
**Story:** docs/stories/... (BMAD track)
**Track:** BMAD | PLAIN
**Type:** Feature | Change request | Bug | Refactor

### What changed

-

### Acceptance criteria

- [ ] AC1 ...

### Test results

- [ ] `npm run lint` + `npm run typecheck` pass
- [ ] `npm test` (pytest) passes - paste summary line
- [ ] `npm run e2e` passes (user-facing flows)
- [ ] `npm run api-types` run and committed if the API changed

### Healthcare safety checklist

- [ ] Synthetic data only; no patient personal fields in logs
- [ ] Role check on every new route; input validated with Pydantic
- [ ] Audit log entry for appointment create/update/cancel (if touched)
- [ ] No secrets committed

### Metrics

- [ ] Row appended to `docs/metrics.md`
