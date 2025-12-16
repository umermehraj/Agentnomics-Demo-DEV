"""
Slack integration for workflow system using webhooks and Slack API
"""

import requests
import json
from typing import Dict, Any, List
import time

from .base import BaseIntegration, IntegrationResult


class SlackIntegration(BaseIntegration):
    """Slack integration using webhooks and Slack Web API"""

    def get_schema(self) -> Dict[str, Any]:
        """Return the schema definition for Slack integration"""
        return {
            "integration_name": "slack",
            "display_name": "Slack",
            "description": "Send messages and interact with Slack channels",
            "auth_type": "webhook_or_token",
            "config_fields": [
                {
                    "field_name": "webhook_url",
                    "field_type": "text",
                    "label": "Slack Webhook URL",
                    "description": "Incoming webhook URL for your Slack workspace",
                    "required": False
                },
                {
                    "field_name": "bot_token",
                    "field_type": "text",
                    "label": "Bot Token",
                    "description": "Slack Bot User OAuth Token (starts with xoxb-)",
                    "required": False
                },
                {
                    "field_name": "default_channel",
                    "field_type": "text",
                    "label": "Default Channel",
                    "description": "Default channel for messages (e.g., #general)",
                    "required": False
                },
                {
                    "field_name": "timeout",
                    "field_type": "number",
                    "label": "Request Timeout",
                    "description": "Request timeout in seconds",
                    "required": False,
                    "default_value": 10
                }
            ],
            "actions": {
                "send_message": {
                    "display_name": "Send Message",
                    "description": "Send a message to a Slack channel",
                    "fields": [
                        {
                            "field_name": "channel",
                            "field_type": "text",
                            "label": "Channel",
                            "description": "Channel to send message to (e.g., #general or @username)",
                            "required": False
                        },
                        {
                            "field_name": "text",
                            "field_type": "text",
                            "label": "Message Text",
                            "description": "The message text to send",
                            "required": True
                        },
                        {
                            "field_name": "username",
                            "field_type": "text",
                            "label": "Bot Username",
                            "description": "Override the bot username",
                            "required": False
                        },
                        {
                            "field_name": "icon_emoji",
                            "field_type": "text",
                            "label": "Icon Emoji",
                            "description": "Bot icon emoji (e.g., :robot_face:)",
                            "required": False
                        },
                        {
                            "field_name": "thread_ts",
                            "field_type": "text",
                            "label": "Thread Timestamp",
                            "description": "Send as reply to this message timestamp",
                            "required": False
                        }
                    ],
                    "required_fields": ["text"]
                },
                "send_rich_message": {
                    "display_name": "Send Rich Message",
                    "description": "Send a rich message with attachments/blocks",
                    "fields": [
                        {
                            "field_name": "channel",
                            "field_type": "text",
                            "label": "Channel",
                            "description": "Channel to send message to",
                            "required": False
                        },
                        {
                            "field_name": "text",
                            "field_type": "text",
                            "label": "Message Text",
                            "description": "The main message text",
                            "required": True
                        },
                        {
                            "field_name": "color",
                            "field_type": "dropdown",
                            "label": "Message Color",
                            "description": "Color for the message attachment",
                            "required": False,
                            "options": ["good", "warning", "danger", "#36a64f", "#ff9500", "#ff0000"],
                            "default_value": "good"
                        },
                        {
                            "field_name": "title",
                            "field_type": "text",
                            "label": "Title",
                            "description": "Title for the attachment",
                            "required": False
                        },
                        {
                            "field_name": "fields",
                            "field_type": "text",
                            "label": "Fields (JSON)",
                            "description": "JSON array of field objects",
                            "required": False
                        }
                    ],
                    "required_fields": ["text"]
                },
                "upload_file": {
                    "display_name": "Upload File",
                    "description": "Upload a file to Slack (requires bot token)",
                    "fields": [
                        {
                            "field_name": "channel",
                            "field_type": "text",
                            "label": "Channel",
                            "description": "Channel to upload file to",
                            "required": False
                        },
                        {
                            "field_name": "file_path",
                            "field_type": "text",
                            "label": "File Path",
                            "description": "Path to the file to upload",
                            "required": True
                        },
                        {
                            "field_name": "title",
                            "field_type": "text",
                            "label": "File Title",
                            "description": "Title for the uploaded file",
                            "required": False
                        },
                        {
                            "field_name": "initial_comment",
                            "field_type": "text",
                            "label": "Initial Comment",
                            "description": "Comment to add with the file",
                            "required": False
                        }
                    ],
                    "required_fields": ["file_path"]
                },
                "get_channel_info": {
                    "display_name": "Get Channel Info",
                    "description": "Get information about a channel (requires bot token)",
                    "fields": [
                        {
                            "field_name": "channel",
                            "field_type": "text",
                            "label": "Channel",
                            "description": "Channel ID or name",
                            "required": True
                        }
                    ],
                    "required_fields": ["channel"]
                }
            }
        }

    def get_available_actions(self) -> List[str]:
        """Return list of available actions"""
        return ["send_message", "send_rich_message", "upload_file", "get_channel_info"]

    def validate_config(self) -> bool:
        """Validate the Slack integration configuration"""
        # At least one of webhook_url or bot_token must be provided
        has_webhook = bool(self.config.get("webhook_url"))
        has_token = bool(self.config.get("bot_token"))
        return has_webhook or has_token

    def authenticate(self) -> bool:
        """Test Slack authentication"""
        # Test webhook if available
        if self.config.get("webhook_url"):
            try:
                test_payload = {
                    "text": "Connection test from Agentnomics workflow system",
                    "username": "Agentnomics-Test",
                    "icon_emoji": ":robot_face:"
                }
                response = requests.post(
                    self.config["webhook_url"],
                    json=test_payload,
                    timeout=self.config.get("timeout", 10)
                )
                return response.status_code == 200
            except Exception as e:
                self.logger.error(f"Webhook test failed: {str(e)}")

        # Test bot token if available
        if self.config.get("bot_token"):
            try:
                headers = {"Authorization": f"Bearer {self.config['bot_token']}"}
                response = requests.get(
                    "https://slack.com/api/auth.test",
                    headers=headers,
                    timeout=self.config.get("timeout", 10)
                )
                data = response.json()
                return data.get("ok", False)
            except Exception as e:
                self.logger.error(f"Bot token test failed: {str(e)}")

        return False

    def execute(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute Slack action"""
        if not self.validate_parameters(action, parameters):
            return IntegrationResult(
                success=False,
                message="Invalid parameters",
                error="INVALID_PARAMETERS"
            )

        try:
            if action == "send_message":
                return self._send_message(parameters)
            elif action == "send_rich_message":
                return self._send_rich_message(parameters)
            elif action == "upload_file":
                return self._upload_file(parameters)
            elif action == "get_channel_info":
                return self._get_channel_info(parameters)
            else:
                return IntegrationResult(
                    success=False,
                    message=f"Unknown action: {action}",
                    error="UNKNOWN_ACTION"
                )
        except Exception as e:
            self.logger.error(f"Slack execution failed: {str(e)}")
            return IntegrationResult(
                success=False,
                message="Slack execution failed",
                error=str(e)
            )

    def _send_message(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Send a simple message to Slack"""
        channel = parameters.get("channel") or self.config.get("default_channel")
        text = parameters["text"]

        # Use webhook if available
        if self.config.get("webhook_url"):
            payload = {
                "text": text,
                "channel": channel,
                "username": parameters.get("username"),
                "icon_emoji": parameters.get("icon_emoji"),
                "thread_ts": parameters.get("thread_ts")
            }
            # Remove None values
            payload = {k: v for k, v in payload.items() if v is not None}

            response = requests.post(
                self.config["webhook_url"],
                json=payload,
                timeout=self.config.get("timeout", 10)
            )

            if response.status_code == 200:
                return IntegrationResult(
                    success=True,
                    message=f"Message sent to {channel or 'default channel'}",
                    data={"method": "webhook"}
                )
            else:
                return IntegrationResult(
                    success=False,
                    message=f"Failed to send message. Status: {response.status_code}",
                    error=response.text
                )

        # Use bot token API
        elif self.config.get("bot_token"):
            headers = {"Authorization": f"Bearer {self.config['bot_token']}"}
            payload = {
                "channel": channel,
                "text": text,
                "thread_ts": parameters.get("thread_ts")
            }

            response = requests.post(
                "https://slack.com/api/chat.postMessage",
                headers=headers,
                json=payload,
                timeout=self.config.get("timeout", 10)
            )

            data = response.json()
            if data.get("ok"):
                return IntegrationResult(
                    success=True,
                    message=f"Message sent to {channel}",
                    data={"method": "api", "ts": data.get("ts")}
                )
            else:
                return IntegrationResult(
                    success=False,
                    message=f"Failed to send message: {data.get('error')}",
                    error=data.get("error")
                )

        else:
            return IntegrationResult(
                success=False,
                message="No webhook URL or bot token configured",
                error="NO_AUTH_METHOD"
            )

    def _send_rich_message(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Send a rich message with attachments"""
        channel = parameters.get("channel") or self.config.get("default_channel")
        text = parameters["text"]

        # Build attachment
        attachment = {
            "color": parameters.get("color", "good"),
            "title": parameters.get("title"),
            "text": text
        }

        # Add fields if provided
        if parameters.get("fields"):
            try:
                fields = json.loads(parameters["fields"])
                attachment["fields"] = fields
            except json.JSONDecodeError:
                return IntegrationResult(
                    success=False,
                    message="Invalid JSON in fields parameter",
                    error="INVALID_JSON"
                )

        # Remove None values
        attachment = {k: v for k, v in attachment.items() if v is not None}

        # Use webhook
        if self.config.get("webhook_url"):
            payload = {
                "channel": channel,
                "attachments": [attachment]
            }

            response = requests.post(
                self.config["webhook_url"],
                json=payload,
                timeout=self.config.get("timeout", 10)
            )

            if response.status_code == 200:
                return IntegrationResult(
                    success=True,
                    message=f"Rich message sent to {channel or 'default channel'}",
                    data={"method": "webhook"}
                )
            else:
                return IntegrationResult(
                    success=False,
                    message=f"Failed to send rich message. Status: {response.status_code}",
                    error=response.text
                )

        # Use bot token API
        elif self.config.get("bot_token"):
            headers = {"Authorization": f"Bearer {self.config['bot_token']}"}
            payload = {
                "channel": channel,
                "text": text,
                "attachments": [attachment]
            }

            response = requests.post(
                "https://slack.com/api/chat.postMessage",
                headers=headers,
                json=payload,
                timeout=self.config.get("timeout", 10)
            )

            data = response.json()
            if data.get("ok"):
                return IntegrationResult(
                    success=True,
                    message=f"Rich message sent to {channel}",
                    data={"method": "api", "ts": data.get("ts")}
                )
            else:
                return IntegrationResult(
                    success=False,
                    message=f"Failed to send rich message: {data.get('error')}",
                    error=data.get("error")
                )

        else:
            return IntegrationResult(
                success=False,
                message="No webhook URL or bot token configured",
                error="NO_AUTH_METHOD"
            )

    def _upload_file(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Upload a file to Slack (requires bot token)"""
        if not self.config.get("bot_token"):
            return IntegrationResult(
                success=False,
                message="File upload requires bot token",
                error="BOT_TOKEN_REQUIRED"
            )

        import os
        file_path = parameters["file_path"]

        if not os.path.exists(file_path):
            return IntegrationResult(
                success=False,
                message=f"File not found: {file_path}",
                error="FILE_NOT_FOUND"
            )

        channel = parameters.get("channel") or self.config.get("default_channel")
        headers = {"Authorization": f"Bearer {self.config['bot_token']}"}

        with open(file_path, 'rb') as file_content:
            files = {'file': file_content}
            data = {
                'channels': channel,
                'title': parameters.get("title", os.path.basename(file_path)),
                'initial_comment': parameters.get("initial_comment", "")
            }

            response = requests.post(
                "https://slack.com/api/files.upload",
                headers=headers,
                files=files,
                data=data,
                timeout=self.config.get("timeout", 30)  # Longer timeout for file upload
            )

        response_data = response.json()
        if response_data.get("ok"):
            return IntegrationResult(
                success=True,
                message=f"File uploaded to {channel}",
                data={
                    "file_id": response_data.get("file", {}).get("id"),
                    "file_url": response_data.get("file", {}).get("url_private")
                }
            )
        else:
            return IntegrationResult(
                success=False,
                message=f"Failed to upload file: {response_data.get('error')}",
                error=response_data.get("error")
            )

    def _get_channel_info(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Get channel information (requires bot token)"""
        if not self.config.get("bot_token"):
            return IntegrationResult(
                success=False,
                message="Channel info requires bot token",
                error="BOT_TOKEN_REQUIRED"
            )

        headers = {"Authorization": f"Bearer {self.config['bot_token']}"}
        params = {"channel": parameters["channel"]}

        response = requests.get(
            "https://slack.com/api/conversations.info",
            headers=headers,
            params=params,
            timeout=self.config.get("timeout", 10)
        )

        data = response.json()
        if data.get("ok"):
            channel_info = data.get("channel", {})
            return IntegrationResult(
                success=True,
                message=f"Retrieved info for channel {parameters['channel']}",
                data={
                    "channel_id": channel_info.get("id"),
                    "channel_name": channel_info.get("name"),
                    "is_private": channel_info.get("is_private"),
                    "member_count": channel_info.get("num_members"),
                    "topic": channel_info.get("topic", {}).get("value"),
                    "purpose": channel_info.get("purpose", {}).get("value")
                }
            )
        else:
            return IntegrationResult(
                success=False,
                message=f"Failed to get channel info: {data.get('error')}",
                error=data.get("error")
            )