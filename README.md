# zendesk-ticket-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/zendesk-ticket-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/zendesk-ticket-doctor/issues)

A zero-dependency Python CLI that audits a Zendesk
tickets CSV export for the tickets that quietly rot
in the queue: tickets with no assignee, tickets with
no first public reply past the first-reply target,
tickets solved with no agent reply at all, tickets
reopened after being solved, tickets stuck in
pending past N days, tickets solved but not closed
past N days, tickets open past N days with no agent
reply since creation, tickets with no requester
email, duplicate tickets (same requester and
normalized subject within N days), tickets whose
subject is empty or a bare placeholder, and bad data
such as malformed rows, invalid dates and counts,
invalid statuses and priorities, and duplicate
ticket ids, plus per-assignee and per-group
open-ticket tables and a status summary.

Zendesk says more than 80,000 companies use it, and
BuiltWith counts 284,793 live websites running
Zendesk. First reply time is one of the three core
KPIs in the Zendesk Benchmark, and a July 2026
triage analysis of a real 1,847-ticket queue found
34 percent breached first-response SLA, 22 percent
breached resolution SLA, a median first response of
6.4 hours against a 4-hour target, and one in six
tickets bounced to another team with no owner.
Zendesk Explore reports ticket metrics inside the
paid dashboard, and the sibling tools audit SLA
policies, queue health, users, groups, views,
fields, rules, and organizations, but no free
offline CLI audits a tickets export for unassigned,
unreplied, reopened, and stuck tickets, so finding
them takes a per-ticket audit of the export.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install zendesk-ticket-doctor
```

Or run it straight from the source checkout:

```bash
python3 zendesk_ticket_doctor.py examples/sample.csv --as-of 2026-12-06
```

## Input format

A CSV export with a header row, one row per ticket.
Columns used: `ticket_id` (or `ticket`, `id`),
`subject`, `status`, `priority`, `requester_email`,
`assignee`, `group`, `created_at`,
`first_public_reply_at`, `solved_at`, `closed_at`,
`reopen_count`, `last_agent_reply_at`,
`last_requester_reply_at`, `comment_count`, and
`tags`. Extra columns are ignored, so a full tickets
export works as-is. A UTF-8 BOM header is handled.
Only `ticket_id` is required; the other columns are
optional, and the checks that need a missing column
are skipped.

`subject` also accepts `title`; `status` must be one
of `new`, `open`, `pending`, `on-hold`, `solved`, or
`closed` (with `On Hold`, `on_hold`, and `on-hold`
all accepted); `priority` must be one of `low`,
`normal`, `high`, or `urgent`; `requester_email`
also accepts `requester`, `requester_id`, or `email`;
`assignee` also accepts `assignee_name`, `agent`, or
`assignee_email`; `created_at` also accepts `created`
or `created_date`; `first_public_reply_at` also
accepts `first_public_reply_date`, `first_reply_at`,
`first_reply_date`, or `first_reply`; `solved_at`
also accepts `solved` or `solved_date`; `closed_at`
also accepts `closed` or `closed_date`;
`reopen_count` also accepts `reopens`,
`reopened_count`, or `reopen`; `last_agent_reply_at`
also accepts `last_agent_reply_date` or
`last_agent_reply`; `last_requester_reply_at` also
accepts `last_requester_reply_date` or
`last_requester_reply`; `comment_count` also accepts
`comments` or `comment_total`; `tags` also accepts
`tag`.

Counts accept whole numbers with optional thousands
commas. The `tags` column holds semicolon-separated
tags, for example:

```
billing;refund
```

Dates accept ISO 8601 with or without a timezone
(`2026-12-01`, `2026-12-01T09:30:00Z`), plus
day/month/year and month/day/year forms. A date with no
timezone is read as UTC.

## What it checks

Errors, the ones that mean an unassigned, unreplied,
reopened, duplicated, or badly recorded ticket:

* `no-assignee`: the ticket is new, open, pending, or
  on-hold and has no assignee, so no one owns it.
* `no-first-reply`: the ticket is unresolved and its
  first public reply came more than
  `--first-reply-hours` (default 4) after creation, or
  it has no first public reply at all and was created
  more than that long ago.
* `solved-no-agent-reply`: the ticket is solved or
  closed with no agent reply at all, so it was closed
  without anyone talking to the requester. It fires
  when there is no first public reply and no last
  agent reply, or when the comment count is 0.
* `reopened-after-solved`: the ticket is unresolved
  and its reopen count is above 0, or it carries a
  solved date, so the first fix did not hold.
* `no-requester-email`: the ticket has no requester
  email, so no one can be contacted about it.
* `invalid-requester-email`: the requester email has
  no usable domain, so it cannot receive a reply.
* `duplicate-ticket`: the ticket has the same
  requester and the same normalized subject as an
  earlier ticket created within `--dup-days` (default
  7), so the requester filed the same request twice.
  One finding per later ticket, naming the ticket it
  duplicates.
* `empty-subject`: the ticket subject is empty or a
  bare placeholder (`No subject`, `(No Subject)`,
  `N/A`, `-`, `none`, `untitled`, `no title`), so the
  ticket cannot be searched or triaged by subject.
* `duplicate-ticket-id`: the same ticket id twice in
  the export, so the ticket was exported twice.
* `malformed-row`: a row with the wrong number of
  fields. The row is skipped and reported, never a
  crash.
* `empty-ticket-id`: a row with no ticket id. The row
  is still audited, reported by its row number.
* `invalid-timestamp`: a created, first public reply,
  solved, closed, last agent reply, or last
  requester reply date that matches no known format.
  The row is still audited on the fields that did
  parse.
* `future-timestamp`: a date after `--as-of` (default
  now).
* `invalid-count`: a reopen count or comment count
  that is not a valid non-negative whole number.
* `invalid-status`: a status that is not one of new,
  open, pending, on-hold, solved, or closed. The
  status-dependent checks are skipped for that
  ticket.
* `invalid-priority`: a priority that is not one of
  low, normal, high, or urgent.

Warnings, patterns worth investigating:

* `stuck-pending`: the ticket has been pending since
  more than `--pending-days` (default 7) before the
  audit date.
* `solved-not-closed`: the ticket was solved more
  than `--stale-days` (default 30) before the audit
  date and was never closed.
* `no-agent-reply-open`: the ticket is unresolved,
  has had no agent reply since it was created, and
  was created more than `--pending-days` (default 7)
  ago. This is the week-scale escalation of the
  first-reply breach, so it fires alongside the
  no-first-reply error when a ticket has been ignored
  for over a week.
* `missing-solved-date`: the ticket is solved or
  closed but has no solved date, so its resolution
  time cannot be measured.
* `missing-closed-date`: the ticket is closed but has
  no closed date, so its close time cannot be
  measured.

The summary reports total tickets, total findings,
errors, and warnings, with per-check counts, a
per-ticket health table ranked riskiest first
(score 10 per error, 3 per warning; HIGH 20+,
MEDIUM 6+), open-ticket tables per assignee and per
group, and a ticket summary with open tickets, a
status count for every status including unknown,
total comments, total reopens, the most loaded
assignee, and the busiest group.

## Usage

```bash
python3 zendesk_ticket_doctor.py examples/sample.csv --as-of 2026-12-06
```

Captured output:

```
ERROR [invalid-count] T-114: reopen_count 'abc' is not a valid non-negative whole number
ERROR [future-timestamp] T-115: first_public_reply_at 2026-12-06 01:00 is after the as-of date 2026-12-06 00:00
ERROR [invalid-timestamp] T-116: first_public_reply_at 'not a date' is not a readable date
ERROR [duplicate-ticket-id] T-101: ticket id appears more than once in the export, so the ticket was exported twice
ERROR [malformed-row] row 19: row has 3 fields but the header has 16, so the row was skipped
ERROR [empty-ticket-id] row 20: row has no ticket id, so the ticket is reported by its row number
ERROR [invalid-status] T-127: status 'waiting' is not one of new, open, pending, on-hold, solved, or closed, so the status-dependent checks were skipped for this ticket
ERROR [invalid-priority] T-128: priority 'critical' is not one of low, normal, high, or urgent
ERROR [no-assignee] T-102: ticket has no assignee, so no one owns it
ERROR [no-first-reply] T-103: ticket has no first public reply, so it is past the 4-hour first-reply target
ERROR [solved-no-agent-reply] T-104: ticket is solved with no agent reply at all, so it was closed without anyone talking to the requester
ERROR [reopened-after-solved] T-105: ticket was reopened after being solved, so the first fix did not hold
WARNING [stuck-pending] T-106: ticket has been pending since 2026-11-20, more than 7 days before the audit date
WARNING [solved-not-closed] T-107: ticket was solved 2026-10-20, more than 30 days before the audit date, and was never closed
ERROR [no-first-reply] T-108: ticket has no first public reply, so it is past the 4-hour first-reply target
WARNING [no-agent-reply-open] T-108: ticket has had no agent reply since it was created 2026-11-25, more than 7 days ago
ERROR [no-requester-email] T-109: ticket has no requester email, so no one can be contacted about it
ERROR [empty-subject] T-112: ticket has an empty subject, so the ticket cannot be searched or triaged by subject
ERROR [empty-subject] T-113: ticket subject 'No subject' is a bare placeholder, so the ticket cannot be searched or triaged by subject
ERROR [no-first-reply] T-120: first public reply came 4 hours 1 minute after creation, past the 4-hour first-reply target
WARNING [stuck-pending] T-122: ticket has been pending since 2026-11-28, more than 7 days before the audit date
WARNING [solved-not-closed] T-124: ticket was solved 2026-11-05, more than 30 days before the audit date, and was never closed
ERROR [duplicate-ticket] T-110: ticket duplicates ticket T-101: same requester (maya@acme.com) and same subject 'Refund request for order 4821' within 7 days, so the requester filed the same request twice
ERROR [duplicate-ticket] T-111: ticket duplicates ticket T-110: same requester (maya@acme.com) and same subject 'REFUND REQUEST FOR ORDER 4821!' within 7 days, so the requester filed the same request twice

Tickets: 30, findings: 24, errors: 19, warnings: 5, busiest group: Support with 16 open tickets
No assignee: 1, no first reply: 3, solved with no agent reply: 1, reopened after solved: 1, stuck pending: 2, solved not closed: 2, no agent reply open: 1, no requester email: 1, duplicate tickets: 2, empty subject: 2, duplicate ticket ids: 1, malformed rows: 1, empty ticket ids: 1, invalid timestamps: 1, future timestamps: 1, invalid counts: 1, invalid statuses: 1, invalid priorities: 1, invalid requester emails: 0, missing solved dates: 0, missing closed dates: 0

Per-ticket health table (riskiest first):
ticket   subject                  status   priority assignee     errors warnings score risk  
T-108    Ignored for over a week  open     normal  Ana Ruiz          1        1    13 MEDIUM
T-101    Duplicate id row         open     normal  Tom Reed          1        0    10 MEDIUM
T-102    Cannot log in after pass new      normal  (unassigned)      1        0    10 MEDIUM
T-103    Invoice shows the wrong  open     normal  Sara Kim          1        0    10 MEDIUM
T-104    Solved without any agent solved   normal  Tom Reed          1        0    10 MEDIUM
T-105    Reopened after the fix f open     high    Ana Ruiz          1        0    10 MEDIUM
T-109    No requester on file     open     normal  Sara Kim          1        0    10 MEDIUM
T-110    Refund request for order open     normal  Tom Reed          1        0    10 MEDIUM
T-111    REFUND REQUEST FOR ORDER open     low     Ana Ruiz          1        0    10 MEDIUM
T-112                             open     normal  Sara Kim          1        0    10 MEDIUM
T-113    No subject               open     normal  Tom Reed          1        0    10 MEDIUM
T-114    Bad count ticket         open     normal  Sara Kim          1        0    10 MEDIUM
T-115    Future ticket            open     normal  Tom Reed          1        0    10 MEDIUM
T-116    Bad date ticket          open     normal  Sara Kim          1        0    10 MEDIUM
T-120    Boundary first reply 4h  open     normal  Tom Reed          1        0    10 MEDIUM
T-127    Unknown status ticket    unknown  normal  Sara Kim          1        0    10 MEDIUM
T-128    Bad priority ticket      open     critical Tom Reed          1        0    10 MEDIUM
row 20   No id ticket             open     normal  Sara Kim          1        0    10 MEDIUM
T-106    Waiting on the vendor fo pending  normal  Sara Kim          0        1     3 LOW   
T-107    Old solved ticket never  solved   low     Tom Reed          0        1     3 LOW   
T-122    Boundary pending 8 days  pending  normal  Tom Reed          0        1     3 LOW   
T-124    Boundary solved 31 days  solved   normal  Tom Reed          0        1     3 LOW   
T-101    Refund request for order open     high    Sara Kim          0        0     0 LOW   
T-119    Boundary first reply exa open     normal  Sara Kim          0        0     0 LOW   
T-121    Boundary pending exactly pending  normal  Sara Kim          0        0     0 LOW   
T-123    Boundary solved exactly  solved   normal  Sara Kim          0        0     0 LOW   
T-125    Created within the reply new      normal  Ana Ruiz          0        0     0 LOW   
T-126    Where is my refund       open     normal  Sara Kim          0        0     0 LOW   
T-129    Closed cleanly           closed   normal  Sara Kim          0        0     0 LOW   
T-130    On hold for the customer on-hold  low     Tom Reed          0        0     0 LOW   

Open tickets per assignee:
assignee      open errors warnings
Sara Kim        11      6        1
Tom Reed         8      6        1
Ana Ruiz         4      3        1
(unassigned)     1      1        0

Open tickets per group:
group         open errors warnings
Support         16     13        1
Billing          5      3        0
Technical        3      0        2

Ticket summary:
Open tickets: 24 (new, open, pending, or on-hold)
Status counts: new 2, open 18, pending 3, on-hold 1, solved 4, closed 1, unknown 1
Total comments across tickets: 49
Total reopens across tickets: 2
Most loaded assignee: Sara Kim with 11 open tickets
Busiest group: Support with 16 open tickets
```

The sample has 31 rows; the malformed row 19 is
skipped, so 30 tickets are audited. The headline
numbers are 24 findings, 19 errors and 5 warnings,
with 1 ticket with no assignee, 3 with no first
reply, 1 solved with no agent reply, 1 reopened
after being solved, 2 stuck in pending, 2 solved
but not closed, 1 open with no agent reply, 1 with
no requester email, 2 duplicate tickets, 2 with an
empty subject, and 8 bad-data findings (1 duplicate
ticket id, 1 malformed row, 1 empty ticket id, 1
invalid timestamp, 1 future timestamp, 1 invalid
count, 1 invalid status, 1 invalid priority). The
worst case is T-108, with both the no-first-reply
error and the no-agent-reply-open warning, because
it was created 2026-11-25 and never got any agent
reply. T-110 and T-111 duplicate T-101 under the
same requester, Maya at Acme, with the subject
differing only in case and punctuation, while
T-126, same requester but a different subject,
passes. The two T-101 rows are two export rows
sharing one ticket id, scored separately by source
line. The boundaries all behave as documented:
T-119, first reply exactly 4 hours after creation,
passes, T-120, 4 hours 1 minute, fails, T-121,
pending exactly 7 days, passes, T-122, 8 days,
warns, T-123, solved exactly 30 days before the
audit date, passes the not-closed check, T-124, 31
days, warns, and T-125, created 1.5 hours before
the audit date with no reply yet, passes, since it
is not late yet.

Use it as a CI gate: `--check` exits 1 when any error is
found, and 0 otherwise. On the sample above it exits 1:

```bash
python3 zendesk_ticket_doctor.py examples/sample.csv --as-of 2026-12-06 --check
```

On `examples/clean.csv`, five clean tickets, it exits 0:

```
Tickets: 5, findings: 0, errors: 0, warnings: 0, busiest group: Billing with 2 open tickets
No assignee: 0, no first reply: 0, solved with no agent reply: 0, reopened after solved: 0, stuck pending: 0, solved not closed: 0, no agent reply open: 0, no requester email: 0, duplicate tickets: 0, empty subject: 0, duplicate ticket ids: 0, malformed rows: 0, empty ticket ids: 0, invalid timestamps: 0, future timestamps: 0, invalid counts: 0, invalid statuses: 0, invalid priorities: 0, invalid requester emails: 0, missing solved dates: 0, missing closed dates: 0

Per-ticket health table (riskiest first):
ticket   subject                  status   priority assignee     errors warnings score risk  
C-201    Refund request for order open     high    Sara Kim          0        0     0 LOW   
C-202    Cannot log in after pass open     normal  Tom Reed          0        0     0 LOW   
C-203    Invoice shows the wrong  open     normal  Ana Ruiz          0        0     0 LOW   
C-204    Feature request: dark mo open     low     Sara Kim          0        0     0 LOW   
C-205    Closed cleanly           closed   normal  Sara Kim          0        0     0 LOW   

Open tickets per assignee:
assignee      open errors warnings
Sara Kim         2      0        0
Ana Ruiz         1      0        0
Tom Reed         1      0        0

Open tickets per group:
group         open errors warnings
Billing          2      0        0
Support          2      0        0

Ticket summary:
Open tickets: 4 (new, open, pending, or on-hold)
Status counts: new 0, open 4, pending 0, on-hold 0, solved 0, closed 1, unknown 0
Total comments across tickets: 13
Total reopens across tickets: 0
Most loaded assignee: Sara Kim with 2 open tickets
Busiest group: Billing with 2 open tickets

All tickets clean.
```

The clean file also passes at the default "now"
(checked 2026-12-09); the `--as-of` date in the
commands above pins the run so the output stays
reproducible.

With `--strict`, `--check` also fails on warnings.
`examples/warnings-only.csv` has one stuck-pending
ticket, one solved-not-closed ticket, and one solved
ticket with no solved date, so it passes `--check`
(exit 0) and fails `--check --strict` (exit 1), with
3 findings, 0 errors, and 3 warnings:

```
WARNING [stuck-pending] W-301: ticket has been pending since 2026-11-20, more than 7 days before the audit date
WARNING [solved-not-closed] W-302: ticket was solved 2026-10-20, more than 30 days before the audit date, and was never closed
WARNING [missing-solved-date] W-303: ticket is solved but has no solved date, so its resolution time cannot be measured

Tickets: 3, findings: 3, errors: 0, warnings: 3, busiest group: Technical with 1 open ticket
No assignee: 0, no first reply: 0, solved with no agent reply: 0, reopened after solved: 0, stuck pending: 1, solved not closed: 1, no agent reply open: 0, no requester email: 0, duplicate tickets: 0, empty subject: 0, duplicate ticket ids: 0, malformed rows: 0, empty ticket ids: 0, invalid timestamps: 0, future timestamps: 0, invalid counts: 0, invalid statuses: 0, invalid priorities: 0, invalid requester emails: 0, missing solved dates: 1, missing closed dates: 0

Per-ticket health table (riskiest first):
ticket   subject                  status   priority assignee     errors warnings score risk  
W-301    Waiting on the vendor fo pending  normal  Sara Kim          0        1     3 LOW   
W-302    Old solved ticket never  solved   low     Tom Reed          0        1     3 LOW   
W-303    Solved but no solved dat solved   normal  Ana Ruiz          0        1     3 LOW   

Open tickets per assignee:
assignee      open errors warnings
Sara Kim         1      0        1

Open tickets per group:
group         open errors warnings
Technical        1      0        1

Ticket summary:
Open tickets: 1 (new, open, pending, or on-hold)
Status counts: new 0, open 0, pending 1, on-hold 0, solved 2, closed 0, unknown 0
Total comments across tickets: 6
Total reopens across tickets: 0
Most loaded assignee: Sara Kim with 1 open ticket
Busiest group: Technical with 1 open ticket
```

With a longer first-reply target the late replies shrink:

```bash
python3 zendesk_ticket_doctor.py examples/sample.csv --as-of 2026-12-06 --first-reply-hours 24
```

That run gives 22 findings, 17 errors, and 5
warnings, with 1 no-first-reply ticket instead of
3: T-103 and T-120 both pass inside 24 hours, while
T-108, created 11 days before the audit date with
no reply at all, still fails. With a longer pending
window the stuck warnings shrink:

```bash
python3 zendesk_ticket_doctor.py examples/sample.csv --as-of 2026-12-06 --pending-days 30
```

That run gives 21 findings, 19 errors, and 2
warnings, with 0 stuck-pending and 0
no-agent-reply-open tickets: T-106, T-122, and
T-108 all pass inside 30 days, while the two
solved-not-closed warnings stay. With a longer
stale window the not-closed warnings shrink:

```bash
python3 zendesk_ticket_doctor.py examples/sample.csv --as-of 2026-12-06 --stale-days 60
```

That run gives 22 findings, 19 errors, and 3
warnings, with 0 solved-not-closed tickets: T-107,
solved 47 days before the audit date, and T-124,
solved 31 days before, both pass inside 60 days.
With a zero duplicate window the duplicates stay,
because both pairs were filed the same day:

```bash
python3 zendesk_ticket_doctor.py examples/sample.csv --as-of 2026-12-06 --dup-days 0
```

That run gives the same 24 findings, 19 errors,
and 5 warnings, with 2 duplicate tickets.

You can also pipe a CSV in on stdin instead of passing
a file:

```bash
cat tickets.csv | python3 zendesk_ticket_doctor.py -
```

`--json` emits the summary, the per-ticket health
table, the per-assignee and per-group tables, and
the findings as JSON, and `--out` writes the report
to a file. The start of the JSON output for the
sample run looks like this:

```json
{
  "tickets": 30,
  "findings": [
    {
      "ticket": "T-114",
      "check": "invalid-count",
      "severity": "error",
      "message": "reopen_count 'abc' is not a valid non-negative whole number"
    },
    {
      "ticket": "T-115",
      "check": "future-timestamp",
      "severity": "error",
      "message": "first_public_reply_at 2026-12-06 01:00 is after the as-of date 2026-12-06 00:00"
    },
    {
      "ticket": "T-116",
      "check": "invalid-timestamp",
      "severity": "error",
      "message": "first_public_reply_at 'not a date' is not a readable date"
    },
    {
      "ticket": "T-101",
      "check": "duplicate-ticket-id",
      "severity": "error",
      "message": "ticket id appears more than once in the export, so the ticket was exported twice"
    },
    {
      "ticket": "row 19",
      "check": "malformed-row",
      "severity": "error",
      "message": "row has 3 fields but the header has 16, so the row was skipped"
    },
```

## Options

| Flag | Meaning |
| --- | --- |
| `--first-reply-hours` | A ticket with no first public reply more than this many hours after creation is late (default: 4) |
| `--pending-days` | A ticket pending, or open with no agent reply, for more than this many days is stuck (default: 7) |
| `--stale-days` | A ticket solved for more than this many days without being closed is stale (default: 30) |
| `--dup-days` | Two tickets from the same requester with the same subject within this many days are duplicates (default: 7) |
| `--as-of` | Date to compare created, solved, and reply dates against, for example 2026-12-06 (default: now) |
| `--json` | Emit JSON instead of text |
| `--check` | Exit 1 if any error is found |
| `--strict` | With --check, also exit 1 on warnings |
| `--out` | Write the report to a file |

## Edge cases

* A row with too many or too few fields is a malformed-row
  error and is skipped; the rest of the file is still
  audited.
* A row with no ticket id is an empty-ticket-id error
  and is still audited, reported by its row number.
* A bad date is an invalid-timestamp error, and the row
  is still audited on the fields that did parse, so one
  bad date never hides the other problems on the
  ticket. A first reply date that is present but
  unreadable never also produces a no-first-reply error
  or a no-agent-reply-open warning: those checks need a
  provably missing reply, and the invalid date is
  already flagged.
* A bad count is an invalid-count error, and the row is
  still audited; the count is then unknown, so the
  ticket is skipped by the checks that need it.
* A status that is not one of new, open, pending,
  on-hold, solved, or closed is an invalid-status
  error, and the status-dependent checks are skipped
  for that ticket, while the other checks still run.
  A priority that is not one of low, normal, high, or
  urgent is an invalid-priority error and nothing else.
* Boundary rules are inclusive: a first reply exactly
  `--first-reply-hours` after creation passes, 1
  minute more fails; a ticket pending exactly
  `--pending-days` passes, one day more warns; a
  ticket solved exactly `--stale-days` before the
  audit date passes the not-closed check, one day more
  warns; two tickets from the same requester with the
  same subject exactly `--dup-days` apart are
  duplicates, one day more apart are not.
* A ticket created within the first-reply window with
  no reply yet passes, since it is not late yet.
* The no-first-reply check only runs on unresolved
  tickets: a solved or closed ticket with no reply is
  reported once, by the solved-no-agent-reply error.
* Duplicate means the same requester email and the
  same normalized subject. Normalization lowercases
  and drops every character that is not a letter or
  digit, so `Refund request for order 4821`,
  `REFUND REQUEST FOR ORDER 4821!`, and
  `refund-request-for-order-4821` are all the same
  subject, while `Refund request for order 4821` and
  `Where is my refund` are different subjects.
  Requester emails are compared case-insensitively.
  Duplicates are compared against the previous ticket
  in the same requester-and-subject group in created
  order, so a chain of three same-day duplicates
  produces two findings, each naming the ticket
  before it. Tickets with a blank subject, a blank
  requester email, or no created date never produce a
  duplicate finding.
* A placeholder subject is one of the bare values
  `No subject`, `(No Subject)`, `N/A`, `-`, `none`,
  `untitled`, and `no title`, compared after the same
  normalization as duplicates. A real subject never
  matches, including a one-word subject such as
  `test`.
* The solved-no-agent-reply error fires when a solved
  or closed ticket has no first public reply and no
  last agent reply, or when its comment count is 0,
  even when a reply date is recorded, because zero
  comments means no reply happened at all.
* A reopened ticket is one that is still unresolved
  and either has a reopen count above 0 or carries a
  solved date. A ticket that was reopened and then
  solved again does not fire, because its status is
  solved.
* The no-agent-reply-open warning is the week-scale
  escalation of the first-reply breach: it fires
  alongside the no-first-reply error when a ticket
  has had no agent reply at all for more than
  `--pending-days`. A ticket with a first public
  reply never fires it, because that reply is an
  agent reply.
* Solved and closed tickets with no solved date get
  the missing-solved-date warning, and closed tickets
  with no closed date get the missing-closed-date
  warning, but a solved date that is present and
  unreadable gets only the invalid-timestamp error.
* When two export rows share one ticket id, both rows
  are still audited and scored separately by source
  line.
* A blank line in the file is skipped silently. A
  ticket subject longer than 24 characters and an
  assignee or group longer than 12 characters are
  truncated in the tables.
* `--as-of` makes runs reproducible: without it, the
  future-timestamp check compares against the current
  time.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

109 tests, all passing: timestamp, count, subject,
placeholder, email, and status parsing, header
aliases and BOM handling, duplicate ticket ids,
malformed rows, empty ticket ids, invalid and future
timestamps, invalid counts, invalid statuses and
priorities, missing columns, no-assignee including
the solved case, first-reply boundaries at exactly 4
hours and 4 hours 1 minute, the created-within-window
case, the invalid-date skip, and the custom
first-reply-hours threshold, solved-no-agent-reply
including the zero-comments case and the closed
case, reopened including the solved-date leg and the
reopened-then-solved case, stuck-pending boundaries
at exactly 7 and 8 days, solved-not-closed
boundaries at exactly 30 and 31 days,
no-agent-reply-open at 6 and 8 days, no-requester
and invalid-requester emails, empty and placeholder
subjects, duplicate tickets including case and
punctuation variants, distinct subjects, different
requesters, the 7 and 8 day duplicate windows, and
the blank-subject case, missing solved and closed
dates, summary counts and the per-ticket health
table including risk levels and the unassigned row,
text and JSON output, `--check` and `--strict` exit
codes, stdin input, `--out` file output, and bad
flag values, plus end-to-end runs of all three
example files, the boundary rows in the sample, and
the four flag variants. pytest is not installed on
the machine this was built on, so the suite was
verified under unittest only.

## License

MIT. See [LICENSE](LICENSE).
