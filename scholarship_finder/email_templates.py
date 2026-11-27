"""Professional, responsive HTML and plain-text email templates for ScholarPath notifications."""

from __future__ import annotations
import html
from typing import Any


def _base_html(title: str, content: str, unsubscribe_url: str | None = None, tracking_url: str | None = None) -> str:
    unsub_section = ""
    if unsubscribe_url:
        unsub_section = f"""
        <p style="margin: 20px 0 0; font-size: 11px; color: #88998d; text-align: center;">
          You received this email because you saved or tracked this opportunity on ScholarPath.
          <br>
          <a href="{html.escape(unsubscribe_url)}" style="color: #4b6253; text-decoration: underline;">Manage notification preferences or unsubscribe</a>
        </p>
        """
    tracking_link = ""
    if tracking_url:
        tracking_link = f"""
        <div style="text-align: center; margin: 25px 0 10px;">
          <a href="{html.escape(tracking_url)}" style="background-color: #134e40; color: #ffffff; padding: 12px 24px; text-decoration: none; border-radius: 8px; font-weight: bold; font-size: 14px; display: inline-block;">
            Open Your ScholarPath Tracker →
          </a>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f6f8f5; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #173025; line-height: 1.6;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color: #f6f8f5; padding: 30px 15px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" style="max-width: 600px; background-color: #ffffff; border: 1px solid #dbe5dc; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 12px rgba(19, 78, 64, 0.05);">
          <!-- Header -->
          <tr>
            <td style="background-color: #134e40; padding: 24px 30px; text-align: left;">
              <div style="font-size: 20px; font-weight: 800; color: #ffffff; letter-spacing: -0.03em;">
                Scholar<span style="color: #a4d2b2;">Path</span>
              </div>
              <div style="font-size: 11px; color: #d4e8da; margin-top: 3px; letter-spacing: 0.08em; text-transform: uppercase;">
                Verified Scholarship Notification
              </div>
            </td>
          </tr>
          <!-- Main Content -->
          <tr>
            <td style="padding: 30px;">
              {content}
              {tracking_link}
            </td>
          </tr>
          <!-- Footer -->
          <tr>
            <td style="background-color: #fbfdfa; border-top: 1px solid #eef2ed; padding: 20px 30px; font-size: 12px; color: #627668;">
              <p style="margin: 0; font-size: 11px; line-height: 1.5;">
                <strong>Disclaimer:</strong> ScholarPath provides verified, documented information directly from official provider publications. An application opportunity is not a guarantee of an award. Always verify criteria and apply on the official provider portal.
              </p>
              {unsub_section}
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def render_deadline_reminder(
    student_name: str | None,
    scholarship: dict[str, Any],
    remaining_days: int,
    reminder_stage: str,
    application: dict[str, Any] | None = None,
    unsubscribe_url: str | None = None,
    tracking_url: str | None = None,
) -> tuple[str, str, str]:
    """Generates subject, HTML and plain-text body for a deadline reminder email."""
    name = student_name.strip() if student_name else "Student"
    s_name = scholarship.get("name") or "Scholarship Opportunity"
    s_provider = scholarship.get("provider") or "Not stated"
    s_award = scholarship.get("award_amount") or "See official source"
    s_deadline = scholarship.get("deadline") or "Not stated"
    s_app_url = scholarship.get("application_url") or scholarship.get("source_url") or ""
    s_status = (application.get("status") if application else None) or "Saved / Tracked"

    # Time remaining phrasing
    if remaining_days == 0:
        stage_desc = "Last-day reminder (Deadline is TODAY)"
        urgency_badge = "background-color: #fee2e2; color: #991b1b; border: 1px solid #f87171;"
        subject = f"URGENT: Today is the deadline for {s_name}!"
    elif remaining_days == 1:
        stage_desc = "Final reminder (1 day remaining)"
        urgency_badge = "background-color: #fef3c7; color: #92400e; border: 1px solid #fcd34d;"
        subject = f"Final Reminder: 1 day left to apply for {s_name}"
    elif remaining_days <= 7:
        stage_desc = f"Important reminder ({remaining_days} days remaining)"
        urgency_badge = "background-color: #fef3c7; color: #92400e; border: 1px solid #fcd34d;"
        subject = f"Reminder: {remaining_days} days left for {s_name}"
    else:
        stage_desc = f"Upcoming reminder ({remaining_days} days remaining)"
        urgency_badge = "background-color: #e0f2fe; color: #075985; border: 1px solid #7dd3fc;"
        subject = f"Upcoming Deadline: {s_name} closes in {remaining_days} days"

    # Eligibility summary
    eligibility_parts = []
    if scholarship.get("minimum_percentage"):
        eligibility_parts.append(f"Minimum Marks: {scholarship['minimum_percentage']}%")
    if scholarship.get("minimum_cgpa"):
        scale = scholarship.get("cgpa_scale") or 10
        eligibility_parts.append(f"Minimum CGPA: {scholarship['minimum_cgpa']}/{scale}")
    if scholarship.get("maximum_income"):
        eligibility_parts.append(f"Family Income Limit: ₹{scholarship['maximum_income']:,.0f}")
    if scholarship.get("education_levels"):
        levels = scholarship["education_levels"] if isinstance(scholarship["education_levels"], list) else [scholarship["education_levels"]]
        eligibility_parts.append(f"Education Levels: {', '.join(levels)}")
    if scholarship.get("eligible_categories"):
        cats = scholarship["eligible_categories"] if isinstance(scholarship["eligible_categories"], list) else [scholarship["eligible_categories"]]
        eligibility_parts.append(f"Social Categories: {', '.join(cats)}")
    if scholarship.get("eligible_states"):
        states = scholarship["eligible_states"] if isinstance(scholarship["eligible_states"], list) else [scholarship["eligible_states"]]
        eligibility_parts.append(f"Domicile States: {', '.join(states)}")
    if scholarship.get("eligibility_requirements"):
        eligibility_parts.append(str(scholarship["eligibility_requirements"]))

    eligibility_html = "".join(f"<li style='margin-bottom: 4px;'>{html.escape(p)}</li>" for p in eligibility_parts) if eligibility_parts else "<li>Verified according to published provider rules.</li>"
    eligibility_text = "\n".join(f"  • {p}" for p in eligibility_parts) if eligibility_parts else "  • Verified according to published provider rules."

    # Required documents
    docs = scholarship.get("required_documents") or []
    if isinstance(docs, str):
        docs = [d.strip() for d in docs.split(";") if d.strip()]
    docs_html = "".join(f"<li style='margin-bottom: 4px;'>{html.escape(d)}</li>" for d in docs) if docs else "<li>Check the official provider application link for full document requirements.</li>"
    docs_text = "\n".join(f"  • {d}" for d in docs) if docs else "  • Check official application link for document requirements."

    # Next steps
    next_steps = [
        "1. Confirm you meet all verified eligibility criteria listed above.",
        "2. Ensure all required application documents are ready.",
        "3. Complete and submit the application on the official provider portal.",
        "4. Update your application status in your ScholarPath workspace."
    ]

    html_content = f"""
    <p style="font-size: 16px; margin-top: 0;">Hello <strong>{html.escape(name)}</strong>,</p>
    <p style="font-size: 14px; color: #2e4436;">
      Your tracked scholarship application is approaching its deadline.
    </p>

    <!-- Urgency Banner -->
    <div style="margin: 20px 0; padding: 12px 16px; border-radius: 8px; font-weight: 600; font-size: 13px; {urgency_badge}">
      ⏱ {html.escape(stage_desc)}
    </div>

    <!-- Scholarship Details Card -->
    <div style="background-color: #fbfdfa; border: 1px solid #dbe5dc; border-radius: 8px; padding: 18px 20px; margin-bottom: 22px;">
      <h3 style="margin: 0 0 12px; font-size: 16px; color: #134e40;">{html.escape(s_name)}</h3>
      <table style="width: 100%; font-size: 13px; border-collapse: collapse;">
        <tr>
          <td style="padding: 4px 0; color: #627668; width: 140px;">Provider:</td>
          <td style="padding: 4px 0; font-weight: 600;">{html.escape(s_provider)}</td>
        </tr>
        <tr>
          <td style="padding: 4px 0; color: #627668;">Award Amount:</td>
          <td style="padding: 4px 0; font-weight: 600; color: #0d6e49;">{html.escape(str(s_award))}</td>
        </tr>
        <tr>
          <td style="padding: 4px 0; color: #627668;">Application Deadline:</td>
          <td style="padding: 4px 0; font-weight: 700; color: #b91c1c;">{html.escape(str(s_deadline))}</td>
        </tr>
        <tr>
          <td style="padding: 4px 0; color: #627668;">Time Remaining:</td>
          <td style="padding: 4px 0; font-weight: 700;">{remaining_days} day(s)</td>
        </tr>
        <tr>
          <td style="padding: 4px 0; color: #627668;">Your Current Status:</td>
          <td style="padding: 4px 0; font-weight: 600;">{html.escape(s_status)}</td>
        </tr>
      </table>
    </div>

    <!-- Eligibility -->
    <h4 style="margin: 20px 0 8px; font-size: 14px; color: #134e40;">Verified Eligibility Requirements</h4>
    <ul style="margin: 0 0 18px 20px; padding: 0; font-size: 13px; color: #32473a;">
      {eligibility_html}
    </ul>

    <!-- Required Documents -->
    <h4 style="margin: 20px 0 8px; font-size: 14px; color: #134e40;">Required Documents</h4>
    <ul style="margin: 0 0 20px 20px; padding: 0; font-size: 13px; color: #32473a;">
      {docs_html}
    </ul>

    <!-- Recommended Next Steps -->
    <h4 style="margin: 20px 0 8px; font-size: 14px; color: #134e40;">Recommended Next Steps</h4>
    <div style="background-color: #f1f6f1; border-radius: 8px; padding: 14px 18px; font-size: 13px; color: #1c3527; margin-bottom: 22px;">
      {'<br>'.join(html.escape(s) for s in next_steps)}
    </div>

    {f'''
    <div style="text-align: center; margin: 20px 0;">
      <a href="{html.escape(s_app_url)}" style="background-color: #0d6e49; color: #ffffff; padding: 11px 22px; text-decoration: none; border-radius: 6px; font-weight: bold; font-size: 13px; display: inline-block;">
        Apply on Official Provider Website ↗
      </a>
    </div>
    ''' if s_app_url else ''}
    """

    html_email = _base_html(subject, html_content, unsubscribe_url, tracking_url)

    text_email = f"""ScholarPath — Deadline Reminder

Hello {name},

Your tracked scholarship application is approaching its deadline.

Stage: {stage_desc}

SCHOLARSHIP DETAILS:
• Scholarship: {s_name}
• Provider: {s_provider}
• Award Amount: {s_award}
• Deadline: {s_deadline} ({remaining_days} days remaining)
• Current Tracking Status: {s_status}

VERIFIED ELIGIBILITY:
{eligibility_text}

REQUIRED DOCUMENTS:
{docs_text}

RECOMMENDED NEXT STEPS:
{chr(10).join(next_steps)}

{f'Apply here: {s_app_url}' if s_app_url else ''}
{f'Track your application: {tracking_url}' if tracking_url else ''}

Do not wait until the final day! Confirm all requirements with the provider.

Regards,
The ScholarPath Team

{f'Unsubscribe: {unsubscribe_url}' if unsubscribe_url else ''}
"""
    return subject, html_email, text_email



def render_status_update(
    student_name: str | None,
    scholarship: dict[str, Any],
    previous_status: str,
    new_status: str,
    remarks: str | None = None,
    next_action: str | None = None,
    unsubscribe_url: str | None = None,
    tracking_url: str | None = None,
) -> tuple[str, str, str]:
    """Generates email for when an application's tracking status changes."""
    name = student_name.strip() if student_name else "Student"
    s_name = scholarship.get("name") or "Tracked Scholarship"
    subject = f"Application Status Update: {s_name} is now '{new_status}'"

    # Status-specific action advice
    status_advice = {
        "Submitted": "Your application has been marked as submitted! Keep copies of all submission acknowledgements and reference numbers.",
        "Under Verification": "The provider or reviewing committee is verifying candidate documentation.",
        "Under review": "Your application is currently under formal committee review.",
        "Shortlisted": "Congratulations! You have been shortlisted for this opportunity. Review any upcoming interview or additional documentation requirements.",
        "Selected": "Congratulations! You have been selected for this award. Verify official onboarding or award disbursement instructions directly with the provider.",
        "Awarded": "Congratulations on receiving this scholarship award! Check the provider portal for disbursement schedules and compliance requirements.",
        "Rejected": "Your application for this opportunity was not successful. We encourage you to explore other verified opportunities matching your profile in ScholarPath.",
        "Withdrawn": "This application has been marked as withdrawn from active tracking."
    }
    advice = status_advice.get(new_status, "Review your updated status and keep your tracking details current in ScholarPath.")

    html_content = f"""
    <p style="font-size: 16px; margin-top: 0;">Hello <strong>{html.escape(name)}</strong>,</p>
    <p style="font-size: 14px; color: #2e4436;">
      There is an update to your scholarship tracking status for <strong>{html.escape(s_name)}</strong>.
    </p>

    <!-- Status Change Block -->
    <div style="background-color: #fbfdfa; border: 1px solid #dbe5dc; border-radius: 8px; padding: 18px 20px; margin: 20px 0;">
      <table style="width: 100%; font-size: 14px; border-collapse: collapse;">
        <tr>
          <td style="padding: 6px 0; color: #627668; width: 140px;">Previous Status:</td>
          <td style="padding: 6px 0; font-weight: 500; color: #666666;">{html.escape(previous_status)}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668;">New Status:</td>
          <td style="padding: 6px 0; font-weight: 700; color: #134e40; font-size: 15px;">{html.escape(new_status)}</td>
        </tr>
        {f'''
        <tr>
          <td style="padding: 6px 0; color: #627668;">Notes / Remarks:</td>
          <td style="padding: 6px 0; font-style: italic;">{html.escape(remarks)}</td>
        </tr>
        ''' if remarks else ''}
        {f'''
        <tr>
          <td style="padding: 6px 0; color: #627668;">Next Recommended Action:</td>
          <td style="padding: 6px 0; font-weight: 600; color: #0d6e49;">{html.escape(next_action)}</td>
        </tr>
        ''' if next_action else ''}
      </table>
    </div>

    <div style="background-color: #f1f6f1; border-left: 4px solid #134e40; padding: 14px 18px; font-size: 13px; color: #1c3527; margin-bottom: 22px;">
      <strong>Note:</strong> {html.escape(advice)}
    </div>
    """

    html_email = _base_html(subject, html_content, unsubscribe_url, tracking_url)

    text_email = f"""ScholarPath — Application Status Update

Hello {name},

There is an update to your scholarship tracking status:

Scholarship: {s_name}
Previous Status: {previous_status}
New Status: {new_status}
{f'Notes: {remarks}' if remarks else ''}
{f'Next Action: {next_action}' if next_action else ''}

Guidance:
{advice}

{f'View your tracker: {tracking_url}' if tracking_url else ''}

Regards,
The ScholarPath Team

{f'Unsubscribe: {unsubscribe_url}' if unsubscribe_url else ''}
"""
    return subject, html_email, text_email


def _format_eligibility_summary(scholarship: dict[str, Any]) -> str:
    parts = []
    if scholarship.get("education_levels"):
        levels = scholarship["education_levels"]
        parts.append(f"Education: {', '.join(levels) if isinstance(levels, list) else levels}")
    if scholarship.get("eligible_courses"):
        courses = scholarship["eligible_courses"]
        parts.append(f"Courses: {', '.join(courses) if isinstance(courses, list) else courses}")
    if scholarship.get("minimum_percentage"):
        parts.append(f"Min Academic: {scholarship['minimum_percentage']}%")
    elif scholarship.get("minimum_cgpa"):
        scale = scholarship.get("cgpa_scale") or 10
        parts.append(f"Min CGPA: {scholarship['minimum_cgpa']}/{scale}")
    if scholarship.get("maximum_income"):
        parts.append(f"Max Family Income: INR {scholarship['maximum_income']:,}")
    if scholarship.get("eligible_categories"):
        cats = scholarship["eligible_categories"]
        parts.append(f"Categories: {', '.join(cats) if isinstance(cats, list) else cats}")
    if scholarship.get("gender") and str(scholarship.get("gender")).lower() not in ("all", "any"):
        parts.append(f"Gender: {scholarship['gender']}")
    if scholarship.get("eligible_states"):
        states = scholarship["eligible_states"]
        parts.append(f"States: {', '.join(states) if isinstance(states, list) else states}")
    
    if parts:
        return "; ".join(parts)
    if scholarship.get("eligibility_summary"):
        return str(scholarship["eligibility_summary"])
    if scholarship.get("eligibility"):
        return str(scholarship["eligibility"])
    return "Not provided"


def _format_required_documents(scholarship: dict[str, Any]) -> str:
    docs = scholarship.get("required_documents") or scholarship.get("documents")
    if not docs:
        return "Not provided"
    if isinstance(docs, list):
        return ", ".join(str(d) for d in docs) if docs else "Not provided"
    return str(docs)


def _format_verification_status(scholarship: dict[str, Any]) -> str:
    status = scholarship.get("record_status") or scholarship.get("verification_status")
    if status == "verified":
        return "Verified (Independently Reviewed)"
    elif status:
        return str(status).title()
    return "Verified"




def render_new_match(
    student_name: str | None,
    scholarship: dict[str, Any],
    match_reasons: list[str] | None = None,
    unsubscribe_url: str | None = None,
    tracking_url: str | None = None,
) -> tuple[str, str, str]:
    """Generates email when a new verified opportunity matches student profile."""
    name = student_name.strip() if student_name else "Student"
    s_name = scholarship.get("name") or "New Verified Opportunity"
    s_provider = scholarship.get("provider") or "Not stated"
    s_award = scholarship.get("award_amount") or "See official source"
    s_deadline = scholarship.get("deadline") or "Not stated"
    s_app_url = scholarship.get("application_url") or scholarship.get("source_url") or ""

    subject = f"New Matching Scholarship: {s_name} is now available"

    reasons = match_reasons or ["Matches your verified academic, domicile, and profile criteria."]
    reasons_html = "".join(f"<li style='margin-bottom: 4px;'>{html.escape(r)}</li>" for r in reasons)
    reasons_text = "\n".join(f"  • {r}" for r in reasons)

    html_content = f"""
    <p style="font-size: 16px; margin-top: 0;">Hello <strong>{html.escape(name)}</strong>,</p>
    <p style="font-size: 14px; color: #2e4436;">
      A new independently verified scholarship opportunity has been published to the ScholarPath catalogue and matches your academic profile.
    </p>

    <!-- Scholarship Card -->
    <div style="background-color: #fbfdfa; border: 1px solid #dbe5dc; border-radius: 8px; padding: 18px 20px; margin: 20px 0;">
      <h3 style="margin: 0 0 12px; font-size: 16px; color: #134e40;">{html.escape(s_name)}</h3>
      <table style="width: 100%; font-size: 13px; border-collapse: collapse;">
        <tr>
          <td style="padding: 4px 0; color: #627668; width: 140px;">Provider:</td>
          <td style="padding: 4px 0; font-weight: 600;">{html.escape(s_provider)}</td>
        </tr>
        <tr>
          <td style="padding: 4px 0; color: #627668;">Award Amount:</td>
          <td style="padding: 4px 0; font-weight: 600; color: #0d6e49;">{html.escape(str(s_award))}</td>
        </tr>
        <tr>
          <td style="padding: 4px 0; color: #627668;">Application Deadline:</td>
          <td style="padding: 4px 0; font-weight: 700; color: #b91c1c;">{html.escape(str(s_deadline))}</td>
        </tr>
      </table>
    </div>

    <!-- Match Reasons -->
    <h4 style="margin: 20px 0 8px; font-size: 14px; color: #134e40;">Why You Matched</h4>
    <ul style="margin: 0 0 20px 20px; padding: 0; font-size: 13px; color: #32473a;">
      {reasons_html}
    </ul>

    <div style="background-color: #f1f6f1; border-radius: 8px; padding: 14px 18px; font-size: 13px; color: #1c3527; margin-bottom: 22px;">
      <strong>Note:</strong> Confirmed eligibility was checked against official provider publication criteria. Always review full provider documentation before applying.
    </div>

    {f'''
    <div style="text-align: center; margin: 20px 0;">
      <a href="{html.escape(s_app_url)}" style="background-color: #0d6e49; color: #ffffff; padding: 11px 22px; text-decoration: none; border-radius: 6px; font-weight: bold; font-size: 13px; display: inline-block;">
        View Official Details ↗
      </a>
    </div>
    ''' if s_app_url else ''}
    """

    html_email = _base_html(subject, html_content, unsubscribe_url, tracking_url)

    text_email = f"""ScholarPath — New Matching Scholarship

Hello {name},

A new verified scholarship matching your profile has been published:

• Scholarship: {s_name}
• Provider: {s_provider}
• Award: {s_award}
• Deadline: {s_deadline}

MATCH REASONS:
{reasons_text}

{f'View official link: {s_app_url}' if s_app_url else ''}
{f'Explore in ScholarPath: {tracking_url}' if tracking_url else ''}

Regards,
The ScholarPath Team

{f'Unsubscribe: {unsubscribe_url}' if unsubscribe_url else ''}
"""
    return subject, html_email, text_email


def _format_eligibility_summary(scholarship: dict[str, Any]) -> str:
    parts = []
    if scholarship.get("education_levels"):
        levels = scholarship["education_levels"]
        parts.append(f"Education: {', '.join(levels) if isinstance(levels, list) else levels}")
    if scholarship.get("eligible_courses"):
        courses = scholarship["eligible_courses"]
        parts.append(f"Courses: {', '.join(courses) if isinstance(courses, list) else courses}")
    if scholarship.get("minimum_percentage"):
        parts.append(f"Min Academic: {scholarship['minimum_percentage']}%")
    elif scholarship.get("minimum_cgpa"):
        scale = scholarship.get("cgpa_scale") or 10
        parts.append(f"Min CGPA: {scholarship['minimum_cgpa']}/{scale}")
    if scholarship.get("maximum_income"):
        parts.append(f"Max Family Income: INR {scholarship['maximum_income']:,}")
    if scholarship.get("eligible_categories"):
        cats = scholarship["eligible_categories"]
        parts.append(f"Categories: {', '.join(cats) if isinstance(cats, list) else cats}")
    if scholarship.get("gender") and str(scholarship.get("gender")).lower() not in ("all", "any"):
        parts.append(f"Gender: {scholarship['gender']}")
    if scholarship.get("eligible_states"):
        states = scholarship["eligible_states"]
        parts.append(f"States: {', '.join(states) if isinstance(states, list) else states}")
    
    if parts:
        return "; ".join(parts)
    if scholarship.get("eligibility_summary"):
        return str(scholarship["eligibility_summary"])
    if scholarship.get("eligibility"):
        return str(scholarship["eligibility"])
    return "Not provided"


def _format_required_documents(scholarship: dict[str, Any]) -> str:
    docs = scholarship.get("required_documents") or scholarship.get("documents")
    if not docs:
        return "Not provided"
    if isinstance(docs, list):
        return ", ".join(str(d) for d in docs) if docs else "Not provided"
    return str(docs)


def _format_verification_status(scholarship: dict[str, Any]) -> str:
    status = scholarship.get("record_status") or scholarship.get("verification_status")
    if status == "verified":
        return "Verified (Independently Reviewed)"
    elif status:
        return str(status).title()
    return "Verified"




def render_submission_confirm(
    student_name: str | None,
    scholarship: dict[str, Any],
    submission_date: str | None,
    next_action: str | None = None,
    unsubscribe_url: str | None = None,
    tracking_url: str | None = None,
) -> tuple[str, str, str]:
    """Generates confirmation email when student records submission of an application."""
    name = student_name.strip() if student_name else "Student"
    s_name = scholarship.get("name") or "Scholarship Application"
    subject = f"Application Submission Recorded: {s_name}"

    html_content = f"""
    <p style="font-size: 16px; margin-top: 0;">Hello <strong>{html.escape(name)}</strong>,</p>
    <p style="font-size: 14px; color: #2e4436;">
      You have successfully marked your application for <strong>{html.escape(s_name)}</strong> as <strong>Submitted</strong> in your ScholarPath workspace.
    </p>

    <div style="background-color: #fbfdfa; border: 1px solid #dbe5dc; border-radius: 8px; padding: 18px 20px; margin: 20px 0;">
      <table style="width: 100%; font-size: 14px; border-collapse: collapse;">
        <tr>
          <td style="padding: 6px 0; color: #627668; width: 140px;">Recorded Date:</td>
          <td style="padding: 6px 0; font-weight: 600;">{html.escape(submission_date or 'Today')}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668;">Status:</td>
          <td style="padding: 6px 0; font-weight: 700; color: #0d6e49;">Application Submitted</td>
        </tr>
        {f'''
        <tr>
          <td style="padding: 6px 0; color: #627668;">Next Action:</td>
          <td style="padding: 6px 0; font-weight: 600;">{html.escape(next_action)}</td>
        </tr>
        ''' if next_action else ''}
      </table>
    </div>

    <p style="font-size: 13px; color: #41594a;">
      Make sure to store your provider application number, confirmation receipt, and submitted files in a secure location.
    </p>
    """

    html_email = _base_html(subject, html_content, unsubscribe_url, tracking_url)

    text_email = f"""ScholarPath — Application Submission Recorded

Hello {name},

You have marked your application for {s_name} as Submitted.

Submission Date: {submission_date or 'Today'}
Status: Application Submitted
{f'Next Action: {next_action}' if next_action else ''}

Save all provider receipts and confirmation numbers.

{f'View your tracking dashboard: {tracking_url}' if tracking_url else ''}

Regards,
The ScholarPath Team
"""
    return subject, html_email, text_email


def render_deadline_change(
    student_name: str | None,
    scholarship: dict[str, Any],
    previous_deadline: str | None,
    new_deadline: str | None,
    remaining_days: int | None = None,
    change_reason: str | None = None,
    unsubscribe_url: str | None = None,
    tracking_url: str | None = None,
    official_url: str | None = None,
) -> tuple[str, str, str]:
    """Generates subject, HTML and plain-text body for a scholarship deadline change notice."""
    name = student_name.strip() if student_name else "Student"
    s_name = scholarship.get("name") or "Scholarship Opportunity"
    s_provider = scholarship.get("provider") or "Not provided"
    prev_d = previous_deadline or "Not stated"
    new_d = new_deadline or "Not stated"
    reason = change_reason or "Official application timeline extension by provider."
    app_url = official_url or scholarship.get("application_url") or scholarship.get("source_url") or ""

    subject = f"Important Deadline Update: {s_name} — ScholarPath"

    days_str = f"{remaining_days} day(s) remaining" if remaining_days is not None else "Please check official portal"

    html_content = f"""
    <p style="font-size: 16px; margin-top: 0;">Hello <strong>{html.escape(name)}</strong>,</p>
    <p style="font-size: 14px; color: #2e4436;">
      An important deadline update has been published for a scholarship you have saved or tracked in ScholarPath.
    </p>

    <!-- Deadline Change Card -->
    <div style="background-color: #fbfdfa; border: 1px solid #dbe5dc; border-radius: 8px; padding: 20px; margin: 20px 0;">
      <h3 style="margin-top: 0; margin-bottom: 12px; font-size: 15px; color: #134e40;">
        {html.escape(s_name)}
      </h3>
      <table style="width: 100%; font-size: 13px; border-collapse: collapse;">
        <tr>
          <td style="padding: 6px 0; color: #627668; width: 160px;">Provider:</td>
          <td style="padding: 6px 0; font-weight: 600;">{html.escape(s_provider)}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668;">Previous Deadline:</td>
          <td style="padding: 6px 0; color: #666666; text-decoration: line-through;">{html.escape(str(prev_d))}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668;">New Deadline:</td>
          <td style="padding: 6px 0; font-weight: 700; color: #b91c1c; font-size: 14px;">{html.escape(str(new_d))}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668;">Time Remaining:</td>
          <td style="padding: 6px 0; font-weight: 600; color: #0d6e49;">{html.escape(days_str)}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668;">Update Reason:</td>
          <td style="padding: 6px 0; font-style: italic;">{html.escape(reason)}</td>
        </tr>
      </table>
    </div>

    <!-- Recommended Next Steps -->
    <div style="background-color: #f6f9f7; border-radius: 8px; padding: 16px 20px; margin: 20px 0;">
      <h4 style="margin-top: 0; margin-bottom: 8px; font-size: 13px; color: #134e40; text-transform: uppercase;">
        Recommended Next Steps
      </h4>
      <ol style="margin: 0; padding-left: 20px; font-size: 13px; color: #2e4436; line-height: 1.8;">
        <li>Note the updated deadline in your personal calendar.</li>
        <li>Finalize and review any pending required documents.</li>
        <li>Submit your application on the official provider portal before the new closing date.</li>
      </ol>
    </div>

    <!-- Action Buttons -->
    <div style="text-align: center; margin: 25px 0 10px;">
      {f'''
      <a href="{html.escape(app_url)}" style="background-color: #0d6e49; color: #ffffff; padding: 11px 22px; text-decoration: none; border-radius: 6px; font-weight: bold; font-size: 13px; display: inline-block; margin: 4px;">
        Open Official Provider Website ↗
      </a>
      ''' if app_url else ''}
      {f'''
      <a href="{html.escape(tracking_url)}" style="background-color: #134e40; color: #ffffff; padding: 11px 22px; text-decoration: none; border-radius: 6px; font-weight: bold; font-size: 13px; display: inline-block; margin: 4px;">
        Open Your ScholarPath Tracker →
      </a>
      ''' if tracking_url else ''}
    </div>
    """

    html_email = _base_html(subject, html_content, unsubscribe_url, tracking_url=None)

    text_email = f"""ScholarPath — Important Deadline Update

Hello {name},

The application deadline for {s_name} has been updated:

• Provider: {s_provider}
• Previous Deadline: {prev_d}
• New Deadline: {new_d} ({days_str})
• Reason: {reason}

RECOMMENDED NEXT STEPS:
1. Note the updated deadline in your personal calendar.
2. Finalize and review any pending required documents.
3. Submit your application on the official provider portal before the new closing date.

{f'Official Provider Website: {app_url}' if app_url else ''}
{f'Track in ScholarPath: {tracking_url}' if tracking_url else ''}

Regards,
The ScholarPath Team

{f'Unsubscribe: {unsubscribe_url}' if unsubscribe_url else ''}
"""
    return subject, html_email, text_email


def _format_eligibility_summary(scholarship: dict[str, Any]) -> str:
    parts = []
    if scholarship.get("education_levels"):
        levels = scholarship["education_levels"]
        parts.append(f"Education: {', '.join(levels) if isinstance(levels, list) else levels}")
    if scholarship.get("eligible_courses"):
        courses = scholarship["eligible_courses"]
        parts.append(f"Courses: {', '.join(courses) if isinstance(courses, list) else courses}")
    if scholarship.get("minimum_percentage"):
        parts.append(f"Min Academic: {scholarship['minimum_percentage']}%")
    elif scholarship.get("minimum_cgpa"):
        scale = scholarship.get("cgpa_scale") or 10
        parts.append(f"Min CGPA: {scholarship['minimum_cgpa']}/{scale}")
    if scholarship.get("maximum_income"):
        parts.append(f"Max Family Income: INR {scholarship['maximum_income']:,}")
    if scholarship.get("eligible_categories"):
        cats = scholarship["eligible_categories"]
        parts.append(f"Categories: {', '.join(cats) if isinstance(cats, list) else cats}")
    if scholarship.get("gender") and str(scholarship.get("gender")).lower() not in ("all", "any"):
        parts.append(f"Gender: {scholarship['gender']}")
    if scholarship.get("eligible_states"):
        states = scholarship["eligible_states"]
        parts.append(f"States: {', '.join(states) if isinstance(states, list) else states}")
    
    if parts:
        return "; ".join(parts)
    if scholarship.get("eligibility_summary"):
        return str(scholarship["eligibility_summary"])
    if scholarship.get("eligibility"):
        return str(scholarship["eligibility"])
    return "Not provided"


def _format_required_documents(scholarship: dict[str, Any]) -> str:
    docs = scholarship.get("required_documents") or scholarship.get("documents")
    if not docs:
        return "Not provided"
    if isinstance(docs, list):
        return ", ".join(str(d) for d in docs) if docs else "Not provided"
    return str(docs)


def _format_verification_status(scholarship: dict[str, Any]) -> str:
    status = scholarship.get("record_status") or scholarship.get("verification_status")
    if status == "verified":
        return "Verified (Independently Reviewed)"
    elif status:
        return str(status).title()
    return "Verified"




def _format_eligibility_summary(scholarship: dict[str, Any]) -> str:
    parts = []
    if scholarship.get("education_levels"):
        levels = scholarship["education_levels"]
        parts.append(f"Education: {', '.join(levels) if isinstance(levels, list) else levels}")
    if scholarship.get("eligible_courses"):
        courses = scholarship["eligible_courses"]
        parts.append(f"Courses: {', '.join(courses) if isinstance(courses, list) else courses}")
    if scholarship.get("minimum_percentage"):
        parts.append(f"Min Academic: {scholarship['minimum_percentage']}%")
    elif scholarship.get("minimum_cgpa"):
        scale = scholarship.get("cgpa_scale") or 10
        parts.append(f"Min CGPA: {scholarship['minimum_cgpa']}/{scale}")
    if scholarship.get("maximum_income"):
        parts.append(f"Max Family Income: INR {scholarship['maximum_income']:,}")
    if scholarship.get("eligible_categories"):
        cats = scholarship["eligible_categories"]
        parts.append(f"Categories: {', '.join(cats) if isinstance(cats, list) else cats}")
    if scholarship.get("gender") and str(scholarship.get("gender")).lower() not in ("all", "any"):
        parts.append(f"Gender: {scholarship['gender']}")
    if scholarship.get("eligible_states"):
        states = scholarship["eligible_states"]
        parts.append(f"States: {', '.join(states) if isinstance(states, list) else states}")
    
    if parts:
        return "; ".join(parts)
    if scholarship.get("eligibility_summary"):
        return str(scholarship["eligibility_summary"])
    if scholarship.get("eligibility"):
        return str(scholarship["eligibility"])
    return "Not provided"


def _format_required_documents(scholarship: dict[str, Any]) -> str:
    docs = scholarship.get("required_documents") or scholarship.get("documents")
    if not docs:
        return "Not provided"
    if isinstance(docs, list):
        return ", ".join(str(d) for d in docs) if docs else "Not provided"
    return str(docs)


def _format_verification_status(scholarship: dict[str, Any]) -> str:
    status = scholarship.get("record_status") or scholarship.get("verification_status")
    if status == "verified":
        return "Verified (Independently Reviewed)"
    elif status:
        return str(status).title()
    return "Verified"




def render_saved_scholarship_confirmation(
    student_name: str | None,
    scholarship: dict[str, Any],
    unsubscribe_url: str | None = None,
    tracking_url: str | None = None,
    details_url: str | None = None,
    official_url: str | None = None,
    saved_url: str | None = None,
) -> tuple[str, str, str]:
    """Generates subject, HTML and plain-text body for a saved scholarship confirmation email."""
    name = student_name.strip() if student_name else "Student"
    s_name = scholarship.get("name") or "Not provided"
    s_provider = scholarship.get("provider") or "Not provided"
    s_award = scholarship.get("award_amount") or scholarship.get("amount") or "Not provided"
    s_opening = scholarship.get("opening_date") or "Not provided"
    s_deadline = scholarship.get("deadline") or "Not provided"
    s_eligibility = _format_eligibility_summary(scholarship)
    s_docs = _format_required_documents(scholarship)
    s_verif_status = _format_verification_status(scholarship)

    s_app_url = official_url or scholarship.get("application_url") or scholarship.get("source_url") or ""
    s_details_url = details_url or tracking_url or ""
    s_saved_url = saved_url or tracking_url or ""

    subject = "Your Scholarship Has Been Saved — ScholarPath"

    html_content = f"""
    <p style="font-size: 16px; margin-top: 0;">Hello <strong>{html.escape(name)}</strong>,</p>
    <p style="font-size: 14px; color: #2e4436;">
      Great news! You have successfully saved a scholarship to your ScholarPath account.
    </p>

    <!-- Scholarship Details Card -->
    <div style="background-color: #fbfdfa; border: 1px solid #dbe5dc; border-radius: 8px; padding: 20px; margin: 20px 0;">
      <h3 style="margin-top: 0; margin-bottom: 14px; font-size: 15px; color: #134e40; text-transform: uppercase; letter-spacing: 0.05em; border-bottom: 1px solid #eef2ed; padding-bottom: 8px;">
        SCHOLARSHIP DETAILS
      </h3>
      <table style="width: 100%; font-size: 13px; border-collapse: collapse;">
        <tr>
          <td style="padding: 6px 0; color: #627668; width: 170px; vertical-align: top;">Scholarship Name:</td>
          <td style="padding: 6px 0; font-weight: 700; color: #134e40;">{html.escape(s_name)}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668; vertical-align: top;">Provider:</td>
          <td style="padding: 6px 0; font-weight: 600;">{html.escape(s_provider)}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668; vertical-align: top;">Award Amount:</td>
          <td style="padding: 6px 0; font-weight: 600; color: #0d6e49;">{html.escape(str(s_award))}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668; vertical-align: top;">Application Opening Date:</td>
          <td style="padding: 6px 0;">{html.escape(str(s_opening))}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668; vertical-align: top;">Application Deadline:</td>
          <td style="padding: 6px 0; font-weight: 600; color: #b91c1c;">{html.escape(str(s_deadline))}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668; vertical-align: top;">Eligibility Summary:</td>
          <td style="padding: 6px 0;">{html.escape(s_eligibility)}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668; vertical-align: top;">Required Documents:</td>
          <td style="padding: 6px 0;">{html.escape(s_docs)}</td>
        </tr>
        <tr>
          <td style="padding: 6px 0; color: #627668; vertical-align: top;">Scholarship Verification Status:</td>
          <td style="padding: 6px 0; font-weight: 600; color: #1e6b52;">{html.escape(s_verif_status)}</td>
        </tr>
      </table>
    </div>

    <!-- Next Steps Card -->
    <div style="background-color: #f6f9f7; border-radius: 8px; padding: 18px 20px; margin: 20px 0;">
      <h4 style="margin-top: 0; margin-bottom: 10px; font-size: 14px; color: #134e40; text-transform: uppercase; letter-spacing: 0.04em;">
        YOUR NEXT STEPS
      </h4>
      <ol style="margin: 0; padding-left: 20px; font-size: 13px; color: #2e4436; line-height: 1.8;">
        <li>Review the eligibility criteria.</li>
        <li>Prepare the required documents.</li>
        <li>Check the official scholarship application page.</li>
        <li>Track your application through ScholarPath.</li>
        <li>Apply before the deadline.</li>
      </ol>
    </div>

    <!-- Action Buttons -->
    <div style="text-align: center; margin: 28px 0 10px;">
      {f'''
      <a href="{html.escape(s_details_url)}" style="background-color: #134e40; color: #ffffff; padding: 10px 18px; text-decoration: none; border-radius: 6px; font-weight: 600; font-size: 13px; display: inline-block; margin: 4px;">
        View Scholarship Details
      </a>
      ''' if s_details_url else ''}
      {f'''
      <a href="{html.escape(s_app_url)}" style="background-color: #0d6e49; color: #ffffff; padding: 10px 18px; text-decoration: none; border-radius: 6px; font-weight: 600; font-size: 13px; display: inline-block; margin: 4px;">
        Open Official Application Website ↗
      </a>
      ''' if s_app_url else ''}
      {f'''
      <a href="{html.escape(s_saved_url)}" style="background-color: #e5ede7; color: #134e40; padding: 10px 18px; text-decoration: none; border-radius: 6px; font-weight: 600; font-size: 13px; display: inline-block; margin: 4px; border: 1px solid #c7d8cc;">
        Open My Saved Scholarships
      </a>
      ''' if s_saved_url else ''}
    </div>

    <p style="font-size: 13px; color: #4b6253; margin-top: 25px;">
      ScholarPath Team
    </p>
    """

    html_email = _base_html(subject, html_content, unsubscribe_url, tracking_url=None)

    text_email = f"""Hello {name},

Great news! You have successfully saved a scholarship to your ScholarPath account.

SCHOLARSHIP DETAILS

- Scholarship Name: {s_name}
- Provider: {s_provider}
- Award Amount: {s_award}
- Application Opening Date: {s_opening}
- Application Deadline: {s_deadline}
- Eligibility Summary: {s_eligibility}
- Required Documents: {s_docs}
- Scholarship Verification Status: {s_verif_status}

YOUR NEXT STEPS

1. Review the eligibility criteria.
2. Prepare the required documents.
3. Check the official scholarship application page.
4. Track your application through ScholarPath.
5. Apply before the deadline.

Links:
{f'- View Scholarship Details: {s_details_url}' if s_details_url else ''}
{f'- Open Official Application Website: {s_app_url}' if s_app_url else ''}
{f'- Open My Saved Scholarships: {s_saved_url}' if s_saved_url else ''}

ScholarPath Team
"""
    return subject, html_email, text_email


def render_registration_confirmation(
    student_name: str | None,
    registered_email: str,
    login_url: str | None = None,
    preferences_url: str | None = None,
    explore_url: str | None = None,
) -> tuple[str, str, str]:
    """Generates subject, HTML and plain-text body for a successful account registration confirmation."""
    name = student_name.strip() if student_name else "Student"
    subject = "Welcome to ScholarPath — Your Account is Ready"

    login_link = login_url or "http://127.0.0.1:5001/auth"
    pref_link = preferences_url or "http://127.0.0.1:5001/#tracking"
    browse_link = explore_url or "http://127.0.0.1:5001/#explore"

    html_content = f"""
    <p style="font-size: 16px; margin-top: 0;">Welcome, <strong>{html.escape(name)}</strong>!</p>
    <p style="font-size: 14px; color: #2e4436;">
      Your ScholarPath account has been successfully created. You can now discover, track, and receive automated reminders for verified scholarship opportunities across India.
    </p>

    <!-- Account Details Box -->
    <div style="background-color: #fbfdfa; border: 1px solid #dbe5dc; border-radius: 8px; padding: 18px 20px; margin: 20px 0;">
      <h3 style="margin-top: 0; margin-bottom: 12px; font-size: 14px; color: #134e40; text-transform: uppercase; letter-spacing: 0.05em; border-bottom: 1px solid #eef2ed; padding-bottom: 6px;">
        ACCOUNT INFORMATION
      </h3>
      <table style="width: 100%; font-size: 13px; border-collapse: collapse;">
        <tr>
          <td style="padding: 5px 0; color: #627668; width: 160px;">Registered Email:</td>
          <td style="padding: 5px 0; font-weight: 700; color: #134e40;">{html.escape(registered_email)}</td>
        </tr>
        <tr>
          <td style="padding: 5px 0; color: #627668;">Account Role:</td>
          <td style="padding: 5px 0; font-weight: 600;">Student Workspace</td>
        </tr>
        <tr>
          <td style="padding: 5px 0; color: #627668;">Security Note:</td>
          <td style="padding: 5px 0; color: #4b6253;">For your security, passwords and authentication secrets are never sent via email.</td>
        </tr>
      </table>
    </div>

    <!-- Getting Started Steps -->
    <div style="background-color: #f6f9f7; border-radius: 8px; padding: 18px 20px; margin: 20px 0;">
      <h4 style="margin-top: 0; margin-bottom: 10px; font-size: 14px; color: #134e40; text-transform: uppercase; letter-spacing: 0.04em;">
        WHAT YOU CAN DO WITH SCHOLARPATH
      </h4>
      <ol style="margin: 0; padding-left: 20px; font-size: 13px; color: #2e4436; line-height: 1.8;">
        <li><strong>Complete Your Profile:</strong> Enter your course, category, state, and academic percentage in <a href="{html.escape(browse_link)}" style="color: #134e40; font-weight: 600;">My Profile</a> to see accurately matched opportunities.</li>
        <li><strong>Shortlist &amp; Save:</strong> Bookmark opportunities you are eligible for to receive automated deadline reminders.</li>
        <li><strong>Track Milestones:</strong> Record document preparation and application submission steps in your tracking dashboard.</li>
        <li><strong>Customize Reminders:</strong> Choose your preferred reminder intervals (30, 14, 7, 3, 1, 0 days) in <a href="{html.escape(pref_link)}" style="color: #134e40; font-weight: 600;">Notification Preferences</a>.</li>
      </ol>
    </div>

    <div style="text-align: center; margin: 25px 0 10px;">
      <a href="{html.escape(browse_link)}" style="background-color: #134e40; color: #ffffff; padding: 12px 26px; text-decoration: none; border-radius: 8px; font-weight: bold; font-size: 14px; display: inline-block;">
        Explore Verified Scholarships →
      </a>
    </div>
    """

    html_email = _base_html(subject, html_content, unsubscribe_url=pref_link, tracking_url=None)

    text_email = f"""Welcome to ScholarPath, {name}!

Your account has been successfully created.

ACCOUNT INFORMATION:
• Registered Email: {registered_email}
• Account Role: Student Workspace
• Security Note: For your security, passwords and secrets are never sent via email.

WHAT YOU CAN DO WITH SCHOLARPATH:
1. Complete your profile with course, state, category, and marks for accurate matching.
2. Save eligible scholarships to receive automated deadline alerts (30, 14, 7, 3, 1, 0 days).
3. Track application milestones in your private workspace.
4. Customize or update email notifications anytime in your notification preferences.

Get Started:
• Explore Scholarships: {browse_link}
• Manage Preferences: {pref_link}
• Account Login: {login_link}

ScholarPath Team
"""
    return subject, html_email, text_email


def render_security_alert(
    student_name: str | None,
    alert_type: str,
    details: dict[str, Any],
    help_url: str | None = None,
) -> tuple[str, str, str]:
    """Generates subject, HTML and plain-text body for security alerts."""
    name = student_name.strip() if student_name else "User"
    subject = f"Security Alert: {alert_type.replace('_', ' ').title()} — ScholarPath"
    h_url = help_url or "http://127.0.0.1:5001/auth"
    event_time = details.get("timestamp") or "Just now"
    ip_addr = details.get("ip_address") or "Not recorded"

    html_content = f"""
    <p style="font-size: 16px; margin-top: 0;">Hello <strong>{html.escape(name)}</strong>,</p>
    <p style="font-size: 14px; color: #991b1b; font-weight: 600;">
      We detected a security event related to your ScholarPath account.
    </p>

    <div style="background-color: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 16px 20px; margin: 20px 0;">
      <table style="width: 100%; font-size: 13px; border-collapse: collapse;">
        <tr>
          <td style="padding: 4px 0; color: #7f1d1d; width: 140px;">Event Type:</td>
          <td style="padding: 4px 0; font-weight: 700; color: #991b1b;">{html.escape(alert_type.replace('_', ' ').title())}</td>
        </tr>
        <tr>
          <td style="padding: 4px 0; color: #7f1d1d;">Time:</td>
          <td style="padding: 4px 0;">{html.escape(str(event_time))}</td>
        </tr>
        <tr>
          <td style="padding: 4px 0; color: #7f1d1d;">Source IP:</td>
          <td style="padding: 4px 0;">{html.escape(str(ip_addr))}</td>
        </tr>
      </table>
    </div>

    <p style="font-size: 13px; color: #374151;">
      If this was you, you can safely ignore this notification. If you did not initiate this activity, we recommend signing in to verify your account or contacting your administrator.
    </p>
    """

    html_email = _base_html(subject, html_content, unsubscribe_url=None, tracking_url=None)
    text_email = f"""Security Alert: {alert_type.replace('_', ' ').title()}

Hello {name},

We detected a security event related to your ScholarPath account:
• Event Type: {alert_type.replace('_', ' ').title()}
• Time: {event_time}
• Source IP: {ip_addr}

If this was you, you can safely ignore this alert. If not, please sign in to review your account security.

ScholarPath Security Team
"""
    return subject, html_email, text_email



