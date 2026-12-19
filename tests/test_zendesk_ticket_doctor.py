"""Tests for zendesk-ticket-doctor."""

import contextlib
import csv
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

import zendesk_ticket_doctor as doctor

AS_OF = datetime(2026, 12, 6, tzinfo=timezone.utc)

HEADER = ("ticket_id,subject,status,priority,requester_email,"
          "assignee,group,created_at,first_public_reply_at,"
          "solved_at,closed_at,reopen_count,"
          "last_agent_reply_at,last_requester_reply_at,"
          "comment_count,tags")

EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples")


def row(**overrides):
    """Build one CSV row with defaults, overridden as given."""
    values = {
        "ticket_id": "T-1",
        "subject": "Test ticket",
        "status": "open",
        "priority": "normal",
        "requester_email": "maya@acme.com",
        "assignee": "Sara Kim",
        "group": "Support",
        "created_at": "2026-12-05 09:00",
        "first_public_reply_at": "2026-12-05 10:00",
        "solved_at": "",
        "closed_at": "",
        "reopen_count": "0",
        "last_agent_reply_at": "2026-12-05 10:00",
        "last_requester_reply_at": "",
        "comment_count": "1",
        "tags": "",
    }
    values.update(overrides)
    fields = ("ticket_id", "subject", "status", "priority",
              "requester_email", "assignee", "group",
              "created_at", "first_public_reply_at", "solved_at",
              "closed_at", "reopen_count", "last_agent_reply_at",
              "last_requester_reply_at", "comment_count", "tags")
    return ",".join(values[field] for field in fields)


def csv_text(*rows):
    """Build CSV text from row strings."""
    return HEADER + "\n" + "\n".join(rows) + "\n"


def audit_text(*rows, **kwargs):
    """Parse and audit CSV rows, returning (tickets, findings)."""
    tickets, findings = doctor.parse_csv_text(
        csv_text(*rows), AS_OF)
    findings.extend(doctor.audit(tickets, AS_OF, **kwargs))
    return tickets, findings


def checks_of(findings):
    """Return the set of check names in findings."""
    return {item.check for item in findings}


class TestTimestampParsing(unittest.TestCase):
    def test_iso_with_z(self):
        parsed = doctor.parse_timestamp("2026-12-05T09:00:00Z")
        self.assertEqual(parsed,
                         datetime(2026, 12, 5, 9, 0,
                                  tzinfo=timezone.utc))

    def test_date_only(self):
        parsed = doctor.parse_timestamp("2026-12-05")
        self.assertEqual(parsed,
                         datetime(2026, 12, 5, 0, 0,
                                  tzinfo=timezone.utc))

    def test_space_separated(self):
        parsed = doctor.parse_timestamp("2026-12-05 09:00")
        self.assertEqual(parsed,
                         datetime(2026, 12, 5, 9, 0,
                                  tzinfo=timezone.utc))

    def test_day_month_year(self):
        parsed = doctor.parse_timestamp("05/12/2026 09:00")
        self.assertEqual(parsed,
                         datetime(2026, 12, 5, 9, 0,
                                  tzinfo=timezone.utc))

    def test_empty_returns_none(self):
        self.assertIsNone(doctor.parse_timestamp(""))
        self.assertIsNone(doctor.parse_timestamp("   "))
        self.assertIsNone(doctor.parse_timestamp(None))

    def test_garbage_returns_none(self):
        self.assertIsNone(doctor.parse_timestamp("not a date"))
        self.assertIsNone(doctor.parse_timestamp("2026-13-40"))


class TestCountParsing(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(doctor.parse_count("3"), (3, True))

    def test_thousands_comma(self):
        self.assertEqual(doctor.parse_count("1,234"), (1234, True))

    def test_empty_is_unknown(self):
        self.assertEqual(doctor.parse_count(""), (None, True))

    def test_text_is_invalid(self):
        self.assertEqual(doctor.parse_count("abc"), (None, False))

    def test_negative_is_invalid(self):
        self.assertEqual(doctor.parse_count("-1"), (None, False))


class TestSubjectNormalization(unittest.TestCase):
    def test_case_and_punctuation(self):
        self.assertEqual(
            doctor.normalize_subject("Refund request!"),
            doctor.normalize_subject("REFUND REQUEST"))
        self.assertEqual(
            doctor.normalize_subject("Refund-request"),
            "refundrequest")

    def test_placeholders(self):
        for subject in ("", "No subject", "(No Subject)",
                        "N/A", "-", "none", "untitled",
                        "no title", "  "):
            self.assertTrue(doctor.is_placeholder_subject(subject),
                            subject)

    def test_real_subject_not_placeholder(self):
        self.assertFalse(doctor.is_placeholder_subject(
            "Refund request for order 4821"))
        self.assertFalse(doctor.is_placeholder_subject("test"))


class TestEmailAndStatus(unittest.TestCase):
    def test_email_valid(self):
        self.assertTrue(doctor.email_is_valid("maya@acme.com"))
        self.assertTrue(doctor.email_is_valid("  maya@acme.com "))

    def test_email_invalid(self):
        self.assertFalse(doctor.email_is_valid("bad-email"))
        self.assertFalse(doctor.email_is_valid("maya@"))
        self.assertFalse(doctor.email_is_valid("@acme.com"))
        self.assertFalse(doctor.email_is_valid(""))

    def test_status_normalization(self):
        self.assertEqual(doctor.normalize_status("On Hold"),
                         "on-hold")
        self.assertEqual(doctor.normalize_status("on_hold"),
                         "on-hold")
        self.assertEqual(doctor.normalize_status("OPEN"), "open")


class TestParsing(unittest.TestCase):
    def test_header_aliases(self):
        header = ("id,title,status,priority,requester,"
                  "agent,group,created,first_reply,solved,"
                  "closed,reopens,last_agent_reply,"
                  "last_requester_reply,comments,tag")
        text = header + "\n" + row(ticket_id="T-9") + "\n"
        tickets, findings = doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(tickets[0]["id"], "T-9")
        self.assertEqual(tickets[0]["subject"], "Test ticket")
        self.assertEqual(findings, [])

    def test_bom_header(self):
        text = "\ufeff" + csv_text(row())
        tickets, findings = doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(findings, [])

    def test_missing_ticket_id_column(self):
        text = "subject,status\nTest,open\n"
        with self.assertRaises(ValueError):
            doctor.parse_csv_text(text, AS_OF)

    def test_empty_file(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv_text("", AS_OF)

    def test_blank_lines_skipped(self):
        text = csv_text(row(), "", row(ticket_id="T-2"))
        tickets, findings = doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(tickets), 2)
        self.assertEqual(findings, [])

    def test_malformed_row(self):
        tickets, findings = doctor.parse_csv_text(
            csv_text(row(), "T-2,Short row,only three fields"),
            AS_OF)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "malformed-row")
        self.assertEqual(findings[0].severity, "error")

    def test_duplicate_ticket_id(self):
        tickets, findings = doctor.parse_csv_text(
            csv_text(row(), row()), AS_OF)
        self.assertEqual(len(tickets), 2)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "duplicate-ticket-id")

    def test_empty_ticket_id(self):
        tickets, findings = doctor.parse_csv_text(
            csv_text(row(ticket_id="")), AS_OF)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(tickets[0]["id"], "row 2")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "empty-ticket-id")

    def test_invalid_timestamp(self):
        tickets, findings = doctor.parse_csv_text(
            csv_text(row(first_public_reply_at="not a date")),
            AS_OF)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "invalid-timestamp")

    def test_future_timestamp(self):
        tickets, findings = doctor.parse_csv_text(
            csv_text(row(created_at="2026-12-07 09:00")), AS_OF)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "future-timestamp")

    def test_invalid_count(self):
        tickets, findings = doctor.parse_csv_text(
            csv_text(row(reopen_count="abc")), AS_OF)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "invalid-count")

    def test_invalid_status(self):
        tickets, findings = doctor.parse_csv_text(
            csv_text(row(status="waiting")), AS_OF)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "invalid-status")
        self.assertEqual(tickets[0]["status"], "")

    def test_invalid_priority(self):
        tickets, findings = doctor.parse_csv_text(
            csv_text(row(priority="critical")), AS_OF)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "invalid-priority")

    def test_missing_columns_skipped(self):
        header = "ticket_id,subject,status"
        text = header + "\nT-1,Test ticket,open\n"
        tickets, findings = doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(findings, [])


class TestNoAssignee(unittest.TestCase):
    def test_unassigned_open_fails(self):
        _, findings = audit_text(row(assignee=""))
        self.assertIn("no-assignee", checks_of(findings))

    def test_assigned_passes(self):
        _, findings = audit_text(row())
        self.assertNotIn("no-assignee", checks_of(findings))

    def test_solved_without_assignee_passes(self):
        _, findings = audit_text(row(
            status="solved", assignee="",
            solved_at="2026-12-05 11:00"))
        self.assertNotIn("no-assignee", checks_of(findings))

    def test_new_without_assignee_fails(self):
        _, findings = audit_text(row(
            status="new", assignee="",
            created_at="2026-12-05 22:00",
            first_public_reply_at="",
            last_agent_reply_at=""))
        self.assertIn("no-assignee", checks_of(findings))


class TestFirstReply(unittest.TestCase):
    def test_no_reply_past_window_fails(self):
        _, findings = audit_text(row(
            first_public_reply_at="",
            last_agent_reply_at=""))
        self.assertIn("no-first-reply", checks_of(findings))

    def test_created_within_window_passes(self):
        _, findings = audit_text(row(
            created_at="2026-12-05 22:30",
            first_public_reply_at="",
            last_agent_reply_at=""))
        self.assertNotIn("no-first-reply", checks_of(findings))

    def test_exactly_four_hours_passes(self):
        _, findings = audit_text(row(
            created_at="2026-12-05 20:00",
            first_public_reply_at="2026-12-06 00:00",
            last_agent_reply_at="2026-12-06 00:00"))
        self.assertNotIn("no-first-reply", checks_of(findings))

    def test_four_hours_one_minute_fails(self):
        _, findings = audit_text(row(
            created_at="2026-12-05 19:59",
            first_public_reply_at="2026-12-06 00:00",
            last_agent_reply_at="2026-12-06 00:00"))
        self.assertIn("no-first-reply", checks_of(findings))
        message = [item.message for item in findings
                   if item.check == "no-first-reply"][0]
        self.assertIn("4 hours 1 minute", message)

    def test_reply_within_window_passes(self):
        _, findings = audit_text(row(
            created_at="2026-12-05 09:00",
            first_public_reply_at="2026-12-05 10:00"))
        self.assertNotIn("no-first-reply", checks_of(findings))

    def test_solved_ticket_skips_first_reply_check(self):
        _, findings = audit_text(row(
            status="solved", first_public_reply_at="",
            last_agent_reply_at="",
            solved_at="2026-12-05 11:00", comment_count="0"))
        self.assertNotIn("no-first-reply", checks_of(findings))

    def test_invalid_first_reply_date_skips_check(self):
        _, findings = audit_text(row(
            first_public_reply_at="not a date",
            last_agent_reply_at=""))
        self.assertNotIn("no-first-reply", checks_of(findings))
        self.assertIn("invalid-timestamp", checks_of(findings))

    def test_custom_first_reply_hours(self):
        _, findings = audit_text(
            row(first_public_reply_at="",
                last_agent_reply_at=""),
            first_reply_hours=24)
        self.assertNotIn("no-first-reply", checks_of(findings))
        _, findings = audit_text(
            row(created_at="2026-12-04 09:00",
                first_public_reply_at="",
                last_agent_reply_at=""),
            first_reply_hours=24)
        self.assertIn("no-first-reply", checks_of(findings))


class TestSolvedNoAgentReply(unittest.TestCase):
    def test_solved_zero_comments_fails(self):
        _, findings = audit_text(row(
            status="solved", first_public_reply_at="",
            last_agent_reply_at="",
            solved_at="2026-12-05 11:00", comment_count="0"))
        self.assertIn("solved-no-agent-reply",
                      checks_of(findings))

    def test_solved_with_reply_passes(self):
        _, findings = audit_text(row(
            status="solved", solved_at="2026-12-05 11:00"))
        self.assertNotIn("solved-no-agent-reply",
                         checks_of(findings))

    def test_closed_no_reply_fails(self):
        _, findings = audit_text(row(
            status="closed", first_public_reply_at="",
            last_agent_reply_at="",
            solved_at="2026-12-05 11:00",
            closed_at="2026-12-05 12:00", comment_count="2"))
        self.assertIn("solved-no-agent-reply",
                      checks_of(findings))

    def test_open_no_reply_does_not_fire(self):
        _, findings = audit_text(row(
            first_public_reply_at="",
            last_agent_reply_at=""))
        self.assertNotIn("solved-no-agent-reply",
                         checks_of(findings))


class TestReopened(unittest.TestCase):
    def test_reopen_count_fails(self):
        _, findings = audit_text(row(
            reopen_count="2", solved_at="2026-12-04 09:00"))
        self.assertIn("reopened-after-solved",
                      checks_of(findings))

    def test_reopen_count_zero_passes(self):
        _, findings = audit_text(row(reopen_count="0"))
        self.assertNotIn("reopened-after-solved",
                         checks_of(findings))

    def test_solved_date_on_open_ticket_fails(self):
        _, findings = audit_text(row(
            solved_at="2026-12-04 09:00"))
        self.assertIn("reopened-after-solved",
                      checks_of(findings))

    def test_reopened_then_solved_passes(self):
        _, findings = audit_text(row(
            status="solved", reopen_count="2",
            solved_at="2026-12-05 11:00"))
        self.assertNotIn("reopened-after-solved",
                         checks_of(findings))


class TestStuckPending(unittest.TestCase):
    def test_pending_exactly_seven_days_passes(self):
        _, findings = audit_text(row(
            status="pending", created_at="2026-11-29",
            first_public_reply_at="2026-11-29 02:00",
            last_agent_reply_at="2026-11-29 02:00"))
        self.assertNotIn("stuck-pending", checks_of(findings))

    def test_pending_eight_days_warns(self):
        _, findings = audit_text(row(
            status="pending", created_at="2026-11-28",
            first_public_reply_at="2026-11-28 02:00",
            last_agent_reply_at="2026-11-28 02:00"))
        self.assertIn("stuck-pending", checks_of(findings))
        finding = [item for item in findings
                   if item.check == "stuck-pending"][0]
        self.assertEqual(finding.severity, "warning")

    def test_open_ticket_does_not_fire(self):
        _, findings = audit_text(row(created_at="2026-11-20"))
        self.assertNotIn("stuck-pending", checks_of(findings))

    def test_custom_pending_days(self):
        _, findings = audit_text(
            row(status="pending", created_at="2026-11-28",
                first_public_reply_at="2026-11-28 02:00",
                last_agent_reply_at="2026-11-28 02:00"),
            pending_days=30)
        self.assertNotIn("stuck-pending", checks_of(findings))


class TestSolvedNotClosed(unittest.TestCase):
    def test_solved_exactly_thirty_days_passes(self):
        _, findings = audit_text(row(
            status="solved", solved_at="2026-11-06"))
        self.assertNotIn("solved-not-closed",
                         checks_of(findings))

    def test_solved_thirty_one_days_warns(self):
        _, findings = audit_text(row(
            status="solved", solved_at="2026-11-05"))
        self.assertIn("solved-not-closed", checks_of(findings))
        finding = [item for item in findings
                   if item.check == "solved-not-closed"][0]
        self.assertEqual(finding.severity, "warning")

    def test_closed_ticket_does_not_fire(self):
        _, findings = audit_text(row(
            status="closed", solved_at="2026-10-20",
            closed_at="2026-11-01"))
        self.assertNotIn("solved-not-closed",
                         checks_of(findings))

    def test_custom_stale_days(self):
        _, findings = audit_text(
            row(status="solved", solved_at="2026-11-05"),
            stale_days=60)
        self.assertNotIn("solved-not-closed",
                         checks_of(findings))


class TestNoAgentReplyOpen(unittest.TestCase):
    def test_open_eight_days_no_reply_warns(self):
        _, findings = audit_text(row(
            created_at="2026-11-25 09:00",
            first_public_reply_at="",
            last_agent_reply_at=""))
        self.assertIn("no-agent-reply-open", checks_of(findings))

    def test_open_six_days_no_reply_passes(self):
        _, findings = audit_text(row(
            created_at="2026-11-30 09:00",
            first_public_reply_at="",
            last_agent_reply_at=""))
        self.assertNotIn("no-agent-reply-open",
                         checks_of(findings))

    def test_with_first_reply_passes(self):
        _, findings = audit_text(row(created_at="2026-11-20"))
        self.assertNotIn("no-agent-reply-open",
                         checks_of(findings))


class TestRequesterEmail(unittest.TestCase):
    def test_blank_email_fails(self):
        _, findings = audit_text(row(requester_email=""))
        self.assertIn("no-requester-email", checks_of(findings))

    def test_invalid_email_fails(self):
        _, findings = audit_text(row(requester_email="bad-email"))
        self.assertIn("invalid-requester-email",
                      checks_of(findings))

    def test_valid_email_passes(self):
        _, findings = audit_text(row())
        self.assertNotIn("no-requester-email",
                         checks_of(findings))
        self.assertNotIn("invalid-requester-email",
                         checks_of(findings))


class TestEmptySubject(unittest.TestCase):
    def test_blank_subject_fails(self):
        _, findings = audit_text(row(subject=""))
        self.assertIn("empty-subject", checks_of(findings))

    def test_placeholder_subject_fails(self):
        for subject in ("No subject", "(No Subject)", "N/A",
                        "-", "untitled"):
            _, findings = audit_text(row(subject=subject))
            self.assertIn("empty-subject", checks_of(findings),
                          subject)

    def test_real_subject_passes(self):
        _, findings = audit_text(row(subject="Help with login"))
        self.assertNotIn("empty-subject", checks_of(findings))


class TestDuplicateTickets(unittest.TestCase):
    def test_same_requester_same_subject_fails(self):
        first = row(ticket_id="T-1",
                    subject="Refund request for order 4821")
        second = row(ticket_id="T-2",
                     subject="Refund request for order 4821")
        _, findings = audit_text(first, second)
        dup = [item for item in findings
               if item.check == "duplicate-ticket"]
        self.assertEqual(len(dup), 1)
        self.assertEqual(dup[0].ticket, "T-2")
        self.assertIn("T-1", dup[0].message)

    def test_case_and_punctuation_variants_flagged(self):
        first = row(ticket_id="T-1",
                    subject="Refund request for order 4821")
        second = row(ticket_id="T-2",
                     subject="REFUND REQUEST FOR ORDER 4821!")
        _, findings = audit_text(first, second)
        self.assertIn("duplicate-ticket", checks_of(findings))

    def test_distinct_subjects_pass(self):
        first = row(ticket_id="T-1", subject="Refund request")
        second = row(ticket_id="T-2", subject="Login problem")
        _, findings = audit_text(first, second)
        self.assertNotIn("duplicate-ticket", checks_of(findings))

    def test_different_requester_passes(self):
        first = row(ticket_id="T-1",
                    subject="Refund request for order 4821")
        second = row(ticket_id="T-2",
                     subject="Refund request for order 4821",
                     requester_email="omar@beta.com")
        _, findings = audit_text(first, second)
        self.assertNotIn("duplicate-ticket", checks_of(findings))

    def test_seven_days_apart_flagged(self):
        first = row(ticket_id="T-1",
                    created_at="2026-11-28 09:00",
                    first_public_reply_at="2026-11-28 10:00",
                    last_agent_reply_at="2026-11-28 10:00")
        second = row(ticket_id="T-2",
                     created_at="2026-12-05 09:00")
        _, findings = audit_text(first, second, dup_days=7)
        self.assertIn("duplicate-ticket", checks_of(findings))

    def test_eight_days_apart_passes(self):
        first = row(ticket_id="T-1",
                    created_at="2026-11-27 09:00",
                    first_public_reply_at="2026-11-27 10:00",
                    last_agent_reply_at="2026-11-27 10:00")
        second = row(ticket_id="T-2",
                     created_at="2026-12-05 09:00")
        _, findings = audit_text(first, second, dup_days=7)
        self.assertNotIn("duplicate-ticket",
                         checks_of(findings))

    def test_blank_subject_not_duplicated(self):
        first = row(ticket_id="T-1", subject="")
        second = row(ticket_id="T-2", subject="")
        _, findings = audit_text(first, second)
        self.assertNotIn("duplicate-ticket", checks_of(findings))
        self.assertEqual(
            len([item for item in findings
                 if item.check == "empty-subject"]), 2)

    def test_custom_dup_days(self):
        first = row(ticket_id="T-1",
                    created_at="2026-11-28 09:00",
                    first_public_reply_at="2026-11-28 10:00",
                    last_agent_reply_at="2026-11-28 10:00")
        second = row(ticket_id="T-2",
                     created_at="2026-12-05 09:00")
        _, findings = audit_text(first, second, dup_days=3)
        self.assertNotIn("duplicate-ticket",
                         checks_of(findings))


class TestMissingDates(unittest.TestCase):
    def test_solved_no_solved_date_warns(self):
        _, findings = audit_text(row(
            status="solved", solved_at=""))
        self.assertIn("missing-solved-date", checks_of(findings))

    def test_closed_no_closed_date_warns(self):
        _, findings = audit_text(row(
            status="closed", solved_at="2026-12-05 11:00",
            closed_at=""))
        self.assertIn("missing-closed-date", checks_of(findings))

    def test_closed_no_solved_date_warns(self):
        _, findings = audit_text(row(
            status="closed", solved_at="",
            closed_at="2026-12-05 12:00"))
        self.assertIn("missing-solved-date", checks_of(findings))

    def test_invalid_solved_date_does_not_warn_missing(self):
        _, findings = audit_text(row(
            status="solved", solved_at="not a date"))
        self.assertNotIn("missing-solved-date",
                         checks_of(findings))
        self.assertIn("invalid-timestamp", checks_of(findings))


class TestSummary(unittest.TestCase):
    def test_counts_and_tables(self):
        tickets, findings = audit_text(
            row(ticket_id="T-1", subject="First ticket"),
            row(ticket_id="T-2", subject="Second ticket",
                assignee="",
                created_at="2026-12-05 22:00",
                first_public_reply_at="",
                last_agent_reply_at=""),
            row(ticket_id="T-3", subject="Third ticket",
                status="solved",
                solved_at="2026-12-05 11:00"))
        summary = doctor.summarize(tickets, findings, AS_OF)
        self.assertEqual(summary["tickets"], 3)
        self.assertEqual(summary["errors"], 1)
        self.assertEqual(summary["warnings"], 0)
        self.assertEqual(summary["no_assignee"], 1)
        self.assertEqual(summary["open_tickets"], 2)
        self.assertEqual(summary["status_counts"]["open"], 2)
        self.assertEqual(summary["status_counts"]["solved"], 1)
        self.assertEqual(summary["total_comments"], 3)
        self.assertEqual(summary["total_reopens"], 0)
        self.assertEqual(summary["busiest_assignee"]["assignee"],
                         "(unassigned)")
        self.assertEqual(summary["busiest_assignee"]["open"], 1)
        self.assertEqual(summary["busiest_group"]["group"],
                         "Support")

    def test_risk_levels(self):
        self.assertEqual(doctor.risk_level(0), "LOW")
        self.assertEqual(doctor.risk_level(3), "LOW")
        self.assertEqual(doctor.risk_level(6), "MEDIUM")
        self.assertEqual(doctor.risk_level(13), "MEDIUM")
        self.assertEqual(doctor.risk_level(20), "HIGH")

    def test_per_ticket_sorted_riskiest_first(self):
        tickets, findings = audit_text(
            row(ticket_id="T-1", subject="First ticket"),
            row(ticket_id="T-2", subject="Second ticket",
                assignee="",
                created_at="2026-12-05 22:00",
                first_public_reply_at="",
                last_agent_reply_at=""),
            row(ticket_id="T-3", subject="Third ticket",
                status="pending",
                created_at="2026-11-20",
                first_public_reply_at="2026-11-20 02:00",
                last_agent_reply_at="2026-11-20 02:00"))
        summary = doctor.summarize(tickets, findings, AS_OF)
        ordered = [entry["ticket"]
                   for entry in summary["per_ticket"]]
        self.assertEqual(ordered, ["T-2", "T-3", "T-1"])
        self.assertEqual(summary["per_ticket"][0]["score"], 10)
        self.assertEqual(summary["per_ticket"][1]["score"], 3)
        self.assertEqual(summary["per_ticket"][2]["score"], 0)

    def test_unassigned_row_in_assignee_table(self):
        tickets, findings = audit_text(
            row(ticket_id="T-1", assignee="",
                created_at="2026-12-05 22:00",
                first_public_reply_at="",
                last_agent_reply_at=""))
        summary = doctor.summarize(tickets, findings, AS_OF)
        names = [entry["assignee"]
                 for entry in summary["per_assignee"]]
        self.assertEqual(names, ["(unassigned)"])

    def test_status_counts_include_unknown(self):
        tickets, findings = audit_text(row(status="waiting"))
        summary = doctor.summarize(tickets, findings, AS_OF)
        self.assertEqual(summary["status_counts"]["unknown"], 1)


class TestOutput(unittest.TestCase):
    def test_text_output(self):
        tickets, findings = audit_text(row(assignee=""))
        summary = doctor.summarize(tickets, findings, AS_OF)
        text = doctor.render_text(tickets, findings, summary)
        self.assertIn("Tickets: 1, findings: 1, errors: 1, "
                      "warnings: 0", text)
        self.assertIn("No assignee: 1", text)
        self.assertIn("Per-ticket health table", text)
        self.assertIn("Open tickets per assignee", text)
        self.assertIn("Open tickets per group", text)
        self.assertIn("Most loaded assignee", text)

    def test_clean_text_output(self):
        tickets, findings = audit_text(row())
        summary = doctor.summarize(tickets, findings, AS_OF)
        text = doctor.render_text(tickets, findings, summary)
        self.assertIn("All tickets clean.", text)

    def test_json_output(self):
        tickets, findings = audit_text(row(assignee=""))
        summary = doctor.summarize(tickets, findings, AS_OF)
        report = json.loads(doctor.render_json(
            tickets, findings, summary))
        self.assertEqual(report["tickets"], 1)
        self.assertEqual(report["errors"], 1)
        self.assertEqual(len(report["findings"]), 1)
        self.assertEqual(report["findings"][0]["check"],
                         "no-assignee")
        self.assertEqual(report["findings"][0]["ticket"], "T-1")

    def test_finding_str(self):
        finding = doctor.Finding("T-1", "no-assignee", "error",
                                 "ticket has no assignee")
        self.assertEqual(str(finding),
                         "ERROR [no-assignee] T-1: ticket has "
                         "no assignee")


class TestCli(unittest.TestCase):
    def run_main(self, argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = doctor.main(argv)
        return code, output.getvalue()

    def test_check_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.csv")
            with open(bad, "w", encoding="utf-8") as handle:
                handle.write(csv_text(row(assignee="")))
            code, _ = self.run_main(
                [bad, "--as-of", "2026-12-06", "--check"])
            self.assertEqual(code, 1)
            code, _ = self.run_main([bad, "--as-of", "2026-12-06"])
            self.assertEqual(code, 0)
            clean = os.path.join(tmp, "clean.csv")
            with open(clean, "w", encoding="utf-8") as handle:
                handle.write(csv_text(row()))
            code, _ = self.run_main(
                [clean, "--as-of", "2026-12-06", "--check"])
            self.assertEqual(code, 0)

    def test_strict_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "warn.csv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(csv_text(row(
                    status="pending", created_at="2026-11-20",
                    first_public_reply_at="2026-11-20 02:00",
                    last_agent_reply_at="2026-11-20 02:00")))
            code, _ = self.run_main(
                [path, "--as-of", "2026-12-06", "--check"])
            self.assertEqual(code, 0)
            code, _ = self.run_main(
                [path, "--as-of", "2026-12-06", "--check",
                 "--strict"])
            self.assertEqual(code, 1)

    def test_json_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "one.csv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(csv_text(row()))
            code, text = self.run_main(
                [path, "--as-of", "2026-12-06", "--json"])
            self.assertEqual(code, 0)
            report = json.loads(text)
            self.assertEqual(report["tickets"], 1)

    def test_out_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "one.csv")
            out = os.path.join(tmp, "report.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(csv_text(row()))
            code, text = self.run_main(
                [path, "--as-of", "2026-12-06", "--out", out])
            self.assertEqual(code, 0)
            self.assertEqual(text, "")
            with open(out, encoding="utf-8") as handle:
                self.assertIn("Tickets: 1", handle.read())

    def test_stdin(self):
        text = csv_text(row())
        stdin = io.StringIO(text)
        real_stdin = sys.stdin
        sys.stdin = stdin
        try:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = doctor.main(["-", "--as-of", "2026-12-06"])
        finally:
            sys.stdin = real_stdin
        self.assertEqual(code, 0)
        self.assertIn("Tickets: 1", output.getvalue())

    def test_missing_file(self):
        code, _ = self.run_main(["no-such-file.csv"])
        self.assertEqual(code, 2)

    def test_bad_as_of(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "one.csv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(csv_text(row()))
            code, _ = self.run_main([path, "--as-of", "junk"])
            self.assertEqual(code, 2)

    def test_negative_threshold(self):
        code, _ = self.run_main(
            ["-", "--first-reply-hours", "-1"])
        self.assertEqual(code, 2)
        code, _ = self.run_main(["-", "--pending-days", "-1"])
        self.assertEqual(code, 2)
        code, _ = self.run_main(["-", "--stale-days", "-1"])
        self.assertEqual(code, 2)
        code, _ = self.run_main(["-", "--dup-days", "-1"])
        self.assertEqual(code, 2)


class TestExamples(unittest.TestCase):
    def run_example(self, name, extra=None):
        path = os.path.join(EXAMPLES, name)
        argv = [path, "--as-of", "2026-12-06"]
        if extra:
            argv.extend(extra)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = doctor.main(argv)
        return code, output.getvalue()

    def test_table_out_preserves_report_and_risk_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "table.csv")
            for name, count in (("sample.csv", 30), ("clean.csv", 5)):
                expected = self.run_example(name)
                result = self.run_example(name, ["--table-out", path])
                self.assertEqual(result, expected)
                with open(path, encoding="utf-8", newline="") as handle:
                    header, *rows = csv.reader(handle)
                self.assertEqual(header, ["ticket", "subject", "status", "priority",
                                          "assignee", "errors", "warnings", "score", "risk"])
                self.assertEqual(len(rows), count)
                if name == "sample.csv":
                    self.assertEqual(rows[0], ["T-108", "Ignored for over a week", "open",
                                               "normal", "Ana Ruiz", "1", "1", "13", "MEDIUM"])
                    self.assertEqual(rows[-1][0], "T-130")
                    scores = [int(row[7]) for row in rows]
                    self.assertEqual(scores, sorted(scores, reverse=True))

    def test_table_out_rejects_shared_report_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "report.csv")
            with contextlib.redirect_stderr(io.StringIO()):
                code, _ = self.run_example("clean.csv", ["--out", path, "--table-out", path])
            self.assertEqual(code, 2)
            self.assertFalse(os.path.exists(path))

    def test_sample(self):
        code, text = self.run_example("sample.csv")
        self.assertEqual(code, 0)
        self.assertIn("Tickets: 30, findings: 24, errors: 19, "
                      "warnings: 5", text)
        self.assertIn("No assignee: 1, no first reply: 3, "
                      "solved with no agent reply: 1, reopened "
                      "after solved: 1, stuck pending: 2, "
                      "solved not closed: 2, no agent reply "
                      "open: 1, no requester email: 1, "
                      "duplicate tickets: 2, empty subject: 2, "
                      "duplicate ticket ids: 1, malformed rows: "
                      "1, empty ticket ids: 1, invalid "
                      "timestamps: 1, future timestamps: 1, "
                      "invalid counts: 1, invalid statuses: 1, "
                      "invalid priorities: 1, invalid requester "
                      "emails: 0, missing solved dates: 0, "
                      "missing closed dates: 0", text)
        self.assertIn("Open tickets: 24", text)
        self.assertIn("Status counts: new 2, open 18, pending 3, "
                      "on-hold 1, solved 4, closed 1, unknown 1",
                      text)
        self.assertIn("Total comments across tickets: 49", text)
        self.assertIn("Total reopens across tickets: 2", text)
        self.assertIn("Most loaded assignee: Sara Kim with 11 "
                      "open tickets", text)
        self.assertIn("Busiest group: Support with 16 open "
                      "tickets", text)

    def test_sample_check_fails(self):
        code, _ = self.run_example("sample.csv",
                                   ["--check"])
        self.assertEqual(code, 1)

    def test_sample_boundaries(self):
        code, text = self.run_example("sample.csv")
        findings_text = text.split(
            "\n\nTickets:")[0]
        self.assertNotIn("[no-first-reply] T-119", findings_text)
        self.assertIn("[no-first-reply] T-120", findings_text)
        self.assertNotIn("[stuck-pending] T-121", findings_text)
        self.assertIn("[stuck-pending] T-122", findings_text)
        self.assertNotIn("[solved-not-closed] T-123",
                         findings_text)
        self.assertIn("[solved-not-closed] T-124", findings_text)
        self.assertNotIn("[no-first-reply] T-125", findings_text)
        self.assertNotIn("[duplicate-ticket] T-126",
                         findings_text)

    def test_clean(self):
        code, text = self.run_example("clean.csv")
        self.assertEqual(code, 0)
        self.assertIn("Tickets: 5, findings: 0, errors: 0, "
                      "warnings: 0", text)
        self.assertIn("All tickets clean.", text)
        self.assertIn("Total comments across tickets: 13", text)

    def test_clean_check_passes(self):
        code, _ = self.run_example("clean.csv", ["--check"])
        self.assertEqual(code, 0)

    def test_warnings_only(self):
        code, text = self.run_example("warnings-only.csv")
        self.assertEqual(code, 0)
        self.assertIn("Tickets: 3, findings: 3, errors: 0, "
                      "warnings: 3", text)
        self.assertIn("stuck pending: 1, solved not closed: 1",
                      text)
        self.assertIn("missing solved dates: 1", text)

    def test_warnings_only_check_and_strict(self):
        code, _ = self.run_example("warnings-only.csv",
                                   ["--check"])
        self.assertEqual(code, 0)
        code, _ = self.run_example("warnings-only.csv",
                                   ["--check", "--strict"])
        self.assertEqual(code, 1)

    def test_sample_json(self):
        code, text = self.run_example("sample.csv", ["--json"])
        self.assertEqual(code, 0)
        report = json.loads(text)
        self.assertEqual(report["tickets"], 30)
        self.assertEqual(report["findings"][0]["check"],
                         "invalid-count")
        self.assertEqual(len(report["per_ticket"]), 30)
        self.assertEqual(len(report["per_assignee"]), 4)
        self.assertEqual(len(report["per_group"]), 3)

    def test_first_reply_hours_variant(self):
        code, text = self.run_example(
            "sample.csv", ["--first-reply-hours", "24"])
        self.assertEqual(code, 0)
        self.assertIn("findings: 22, errors: 17, warnings: 5",
                      text)
        self.assertIn("no first reply: 1", text)

    def test_pending_days_variant(self):
        code, text = self.run_example(
            "sample.csv", ["--pending-days", "30"])
        self.assertEqual(code, 0)
        self.assertIn("findings: 21, errors: 19, warnings: 2",
                      text)
        self.assertIn("stuck pending: 0", text)
        self.assertIn("no agent reply open: 0", text)

    def test_stale_days_variant(self):
        code, text = self.run_example(
            "sample.csv", ["--stale-days", "60"])
        self.assertEqual(code, 0)
        self.assertIn("findings: 22, errors: 19, warnings: 3",
                      text)
        self.assertIn("solved not closed: 0", text)

    def test_dup_days_variant(self):
        code, text = self.run_example(
            "sample.csv", ["--dup-days", "0"])
        self.assertEqual(code, 0)
        self.assertIn("findings: 24, errors: 19, warnings: 5",
                      text)
        self.assertIn("duplicate tickets: 2", text)


if __name__ == "__main__":
    unittest.main()
