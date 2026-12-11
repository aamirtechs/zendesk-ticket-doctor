# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Export the worst ticket ids to a file

Title: Write the worst ticket ids to a file

Description: Add a `--worst-out` flag that writes the ids
of the tickets with a risk score of 10 or more, one per
line, to a file, so the list can go straight into a
Zendesk triage ticket. The text report is unchanged.
Tickets with a score below 10 do not contribute ids,
because those tickets are warnings only or clean.

Difficulty: Easy

Acceptance criteria: with `--worst-out worst.txt` the file
contains T-101, T-102, T-103, T-104, T-105, T-108,
T-109, T-110, T-111, T-112, T-113, T-114, T-115,
T-116, T-120, T-127, T-128, and row 20 for the sample
file, one id per line in id order, with T-101 listed
once even though two export rows share the id; the
file is empty for the clean file; a test checks the
file contents.

## 2. Report the busiest group in the summary counts

Title: Print the busiest group on the summary line

Description: The ticket summary already names the
busiest group, but only as a line inside that
section. Add the same fact to the one-line summary
counts, as `busiest group: Support with 16 open
tickets`, so a support lead sees the worst case
without scrolling. When no group has an open ticket,
the extra part is omitted.

Difficulty: Easy

Acceptance criteria: the line appears for the sample
file naming Support with 16 open tickets; it is
absent for a file with no open tickets; JSON output
is unchanged; a test checks both cases.

## 3. Flag personal email domains as requester emails

Title: Warn when a requester email is a personal mailbox

Description: Add a `personal-requester-domain` warning
for tickets whose requester email is a personal
mailbox provider (gmail.com, yahoo.com, hotmail.com,
outlook.com, icloud.com, aol.com, protonmail.com, and
proton.me), because a ticket filed from a personal
address is usually a test row or a mistyped work
email, and replies to it may never reach the
requester at work. The check compares the normalized
domain, so MAYA@GMAIL.COM also fires. Tickets with
no requester email do not fire, because they already
carry the no-requester-email error.

Difficulty: Easy

Acceptance criteria: the sample counts are unchanged,
because no sample ticket uses a personal domain; a
test builds its own CSV with one ticket from
maya@gmail.com and checks the warning fires, one from
maya@acme.com where it does not fire, and one with no
requester email where it does not fire; the clean file
is unchanged; README documents the check and the
provider list.

## 4. Export the per-ticket health table as CSV

Title: Write the health table to a CSV file

Description: Add a `--table-out` flag that writes the
per-ticket health table (ticket, subject, status,
priority, assignee, errors, warnings, score, risk)
to a CSV file, one row per ticket in the same riskiest
first order as the text report, so the table can go
straight into a spreadsheet for a triage review. The
text report is unchanged.

Difficulty: Easy

Acceptance criteria: with `--table-out table.csv` the
file has a header row plus 30 rows for the sample file,
with T-108 first (score 13, MEDIUM) and T-130 last
among the zero-score tickets; the file has a header
row plus 5 rows for the clean file; a test checks the
row count, the order, and one full row.
