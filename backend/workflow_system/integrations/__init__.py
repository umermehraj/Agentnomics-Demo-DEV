"""
Workflow Integrations Package

Contains all integration implementations for the workflow system.

Available integrations:
- EmailIntegration: Send emails via SendGrid
- SlackIntegration: Send messages to Slack channels
- GoogleDocsIntegration: Create and manage Google Documents
- SMSIntegration: Send SMS messages via Twilio

Usage:
    from workflow_system.integrations.email import EmailIntegration
    from workflow_system.integrations.slack import SlackIntegration
    from workflow_system.integrations.google_docs import GoogleDocsIntegration
    from workflow_system.integrations.sms import SMSIntegration

    # Create and use an integration
    email_integration = EmailIntegration(config)
    result = email_integration.execute("send_email", parameters)
"""

from .base import BaseIntegration, IntegrationResult, integration_manager
from .email import EmailIntegration
from .slack import SlackIntegration
from .google_docs import GoogleDocsIntegration
from .sms import SMSIntegration

__all__ = [
    "BaseIntegration",
    "IntegrationResult",
    "integration_manager",
    "EmailIntegration",
    "SlackIntegration",
    "GoogleDocsIntegration",
    "SMSIntegration"
]