#!/usr/bin/env python3

import os
import sendgrid
from sendgrid.helpers.mail import Mail
from dotenv import load_dotenv

# Load environment variables
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env_path = os.path.join(project_root, '.env')
load_dotenv(dotenv_path=env_path)

api_key = os.getenv('SENDGRID_API_KEY')
print(f"API Key loaded: {api_key[:10]}...{api_key[-10:] if api_key else 'None'}")

from_email = 'saalik@agentnomics.ai'
to_email = 'redcar2025@gmail.com'
subject = 'Test Email from SendGrid'
body = 'This is a test email to verify SendGrid configuration.'

print(f"From: {from_email}")
print(f"To: {to_email}")
print(f"Subject: {subject}")
print(f"Body: {body}")

try:
    sg = sendgrid.SendGridAPIClient(api_key=api_key)

    mail = Mail(
        from_email=from_email,
        to_emails=to_email,
        subject=subject,
        plain_text_content=body
    )

    print("Sending email...")
    try:
        response = sg.send(mail)

        print(f"Response Status Code: {response.status_code}")
        print(f"Response Headers: {dict(response.headers)}")
        print(f"Response Body: {response.body}")

        if response.status_code in [200, 202]:
            print("✅ Email sent successfully!")
        else:
            print("❌ Email failed to send")
    except Exception as send_exception:
        print(f"❌ SendGrid API Exception: {send_exception}")
        print(f"Exception type: {type(send_exception).__name__}")

        # Try to get more details from the exception
        if hasattr(send_exception, 'body'):
            print(f"Error body: {send_exception.body}")
        if hasattr(send_exception, 'status_code'):
            print(f"Error status code: {send_exception.status_code}")
        if hasattr(send_exception, 'headers'):
            print(f"Error headers: {send_exception.headers}")

except Exception as e:
    print(f"❌ General Exception occurred: {e}")
    print(f"Exception type: {type(e).__name__}")