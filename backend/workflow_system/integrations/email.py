"""
Email integration for workflow system using SendGrid
"""

import os
from typing import Dict, Any, List
import sendgrid
from sendgrid.helpers.mail import Mail, Attachment, FileContent, FileName, FileType, Disposition
import base64
import mimetypes

from .base import BaseIntegration, IntegrationResult, FieldDefinition


class EmailIntegration(BaseIntegration):
    """SendGrid email integration"""

    def get_schema(self) -> Dict[str, Any]:
        """Return the schema definition for email integration"""
        return {
            "integration_name": "email",
            "display_name": "Email (SendGrid)",
            "description": "Send emails using SendGrid API",
            "auth_type": "api_key",
            "config_fields": [
                {
                    "field_name": "api_key",
                    "field_type": "text",
                    "label": "SendGrid API Key",
                    "description": "Your SendGrid API key",
                    "required": True
                },
                {
                    "field_name": "from_email",
                    "field_type": "text",
                    "label": "From Email",
                    "description": "Default sender email address",
                    "required": True,
                    "validation": {
                        "pattern": "^[\\w\\.-]+@[\\w\\.-]+\\.[a-zA-Z]{2,}$",
                        "error_message": "Please enter a valid email address"
                    }
                },
                {
                    "field_name": "from_name",
                    "field_type": "text",
                    "label": "From Name",
                    "description": "Default sender name",
                    "required": False
                }
            ],
            "actions": {
                "send_email": {
                    "display_name": "Send Email",
                    "description": "Send a single email",
                    "fields": [
                        {
                            "field_name": "to",
                            "field_type": "text",
                            "label": "To",
                            "description": "Recipient email address",
                            "required": True,
                            "validation": {
                                "pattern": "^[\\w\\.-]+@[\\w\\.-]+\\.[a-zA-Z]{2,}$",
                                "error_message": "Please enter a valid email address"
                            }
                        },
                        {
                            "field_name": "subject",
                            "field_type": "text",
                            "label": "Subject",
                            "description": "Email subject line",
                            "required": True
                        },
                        {
                            "field_name": "body",
                            "field_type": "text",
                            "label": "Body",
                            "description": "Email body content",
                            "required": True
                        },
                        {
                            "field_name": "cc",
                            "field_type": "text",
                            "label": "CC",
                            "description": "CC email addresses (comma-separated)",
                            "required": False
                        },
                        {
                            "field_name": "bcc",
                            "field_type": "text",
                            "label": "BCC",
                            "description": "BCC email addresses (comma-separated)",
                            "required": False
                        },
                        {
                            "field_name": "is_html",
                            "field_type": "boolean",
                            "label": "HTML Content",
                            "description": "Whether the body contains HTML",
                            "required": False,
                            "default_value": False
                        }
                    ],
                    "required_fields": ["to", "subject", "body"]
                },
                "send_bulk_email": {
                    "display_name": "Send Bulk Email",
                    "description": "Send email to multiple recipients",
                    "fields": [
                        {
                            "field_name": "recipients",
                            "field_type": "text",
                            "label": "Recipients",
                            "description": "Recipient email addresses (comma-separated)",
                            "required": True
                        },
                        {
                            "field_name": "subject",
                            "field_type": "text",
                            "label": "Subject",
                            "description": "Email subject line",
                            "required": True
                        },
                        {
                            "field_name": "body",
                            "field_type": "text",
                            "label": "Body",
                            "description": "Email body content",
                            "required": True
                        },
                        {
                            "field_name": "is_html",
                            "field_type": "boolean",
                            "label": "HTML Content",
                            "description": "Whether the body contains HTML",
                            "required": False,
                            "default_value": False
                        }
                    ],
                    "required_fields": ["recipients", "subject", "body"]
                },
                "send_templated_email": {
                    "display_name": "Send Templated Email",
                    "description": "Send email using a SendGrid template",
                    "fields": [
                        {
                            "field_name": "to",
                            "field_type": "text",
                            "label": "To",
                            "description": "Recipient email address",
                            "required": True
                        },
                        {
                            "field_name": "template_id",
                            "field_type": "text",
                            "label": "Template ID",
                            "description": "SendGrid template ID",
                            "required": True
                        },
                        {
                            "field_name": "template_data",
                            "field_type": "text",
                            "label": "Template Data",
                            "description": "JSON data for template variables",
                            "required": False
                        }
                    ],
                    "required_fields": ["to", "template_id"]
                }
            }
        }

    def get_available_actions(self) -> List[str]:
        """Return list of available actions"""
        return ["send_email", "send_bulk_email", "send_templated_email"]

    def validate_config(self) -> bool:
        """Validate the email integration configuration"""
        required_keys = ["api_key", "from_email"]
        return all(key in self.config and self.config[key] for key in required_keys)

    def authenticate(self) -> bool:
        """Test SendGrid authentication"""
        try:
            sg = sendgrid.SendGridAPIClient(api_key=self.config["api_key"])
            # Test with a simple API call
            response = sg.client.user.profile.get()
            return response.status_code == 200
        except Exception as e:
            self.logger.error(f"SendGrid authentication failed: {str(e)}")
            return False

    def execute(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute email action"""
        if not self.validate_parameters(action, parameters):
            return IntegrationResult(
                success=False,
                message="Invalid parameters",
                error="INVALID_PARAMETERS"
            )

        try:
            if action == "send_email":
                return self._send_email(parameters)
            elif action == "send_bulk_email":
                return self._send_bulk_email(parameters)
            elif action == "send_templated_email":
                return self._send_templated_email(parameters)
            else:
                return IntegrationResult(
                    success=False,
                    message=f"Unknown action: {action}",
                    error="UNKNOWN_ACTION"
                )
        except Exception as e:
            self.logger.error(f"Email execution failed: {str(e)}")
            return IntegrationResult(
                success=False,
                message="Email execution failed",
                error=str(e)
            )

    def _send_email(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Send a single email"""
        sg = sendgrid.SendGridAPIClient(api_key=self.config["api_key"])

        # Parse recipients
        to_emails = self._parse_email_list(parameters["to"])
        cc_emails = self._parse_email_list(parameters.get("cc", ""))
        bcc_emails = self._parse_email_list(parameters.get("bcc", ""))

        from_email = self.config["from_email"]
        from_name = self.config.get("from_name")

        # Set email content based on format
        if parameters.get("is_html", False):
            mail = Mail(
                from_email=(from_email, from_name) if from_name else from_email,
                to_emails=to_emails,
                subject=parameters["subject"],
                html_content=parameters["body"]
            )
        else:
            mail = Mail(
                from_email=(from_email, from_name) if from_name else from_email,
                to_emails=to_emails,
                subject=parameters["subject"],
                plain_text_content=parameters["body"]
            )

        # Add CC and BCC
        if cc_emails:
            for cc_email in cc_emails:
                mail.add_cc(cc_email)

        if bcc_emails:
            for bcc_email in bcc_emails:
                mail.add_bcc(bcc_email)

        try:
            response = sg.send(mail)

            if response.status_code in [200, 202]:
                return IntegrationResult(
                    success=True,
                    message=f"Email sent successfully to {parameters['to']}",
                    data={
                        "status_code": response.status_code,
                        "message_id": response.headers.get("X-Message-Id")
                    }
                )
            else:
                error_details = f"Status: {response.status_code}, Body: {response.body}, Headers: {dict(response.headers)}"
                print(f"SendGrid API Error: {error_details}")
                return IntegrationResult(
                    success=False,
                    message=f"Failed to send email. Status: {response.status_code}",
                    error=error_details
                )
        except Exception as e:
            error_details = f"SendGrid Exception: {str(e)}, Type: {type(e).__name__}"
            print(f"SendGrid Exception: {error_details}")
            return IntegrationResult(
                success=False,
                message=f"Failed to send email due to exception: {str(e)}",
                error=error_details
            )

    def _send_bulk_email(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Send email to multiple recipients"""
        sg = sendgrid.SendGridAPIClient(api_key=self.config["api_key"])

        recipients = self._parse_email_list(parameters["recipients"])
        from_email = self.config["from_email"]
        from_name = self.config.get("from_name")

        mail = Mail(
            from_email=(from_email, from_name) if from_name else from_email,
            to_emails=recipients,
            subject=parameters["subject"]
        )

        if parameters.get("is_html", False):
            mail.content = parameters["body"]
        else:
            mail.plain_text_content = parameters["body"]

        response = sg.send(mail)

        if response.status_code in [200, 202]:
            return IntegrationResult(
                success=True,
                message=f"Bulk email sent successfully to {len(recipients)} recipients",
                data={
                    "status_code": response.status_code,
                    "message_id": response.headers.get("X-Message-Id"),
                    "recipient_count": len(recipients)
                }
            )
        else:
            return IntegrationResult(
                success=False,
                message=f"Failed to send bulk email. Status: {response.status_code}",
                error=response.body
            )

    def _send_templated_email(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Send email using SendGrid template"""
        sg = sendgrid.SendGridAPIClient(api_key=self.config["api_key"])

        from_email = self.config["from_email"]
        from_name = self.config.get("from_name")

        mail = Mail(
            from_email=(from_email, from_name) if from_name else from_email,
            to_emails=parameters["to"]
        )

        mail.template_id = parameters["template_id"]

        # Add template data if provided
        if parameters.get("template_data"):
            try:
                import json
                template_data = json.loads(parameters["template_data"])
                mail.dynamic_template_data = template_data
            except json.JSONDecodeError:
                return IntegrationResult(
                    success=False,
                    message="Invalid JSON in template_data",
                    error="INVALID_JSON"
                )

        response = sg.send(mail)

        if response.status_code in [200, 202]:
            return IntegrationResult(
                success=True,
                message=f"Templated email sent successfully to {parameters['to']}",
                data={
                    "status_code": response.status_code,
                    "message_id": response.headers.get("X-Message-Id"),
                    "template_id": parameters["template_id"]
                }
            )
        else:
            return IntegrationResult(
                success=False,
                message=f"Failed to send templated email. Status: {response.status_code}",
                error=response.body
            )

    def _parse_email_list(self, email_string: str) -> List[str]:
        """Parse comma-separated email string into list"""
        if not email_string:
            return []

        emails = [email.strip() for email in email_string.split(",")]
        return [email for email in emails if email]  # Remove empty strings