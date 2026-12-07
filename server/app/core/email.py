import smtplib
from email.message import EmailMessage

import httpx

from app.core.config import settings


# Sends a password-reset email using the configured provider.
def send_password_reset_email(recipient_email: str, reset_url: str) -> None:
    # Prepares the password-reset email content.
    subject = "Reset your pakinggan password"

    body = f"""Hello,

We received a request to reset your pakinggan password.

Use the link below to choose a new password:

{reset_url}

This link expires in 30 minutes. If you did not request a password reset,
you can safely ignore this email.

The pakinggan team
"""

    # Sends the email through the local Mailpit SMTP server.
    if settings.EMAIL_PROVIDER == "mailpit":
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = settings.SMTP_FROM_EMAIL
        message["To"] = recipient_email
        message.set_content(body)

        with smtplib.SMTP(
            settings.SMTP_HOST,
            settings.SMTP_PORT,
            timeout=10,
        ) as server:
            # Enables TLS if configured.
            if settings.SMTP_USE_TLS:
                server.starttls()

            server.send_message(message)

    # Sends the email through the Resend HTTP API.
    elif settings.EMAIL_PROVIDER == "resend":
        # Ensures an API key is configured before sending.
        if not settings.RESEND_API_KEY:
            raise ValueError("RESEND_API_KEY is required for Resend.")

        response = httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.RESEND_API_KEY}",
            },
            json={
                "from": settings.RESEND_FROM_EMAIL,
                "to": [recipient_email],
                "subject": subject,
                "text": body,
            },
            timeout=10,
        )

        # Raises an exception if Resend rejects the request.
        response.raise_for_status()

    # Rejects unsupported email providers.
    else:
        raise ValueError(f"Unsupported email provider: {settings.EMAIL_PROVIDER}")
