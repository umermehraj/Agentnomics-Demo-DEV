"""
SMS integration for workflow system using Twilio
"""

from typing import Dict, Any, List
import re

from .base import BaseIntegration, IntegrationResult


class SMSIntegration(BaseIntegration):
    """SMS integration using Twilio API"""

    def get_schema(self) -> Dict[str, Any]:
        """Return the schema definition for SMS integration"""
        return {
            "integration_name": "sms",
            "display_name": "SMS (Twilio)",
            "description": "Send SMS messages using Twilio API",
            "auth_type": "api_key",
            "config_fields": [
                {
                    "field_name": "account_sid",
                    "field_type": "text",
                    "label": "Account SID",
                    "description": "Your Twilio Account SID",
                    "required": True
                },
                {
                    "field_name": "auth_token",
                    "field_type": "text",
                    "label": "Auth Token",
                    "description": "Your Twilio Auth Token",
                    "required": True
                },
                {
                    "field_name": "from_number",
                    "field_type": "text",
                    "label": "From Number",
                    "description": "Your Twilio phone number (e.g., +1234567890)",
                    "required": True,
                    "validation": {
                        "pattern": "^\\+[1-9]\\d{1,14}$",
                        "error_message": "Please enter a valid phone number with country code (e.g., +1234567890)"
                    }
                },
                {
                    "field_name": "status_callback_url",
                    "field_type": "text",
                    "label": "Status Callback URL",
                    "description": "URL to receive delivery status callbacks (optional)",
                    "required": False
                }
            ],
            "actions": {
                "send_sms": {
                    "display_name": "Send SMS",
                    "description": "Send a single SMS message",
                    "fields": [
                        {
                            "field_name": "to",
                            "field_type": "text",
                            "label": "To Number",
                            "description": "Recipient phone number with country code (e.g., +1234567890)",
                            "required": True,
                            "validation": {
                                "pattern": "^\\+[1-9]\\d{1,14}$",
                                "error_message": "Please enter a valid phone number with country code"
                            }
                        },
                        {
                            "field_name": "message",
                            "field_type": "text",
                            "label": "Message",
                            "description": "SMS message content (max 1600 characters)",
                            "required": True,
                            "validation": {
                                "max_length": 1600,
                                "error_message": "Message must be 1600 characters or less"
                            }
                        },
                        {
                            "field_name": "from_number",
                            "field_type": "text",
                            "label": "From Number (Override)",
                            "description": "Override default from number",
                            "required": False
                        }
                    ],
                    "required_fields": ["to", "message"]
                },
                "send_bulk_sms": {
                    "display_name": "Send Bulk SMS",
                    "description": "Send SMS to multiple recipients",
                    "fields": [
                        {
                            "field_name": "recipients",
                            "field_type": "text",
                            "label": "Recipients",
                            "description": "Phone numbers separated by commas (e.g., +1234567890,+1987654321)",
                            "required": True
                        },
                        {
                            "field_name": "message",
                            "field_type": "text",
                            "label": "Message",
                            "description": "SMS message content",
                            "required": True
                        },
                        {
                            "field_name": "from_number",
                            "field_type": "text",
                            "label": "From Number (Override)",
                            "description": "Override default from number",
                            "required": False
                        }
                    ],
                    "required_fields": ["recipients", "message"]
                },
                "send_mms": {
                    "display_name": "Send MMS",
                    "description": "Send multimedia message with media",
                    "fields": [
                        {
                            "field_name": "to",
                            "field_type": "text",
                            "label": "To Number",
                            "description": "Recipient phone number with country code",
                            "required": True
                        },
                        {
                            "field_name": "message",
                            "field_type": "text",
                            "label": "Message",
                            "description": "MMS message content",
                            "required": False
                        },
                        {
                            "field_name": "media_url",
                            "field_type": "text",
                            "label": "Media URL",
                            "description": "URL of the media file to send",
                            "required": True
                        },
                        {
                            "field_name": "from_number",
                            "field_type": "text",
                            "label": "From Number (Override)",
                            "description": "Override default from number",
                            "required": False
                        }
                    ],
                    "required_fields": ["to", "media_url"]
                },
                "get_message_status": {
                    "display_name": "Get Message Status",
                    "description": "Check the delivery status of a message",
                    "fields": [
                        {
                            "field_name": "message_sid",
                            "field_type": "text",
                            "label": "Message SID",
                            "description": "Twilio Message SID to check",
                            "required": True
                        }
                    ],
                    "required_fields": ["message_sid"]
                },
                "get_account_info": {
                    "display_name": "Get Account Info",
                    "description": "Get Twilio account information",
                    "fields": [],
                    "required_fields": []
                }
            }
        }

    def get_available_actions(self) -> List[str]:
        """Return list of available actions"""
        return ["send_sms", "send_bulk_sms", "send_mms", "get_message_status", "get_account_info"]

    def validate_config(self) -> bool:
        """Validate the SMS integration configuration"""
        required_keys = ["account_sid", "auth_token", "from_number"]

        # Check required keys exist
        if not all(key in self.config and self.config[key] for key in required_keys):
            return False

        # Validate phone number format
        from_number = self.config["from_number"]
        if not self._is_valid_phone_number(from_number):
            self.logger.error(f"Invalid from_number format: {from_number}")
            return False

        return True

    def authenticate(self) -> bool:
        """Test Twilio authentication"""
        try:
            client = self._get_twilio_client()
            if client:
                # Test with a simple API call to get account info
                account = client.api.accounts(self.config["account_sid"]).fetch()
                return account.status == "active"
            return False
        except Exception as e:
            self.logger.error(f"Twilio authentication failed: {str(e)}")
            return False

    def execute(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute SMS action"""
        if not self.validate_parameters(action, parameters):
            return IntegrationResult(
                success=False,
                message="Invalid parameters",
                error="INVALID_PARAMETERS"
            )

        try:
            if action == "send_sms":
                return self._send_sms(parameters)
            elif action == "send_bulk_sms":
                return self._send_bulk_sms(parameters)
            elif action == "send_mms":
                return self._send_mms(parameters)
            elif action == "get_message_status":
                return self._get_message_status(parameters)
            elif action == "get_account_info":
                return self._get_account_info(parameters)
            else:
                return IntegrationResult(
                    success=False,
                    message=f"Unknown action: {action}",
                    error="UNKNOWN_ACTION"
                )
        except Exception as e:
            self.logger.error(f"SMS execution failed: {str(e)}")
            return IntegrationResult(
                success=False,
                message="SMS execution failed",
                error=str(e)
            )

    def _get_twilio_client(self):
        """Get authenticated Twilio client"""
        try:
            from twilio.rest import Client
            return Client(self.config["account_sid"], self.config["auth_token"])
        except ImportError:
            self.logger.error("Twilio library not installed. Run: pip install twilio")
            return None
        except Exception as e:
            self.logger.error(f"Failed to create Twilio client: {str(e)}")
            return None

    def _is_valid_phone_number(self, phone_number: str) -> bool:
        """Validate phone number format (E.164)"""
        pattern = r'^\+[1-9]\d{1,14}$'
        return bool(re.match(pattern, phone_number))

    def _send_sms(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Send a single SMS message"""
        client = self._get_twilio_client()

        if not client:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Twilio client",
                error="CLIENT_INIT_FAILED"
            )

        try:
            to_number = parameters["to"]
            message_body = parameters["message"]
            from_number = parameters.get("from_number") or self.config["from_number"]

            # Validate phone numbers
            if not self._is_valid_phone_number(to_number):
                return IntegrationResult(
                    success=False,
                    message=f"Invalid recipient phone number: {to_number}",
                    error="INVALID_PHONE_NUMBER"
                )

            if not self._is_valid_phone_number(from_number):
                return IntegrationResult(
                    success=False,
                    message=f"Invalid from phone number: {from_number}",
                    error="INVALID_FROM_NUMBER"
                )

            # Send SMS
            message = client.messages.create(
                body=message_body,
                from_=from_number,
                to=to_number,
                status_callback=self.config.get("status_callback_url")
            )

            return IntegrationResult(
                success=True,
                message=f"SMS sent successfully to {to_number}",
                data={
                    "message_sid": message.sid,
                    "to": to_number,
                    "from": from_number,
                    "status": message.status,
                    "date_created": message.date_created.isoformat() if message.date_created else None,
                    "price": message.price,
                    "price_unit": message.price_unit
                }
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to send SMS: {str(e)}",
                error=str(e)
            )

    def _send_bulk_sms(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Send SMS to multiple recipients"""
        client = self._get_twilio_client()

        if not client:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Twilio client",
                error="CLIENT_INIT_FAILED"
            )

        try:
            recipients = [num.strip() for num in parameters["recipients"].split(",")]
            message_body = parameters["message"]
            from_number = parameters.get("from_number") or self.config["from_number"]

            # Validate from number
            if not self._is_valid_phone_number(from_number):
                return IntegrationResult(
                    success=False,
                    message=f"Invalid from phone number: {from_number}",
                    error="INVALID_FROM_NUMBER"
                )

            sent_messages = []
            failed_messages = []

            for to_number in recipients:
                if not to_number:
                    continue

                if not self._is_valid_phone_number(to_number):
                    failed_messages.append({
                        "to": to_number,
                        "error": "Invalid phone number format"
                    })
                    continue

                try:
                    message = client.messages.create(
                        body=message_body,
                        from_=from_number,
                        to=to_number,
                        status_callback=self.config.get("status_callback_url")
                    )

                    sent_messages.append({
                        "message_sid": message.sid,
                        "to": to_number,
                        "status": message.status
                    })

                except Exception as e:
                    failed_messages.append({
                        "to": to_number,
                        "error": str(e)
                    })

            return IntegrationResult(
                success=len(sent_messages) > 0,
                message=f"Bulk SMS: {len(sent_messages)} sent, {len(failed_messages)} failed",
                data={
                    "sent_count": len(sent_messages),
                    "failed_count": len(failed_messages),
                    "sent_messages": sent_messages,
                    "failed_messages": failed_messages,
                    "from": from_number
                }
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to send bulk SMS: {str(e)}",
                error=str(e)
            )

    def _send_mms(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Send multimedia message"""
        client = self._get_twilio_client()

        if not client:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Twilio client",
                error="CLIENT_INIT_FAILED"
            )

        try:
            to_number = parameters["to"]
            message_body = parameters.get("message", "")
            media_url = parameters["media_url"]
            from_number = parameters.get("from_number") or self.config["from_number"]

            # Validate phone numbers
            if not self._is_valid_phone_number(to_number):
                return IntegrationResult(
                    success=False,
                    message=f"Invalid recipient phone number: {to_number}",
                    error="INVALID_PHONE_NUMBER"
                )

            if not self._is_valid_phone_number(from_number):
                return IntegrationResult(
                    success=False,
                    message=f"Invalid from phone number: {from_number}",
                    error="INVALID_FROM_NUMBER"
                )

            # Send MMS
            message = client.messages.create(
                body=message_body,
                from_=from_number,
                to=to_number,
                media_url=[media_url],
                status_callback=self.config.get("status_callback_url")
            )

            return IntegrationResult(
                success=True,
                message=f"MMS sent successfully to {to_number}",
                data={
                    "message_sid": message.sid,
                    "to": to_number,
                    "from": from_number,
                    "status": message.status,
                    "media_url": media_url,
                    "date_created": message.date_created.isoformat() if message.date_created else None,
                    "price": message.price,
                    "price_unit": message.price_unit
                }
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to send MMS: {str(e)}",
                error=str(e)
            )

    def _get_message_status(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Get message delivery status"""
        client = self._get_twilio_client()

        if not client:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Twilio client",
                error="CLIENT_INIT_FAILED"
            )

        try:
            message_sid = parameters["message_sid"]

            message = client.messages(message_sid).fetch()

            return IntegrationResult(
                success=True,
                message=f"Retrieved status for message {message_sid}",
                data={
                    "message_sid": message.sid,
                    "to": message.to,
                    "from": message.from_,
                    "status": message.status,
                    "error_code": message.error_code,
                    "error_message": message.error_message,
                    "date_created": message.date_created.isoformat() if message.date_created else None,
                    "date_sent": message.date_sent.isoformat() if message.date_sent else None,
                    "date_updated": message.date_updated.isoformat() if message.date_updated else None,
                    "price": message.price,
                    "price_unit": message.price_unit,
                    "direction": message.direction,
                    "num_segments": message.num_segments
                }
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to get message status: {str(e)}",
                error=str(e)
            )

    def _get_account_info(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Get Twilio account information"""
        client = self._get_twilio_client()

        if not client:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Twilio client",
                error="CLIENT_INIT_FAILED"
            )

        try:
            account = client.api.accounts(self.config["account_sid"]).fetch()

            return IntegrationResult(
                success=True,
                message="Retrieved account information",
                data={
                    "account_sid": account.sid,
                    "friendly_name": account.friendly_name,
                    "status": account.status,
                    "type": account.type,
                    "date_created": account.date_created.isoformat() if account.date_created else None,
                    "date_updated": account.date_updated.isoformat() if account.date_updated else None
                }
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to get account info: {str(e)}",
                error=str(e)
            )