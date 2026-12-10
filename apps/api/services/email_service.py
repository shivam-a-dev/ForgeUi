# services/email_service.py
"""
Collaborator Invitation Email Service for ForgeUI.

Multi-channel delivery cascade so invited collaborators receive real emails immediately:
1. Resend HTTP API (`RESEND_API_KEY`) — branded dark-studio HTML invite email.
2. Direct SMTP (`SMTP_HOST`, `SMTP_USER`, `SMTP_PASS`) — branded HTML invite email.
3. Built-in Supabase Auth Email (zero extra config required):
   - Brand-new user -> `supabase.auth.admin.invite_user_by_email(...)`
   - Existing user -> `supabase.auth.sign_in_with_otp(...)` magic link straight to `/project/{id}`
"""

from __future__ import annotations

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import html
import json
import smtplib
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from supabase import create_client

from config import get_settings

settings = get_settings()


def _build_invite_html(
    inviter_name: str,
    project_title: str,
    role: str,
    project_url: str,
) -> tuple[str, str, str]:
    safe_inviter = html.escape(inviter_name or "A teammate")
    safe_title = html.escape(project_title or "Untitled Prototype")
    safe_role = html.escape(role.capitalize())
    safe_url = html.escape(project_url, quote=True)

    subject = f"{inviter_name or 'A teammate'} invited you to collaborate on {project_title or 'a ForgeUI project'}"
    plain = (
        f"{inviter_name or 'A teammate'} invited you to collaborate on \"{project_title or 'Untitled Prototype'}\" "
        f"in ForgeUI as a {role}.\n\nOpen project: {project_url}\n"
    )
    body_html = f"""<!doctype html>
<html>
  <body style="margin:0;padding:32px;background:#080A10;color:#F8FAFC;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Roboto,sans-serif;">
    <table width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;margin:0 auto;background:#0E131F;border:1px solid rgba(255,255,255,0.1);border-radius:20px;overflow:hidden;">
      <tr>
        <td style="padding:28px 28px 20px;border-bottom:1px solid rgba(255,255,255,0.08);">
          <div style="font-size:13px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:#22D3EE;">ForgeUI Collaboration</div>
          <h1 style="margin:10px 0 0;font-size:20px;line-height:1.3;color:#FFFFFF;">You&apos;re invited to {safe_title}</h1>
        </td>
      </tr>
      <tr>
        <td style="padding:24px 28px;">
          <p style="margin:0 0 16px;font-size:14px;line-height:1.6;color:#CBD5E1;">
            <strong style="color:#FFFFFF;">{safe_inviter}</strong> invited you to join <strong style="color:#FFFFFF;">{safe_title}</strong> as an <strong style="color:#A5B4FC;">{safe_role}</strong>.
          </p>
          <a href="{safe_url}" style="display:inline-block;padding:12px 22px;border-radius:12px;background:linear-gradient(90deg,#6366F1,#22D3EE);color:#FFFFFF;font-size:14px;font-weight:600;text-decoration:none;">
            Open Project in ForgeUI
          </a>
          <p style="margin:20px 0 0;font-size:12px;line-height:1.5;color:#64748B;word-break:break-all;">
            Or paste this link into your browser:<br />
            <a href="{safe_url}" style="color:#38BDF8;text-decoration:none;">{safe_url}</a>
          </p>
        </td>
      </tr>
    </table>
  </body>
</html>"""
    return subject, plain, body_html


def _send_via_resend(to_email: str, subject: str, plain: str, body_html: str) -> None:
    api_key = settings.resend_api_key.get_secret_value() if settings.resend_api_key else ""
    if not api_key:
        raise RuntimeError("RESEND_API_KEY not configured")
    payload = {
        "from": settings.email_from or "ForgeUI <onboarding@resend.dev>",
        "to": [to_email],
        "subject": subject,
        "text": plain,
        "html": body_html,
    }
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "ForgeUI/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"Resend returned HTTP {resp.status}")


def _send_via_smtp(to_email: str, subject: str, plain: str, body_html: str) -> None:
    host = (settings.smtp_host or "").strip()
    user = (settings.smtp_user or "").strip()
    password = (settings.smtp_pass.get_secret_value() if settings.smtp_pass else "").replace(" ", "").strip()
    if not host or not user or not password:
        raise RuntimeError("SMTP credentials not configured")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.email_from or user
    msg["To"] = to_email
    msg.attach(MIMEText(plain, "plain", "utf-8"))
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    port = int(settings.smtp_port or 587)
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=15) as server:
            server.login(user, password)
            server.sendmail(msg["From"], [to_email], msg.as_string())
    else:
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(user, password)
            server.sendmail(msg["From"], [to_email], msg.as_string())


def _send_via_supabase_auth(
    to_email: str,
    callback_url: str,
    project_id: str,
    project_title: str,
    inviter_name: str,
    role: str,
    existing_user_id: str | None = None,
) -> tuple[str, str | None]:
    """
    Sends a real email via Supabase Auth's configured mail provider:
    - New user: `auth.admin.invite_user_by_email` (returns created user_id)
    - Existing user: `auth.sign_in_with_otp` magic link straight to `/project/{project_id}`
    """
    sb = create_client(
        settings.supabase_url,
        settings.supabase_secret_key.get_secret_value(),
    )

    if not existing_user_id:
        try:
            res = sb.auth.admin.invite_user_by_email(
                to_email,
                {
                    "redirect_to": callback_url,
                    "data": {
                        "invited_to_project_id": project_id,
                        "invited_to_project_title": project_title,
                        "invited_by": inviter_name,
                        "invited_role": role,
                    },
                },
            )
            created_user = getattr(res, "user", None)
            created_uid = str(created_user.id) if created_user and getattr(created_user, "id", None) else None
            return "supabase_invite", created_uid
        except Exception as err:
            err_lower = str(err).lower()
            # If user already exists in auth.users, fall through to magic-link OTP below
            if "already" not in err_lower and "exists" not in err_lower and "registered" not in err_lower:
                raise

    if existing_user_id:
        try:
            sb.auth.admin.update_user_by_id(
                existing_user_id,
                {
                    "user_metadata": {
                        "invited_to_project_id": project_id,
                        "invited_to_project_title": project_title,
                        "invited_by": inviter_name,
                        "invited_role": role,
                    }
                },
            )
        except Exception:
            pass

    sb.auth.sign_in_with_otp(
        {
            "email": to_email,
            "options": {
                "email_redirect_to": callback_url,
                "should_create_user": False,
                "data": {
                    "invited_to_project_id": project_id,
                    "invited_to_project_title": project_title,
                    "invited_by": inviter_name,
                    "invited_role": role,
                },
            },
        }
    )
    return "supabase_magic_link", existing_user_id


def send_collaborator_invite_email(
    to_email: str,
    project_id: str,
    project_title: str,
    inviter_name: str,
    role: str,
    app_origin: str | None = None,
    existing_user_id: str | None = None,
) -> dict[str, Any]:
    """
    Dispatches an invitation email using the first available channel:
    Resend -> SMTP -> Supabase Auth Invite / Magic Link.
    Never raises on transient email provider errors; always returns `invite_url` + status.
    """
    origin = (app_origin or settings.frontend_url or "http://localhost:3000").strip().rstrip("/")
    next_path = f"/project/{project_id}"
    project_url = f"{origin}{next_path}"
    callback_url = f"{origin}/auth/callback?next={urllib.parse.quote(next_path, safe='')}"

    subject, plain, body_html = _build_invite_html(
        inviter_name=inviter_name,
        project_title=project_title,
        role=role,
        project_url=project_url,
    )

    errors: list[str] = []

    # 1. Resend (branded HTML email)
    if settings.resend_api_key and settings.resend_api_key.get_secret_value().strip():
        try:
            _send_via_resend(to_email, subject, plain, body_html)
            print(f"[EmailService] Sent branded collaborator invite via Resend to {to_email}")
            return {
                "email_sent": True,
                "provider": "resend",
                "invite_url": project_url,
                "linked_user_id": existing_user_id,
                "error": None,
            }
        except Exception as err:
            errors.append(f"resend: {err}")
            print(f"[EmailService] Resend delivery failed ({err}); falling back...")

    # 2. Direct SMTP (branded HTML email)
    if settings.smtp_host and settings.smtp_user and settings.smtp_pass:
        try:
            _send_via_smtp(to_email, subject, plain, body_html)
            print(f"[EmailService] Sent branded collaborator invite via SMTP to {to_email}")
            return {
                "email_sent": True,
                "provider": "smtp",
                "invite_url": project_url,
                "linked_user_id": existing_user_id,
                "error": None,
            }
        except Exception as err:
            errors.append(f"smtp: {err}")
            print(f"[EmailService] SMTP delivery failed ({err}); falling back...")

    # 3. Built-in Supabase Auth mailer (Invite for new users, Magic Link for existing users)
    try:
        provider, linked_uid = _send_via_supabase_auth(
            to_email=to_email,
            callback_url=callback_url,
            project_id=project_id,
            project_title=project_title,
            inviter_name=inviter_name,
            role=role,
            existing_user_id=existing_user_id,
        )
        print(f"[EmailService] Sent collaborator invite via {provider} to {to_email} -> {callback_url}")
        return {
            "email_sent": True,
            "provider": provider,
            "invite_url": project_url,
            "linked_user_id": linked_uid,
            "error": None,
        }
    except Exception as err:
        err_msg = str(err)
        errors.append(f"supabase: {err_msg}")
        print(f"[EmailService] Supabase invite email warning for {to_email}: {err_msg}")
        friendly = (
            "Supabase email rate limit reached — share the project link directly or configure RESEND_API_KEY / SMTP."
            if "rate limit" in err_msg.lower() or "429" in err_msg
            else f"Access granted, but email could not be delivered ({err_msg[:120]})."
        )
        return {
            "email_sent": False,
            "provider": "none",
            "invite_url": project_url,
            "linked_user_id": existing_user_id,
            "error": friendly,
        }
