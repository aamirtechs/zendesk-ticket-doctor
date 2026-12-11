# Changelog

## 1.0.0 - 2026-12-09

Initial release.

* Zendesk tickets audit over a tickets CSV export:
  tickets with no assignee, tickets with no first
  public reply past the first-reply target, tickets
  solved with no agent reply at all, tickets
  reopened after being solved, tickets stuck in
  pending past N days, tickets solved but not closed
  past N days, tickets open past N days with no
  agent reply since creation, tickets with no
  requester email, duplicate tickets (same
  requester and normalized subject within N days),
  tickets whose subject is empty or a bare
  placeholder, and bad data such as malformed rows,
  invalid dates and counts, invalid statuses and
  priorities, and duplicate ticket ids.
* Per-assignee and per-group open-ticket tables and
  a status summary with open tickets, a status count
  for every status including unknown, total
  comments, total reopens, the most loaded assignee,
  and the busiest group.
* Subject normalization lowercases and drops every
  character that is not a letter or digit, so
  "Refund request for order 4821", "REFUND REQUEST
  FOR ORDER 4821!", and "refund-request-for-order-4821"
  all count as the same subject. One finding per
  later ticket, naming the ticket it duplicates.
  Requester emails are compared case-insensitively.
* Judgment calls, all documented in the README edge
  cases: the no-first-reply check only runs on
  unresolved tickets, so a solved or closed ticket
  with no reply is reported once, by the
  solved-no-agent-reply error. The
  solved-no-agent-reply error fires when a solved or
  closed ticket has no first public reply and no
  last agent reply, or when its comment count is 0.
  A reopened ticket is one that is still unresolved
  and either has a reopen count above 0 or carries
  a solved date. The no-agent-reply-open warning is
  the week-scale escalation of the first-reply
  breach and fires alongside the no-first-reply
  error when a ticket has had no agent reply at all
  for more than --pending-days. A first reply date
  that is present but unreadable never also produces
  a no-first-reply error or a no-agent-reply-open
  warning. An invalid status skips the
  status-dependent checks for that ticket while the
  other checks still run. A row with no ticket id
  is still audited, reported by its row number.
  Duplicates are compared against the previous
  ticket in the same requester-and-subject group in
  created order. A placeholder subject is one of a
  small fixed list (No subject, (No Subject), N/A,
  -, none, untitled, no title), compared after the
  same normalization as duplicates.
* Data quality checks: duplicate ticket ids,
  malformed rows, empty ticket ids, invalid or
  future timestamps, invalid counts, invalid
  statuses, invalid priorities, invalid requester
  emails, and missing solved and closed dates.
* Per-ticket health table ranked riskiest first,
  with errors, warnings, and a risk score (10 per
  error, 3 per warning; HIGH 20+, MEDIUM 6+).
  Findings are attributed to tickets by source
  line, so two rows sharing one ticket id are
  scored separately.
* Boundary rules are inclusive: a first reply
  exactly --first-reply-hours after creation
  passes, 1 minute more fails; a ticket pending
  exactly --pending-days passes, one day more
  warns; a ticket solved exactly --stale-days
  before the audit date passes the not-closed
  check, one day more warns; two tickets from the
  same requester with the same subject exactly
  --dup-days apart are duplicates, one day more
  apart are not. A ticket created within the
  first-reply window with no reply yet passes,
  since it is not late yet.
* Defensive timestamp parsing (ISO 8601 with or
  without a timezone, plus common day/month/year
  forms); a bad row is reported as a finding and
  never crashes the run. UTF-8 BOM headers and
  extra columns handled. A CSV can be read from a
  file or from stdin with "-".
* Findings carry a ticket id, a check name, a
  severity (error or warning), and a message; errors
  and warnings are counted in the summary.
* Text and --json output, --out file output,
  --first-reply-hours, --pending-days, --stale-days,
  --dup-days, and --as-of thresholds, and a --check
  CI gate that exits 1 on errors (and on warnings
  with --strict).
* Zero dependencies, Python 3.9 or newer.
