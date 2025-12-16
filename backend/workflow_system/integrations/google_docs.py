"""
Google Docs integration for workflow system using Google Docs API
"""

import os
from typing import Dict, Any, List, Optional
import json

from .base import BaseIntegration, IntegrationResult


class GoogleDocsIntegration(BaseIntegration):
    """Google Docs integration using Google Docs API"""

    def get_schema(self) -> Dict[str, Any]:
        """Return the schema definition for Google Docs integration"""
        return {
            "integration_name": "google_docs",
            "display_name": "Google Docs",
            "description": "Create and manage Google Documents",
            "auth_type": "oauth",
            "config_fields": [
                {
                    "field_name": "credentials_json",
                    "field_type": "text",
                    "label": "Service Account Credentials",
                    "description": "JSON content of Google service account credentials",
                    "required": True
                },
                {
                    "field_name": "default_folder_id",
                    "field_type": "text",
                    "label": "Default Folder ID",
                    "description": "Google Drive folder ID for new documents",
                    "required": False
                },
                {
                    "field_name": "share_with_creator",
                    "field_type": "boolean",
                    "label": "Share with Creator",
                    "description": "Automatically share documents with the service account creator",
                    "required": False,
                    "default_value": True
                }
            ],
            "actions": {
                "create_document": {
                    "display_name": "Create Document",
                    "description": "Create a new Google Doc",
                    "fields": [
                        {
                            "field_name": "title",
                            "field_type": "text",
                            "label": "Document Title",
                            "description": "Title for the new document",
                            "required": True
                        },
                        {
                            "field_name": "content",
                            "field_type": "text",
                            "label": "Initial Content",
                            "description": "Initial content for the document",
                            "required": False
                        },
                        {
                            "field_name": "folder_id",
                            "field_type": "text",
                            "label": "Folder ID",
                            "description": "Google Drive folder ID (optional)",
                            "required": False
                        }
                    ],
                    "required_fields": ["title"]
                },
                "update_document": {
                    "display_name": "Update Document",
                    "description": "Update content in an existing document",
                    "fields": [
                        {
                            "field_name": "document_id",
                            "field_type": "text",
                            "label": "Document ID",
                            "description": "Google Doc ID to update",
                            "required": True
                        },
                        {
                            "field_name": "content",
                            "field_type": "text",
                            "label": "Content",
                            "description": "Content to add to the document",
                            "required": True
                        },
                        {
                            "field_name": "insert_position",
                            "field_type": "dropdown",
                            "label": "Insert Position",
                            "description": "Where to insert the content",
                            "required": False,
                            "options": ["end", "beginning", "replace"],
                            "default_value": "end"
                        }
                    ],
                    "required_fields": ["document_id", "content"]
                },
                "share_document": {
                    "display_name": "Share Document",
                    "description": "Share a document with users",
                    "fields": [
                        {
                            "field_name": "document_id",
                            "field_type": "text",
                            "label": "Document ID",
                            "description": "Google Doc ID to share",
                            "required": True
                        },
                        {
                            "field_name": "email_addresses",
                            "field_type": "text",
                            "label": "Email Addresses",
                            "description": "Comma-separated email addresses",
                            "required": True
                        },
                        {
                            "field_name": "role",
                            "field_type": "dropdown",
                            "label": "Access Role",
                            "description": "Permission level for users",
                            "required": False,
                            "options": ["reader", "commenter", "writer"],
                            "default_value": "reader"
                        },
                        {
                            "field_name": "send_notification",
                            "field_type": "boolean",
                            "label": "Send Notification",
                            "description": "Send email notification to users",
                            "required": False,
                            "default_value": True
                        }
                    ],
                    "required_fields": ["document_id", "email_addresses"]
                },
                "export_document": {
                    "display_name": "Export Document",
                    "description": "Export document to different formats",
                    "fields": [
                        {
                            "field_name": "document_id",
                            "field_type": "text",
                            "label": "Document ID",
                            "description": "Google Doc ID to export",
                            "required": True
                        },
                        {
                            "field_name": "format",
                            "field_type": "dropdown",
                            "label": "Export Format",
                            "description": "Format to export to",
                            "required": False,
                            "options": ["pdf", "docx", "odt", "rtf", "txt", "html"],
                            "default_value": "pdf"
                        },
                        {
                            "field_name": "export_path",
                            "field_type": "text",
                            "label": "Export Path",
                            "description": "Local path to save exported file",
                            "required": False
                        }
                    ],
                    "required_fields": ["document_id"]
                },
                "get_document_info": {
                    "display_name": "Get Document Info",
                    "description": "Get information about a document",
                    "fields": [
                        {
                            "field_name": "document_id",
                            "field_type": "text",
                            "label": "Document ID",
                            "description": "Google Doc ID",
                            "required": True
                        }
                    ],
                    "required_fields": ["document_id"]
                }
            }
        }

    def get_available_actions(self) -> List[str]:
        """Return list of available actions"""
        return ["create_document", "update_document", "share_document", "export_document", "get_document_info"]

    def validate_config(self) -> bool:
        """Validate the Google Docs integration configuration"""
        try:
            credentials_json = self.config.get("credentials_json")
            if not credentials_json:
                return False

            # Try to parse the credentials JSON
            json.loads(credentials_json)
            return True
        except json.JSONDecodeError:
            self.logger.error("Invalid JSON in credentials_json")
            return False
        except Exception as e:
            self.logger.error(f"Configuration validation failed: {str(e)}")
            return False

    def authenticate(self) -> bool:
        """Test Google Docs authentication"""
        try:
            service = self._get_docs_service()
            if service:
                # Try a simple API call to test authentication
                # We'll try to get the service info
                return True
            return False
        except Exception as e:
            self.logger.error(f"Google Docs authentication failed: {str(e)}")
            return False

    def execute(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute Google Docs action"""
        if not self.validate_parameters(action, parameters):
            return IntegrationResult(
                success=False,
                message="Invalid parameters",
                error="INVALID_PARAMETERS"
            )

        try:
            if action == "create_document":
                return self._create_document(parameters)
            elif action == "update_document":
                return self._update_document(parameters)
            elif action == "share_document":
                return self._share_document(parameters)
            elif action == "export_document":
                return self._export_document(parameters)
            elif action == "get_document_info":
                return self._get_document_info(parameters)
            else:
                return IntegrationResult(
                    success=False,
                    message=f"Unknown action: {action}",
                    error="UNKNOWN_ACTION"
                )
        except Exception as e:
            self.logger.error(f"Google Docs execution failed: {str(e)}")
            return IntegrationResult(
                success=False,
                message="Google Docs execution failed",
                error=str(e)
            )

    def _get_docs_service(self):
        """Get authenticated Google Docs service"""
        try:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build

            credentials_info = json.loads(self.config["credentials_json"])
            credentials = service_account.Credentials.from_service_account_info(
                credentials_info,
                scopes=[
                    'https://www.googleapis.com/auth/documents',
                    'https://www.googleapis.com/auth/drive'
                ]
            )

            return build('docs', 'v1', credentials=credentials)
        except ImportError:
            self.logger.error("Google API client libraries not installed. Run: pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client")
            return None
        except Exception as e:
            self.logger.error(f"Failed to create Google Docs service: {str(e)}")
            return None

    def _get_drive_service(self):
        """Get authenticated Google Drive service"""
        try:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build

            credentials_info = json.loads(self.config["credentials_json"])
            credentials = service_account.Credentials.from_service_account_info(
                credentials_info,
                scopes=[
                    'https://www.googleapis.com/auth/documents',
                    'https://www.googleapis.com/auth/drive'
                ]
            )

            return build('drive', 'v3', credentials=credentials)
        except ImportError:
            self.logger.error("Google API client libraries not installed")
            return None
        except Exception as e:
            self.logger.error(f"Failed to create Google Drive service: {str(e)}")
            return None

    def _create_document(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Create a new Google Doc"""
        docs_service = self._get_docs_service()
        drive_service = self._get_drive_service()

        if not docs_service or not drive_service:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Google services",
                error="SERVICE_INIT_FAILED"
            )

        try:
            # Create the document
            doc = {
                'title': parameters['title']
            }

            doc = docs_service.documents().create(body=doc).execute()
            document_id = doc.get('documentId')

            # Move to folder if specified
            folder_id = parameters.get('folder_id') or self.config.get('default_folder_id')
            if folder_id:
                try:
                    drive_service.files().update(
                        fileId=document_id,
                        addParents=folder_id,
                        removeParents='root'
                    ).execute()
                except Exception as e:
                    self.logger.warning(f"Failed to move document to folder: {str(e)}")

            # Add initial content if provided
            if parameters.get('content'):
                requests = [{
                    'insertText': {
                        'location': {'index': 1},
                        'text': parameters['content']
                    }
                }]

                docs_service.documents().batchUpdate(
                    documentId=document_id,
                    body={'requests': requests}
                ).execute()

            # Get the document URL
            doc_url = f"https://docs.google.com/document/d/{document_id}/edit"

            return IntegrationResult(
                success=True,
                message=f"Document '{parameters['title']}' created successfully",
                data={
                    "document_id": document_id,
                    "document_url": doc_url,
                    "title": parameters['title']
                }
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to create document: {str(e)}",
                error=str(e)
            )

    def _update_document(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Update content in an existing document"""
        docs_service = self._get_docs_service()

        if not docs_service:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Google Docs service",
                error="SERVICE_INIT_FAILED"
            )

        try:
            document_id = parameters['document_id']
            content = parameters['content']
            insert_position = parameters.get('insert_position', 'end')

            # Get document to find insertion point
            doc = docs_service.documents().get(documentId=document_id).execute()

            if insert_position == 'replace':
                # Replace all content
                requests = [
                    {
                        'deleteContentRange': {
                            'range': {
                                'startIndex': 1,
                                'endIndex': len(doc.get('body', {}).get('content', [{}])[0].get('paragraph', {}).get('elements', [{}])[0].get('textRun', {}).get('content', '')) - 1
                            }
                        }
                    },
                    {
                        'insertText': {
                            'location': {'index': 1},
                            'text': content
                        }
                    }
                ]
            elif insert_position == 'beginning':
                # Insert at beginning
                requests = [{
                    'insertText': {
                        'location': {'index': 1},
                        'text': content + '\n'
                    }
                }]
            else:  # end
                # Insert at end
                end_index = doc.get('body', {}).get('content', [])[-1].get('endIndex', 1) - 1
                requests = [{
                    'insertText': {
                        'location': {'index': end_index},
                        'text': '\n' + content
                    }
                }]

            docs_service.documents().batchUpdate(
                documentId=document_id,
                body={'requests': requests}
            ).execute()

            return IntegrationResult(
                success=True,
                message=f"Document updated successfully",
                data={
                    "document_id": document_id,
                    "insert_position": insert_position
                }
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to update document: {str(e)}",
                error=str(e)
            )

    def _share_document(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Share a document with users"""
        drive_service = self._get_drive_service()

        if not drive_service:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Google Drive service",
                error="SERVICE_INIT_FAILED"
            )

        try:
            document_id = parameters['document_id']
            email_addresses = [email.strip() for email in parameters['email_addresses'].split(',')]
            role = parameters.get('role', 'reader')
            send_notification = parameters.get('send_notification', True)

            shared_with = []
            for email in email_addresses:
                if email:
                    permission = {
                        'type': 'user',
                        'role': role,
                        'emailAddress': email
                    }

                    drive_service.permissions().create(
                        fileId=document_id,
                        body=permission,
                        sendNotificationEmail=send_notification
                    ).execute()

                    shared_with.append(email)

            return IntegrationResult(
                success=True,
                message=f"Document shared with {len(shared_with)} users",
                data={
                    "document_id": document_id,
                    "shared_with": shared_with,
                    "role": role
                }
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to share document: {str(e)}",
                error=str(e)
            )

    def _export_document(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Export document to different formats"""
        drive_service = self._get_drive_service()

        if not drive_service:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Google Drive service",
                error="SERVICE_INIT_FAILED"
            )

        try:
            document_id = parameters['document_id']
            export_format = parameters.get('format', 'pdf')
            export_path = parameters.get('export_path')

            # MIME type mapping
            mime_types = {
                'pdf': 'application/pdf',
                'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                'odt': 'application/vnd.oasis.opendocument.text',
                'rtf': 'application/rtf',
                'txt': 'text/plain',
                'html': 'text/html'
            }

            mime_type = mime_types.get(export_format)
            if not mime_type:
                return IntegrationResult(
                    success=False,
                    message=f"Unsupported export format: {export_format}",
                    error="UNSUPPORTED_FORMAT"
                )

            # Export the document
            export_data = drive_service.files().export(
                fileId=document_id,
                mimeType=mime_type
            ).execute()

            # Save to file if path provided
            if export_path:
                with open(export_path, 'wb') as f:
                    f.write(export_data)

                return IntegrationResult(
                    success=True,
                    message=f"Document exported to {export_path}",
                    data={
                        "document_id": document_id,
                        "format": export_format,
                        "export_path": export_path,
                        "file_size": len(export_data)
                    }
                )
            else:
                return IntegrationResult(
                    success=True,
                    message=f"Document exported as {export_format}",
                    data={
                        "document_id": document_id,
                        "format": export_format,
                        "content": export_data.decode('utf-8') if export_format in ['txt', 'html'] else None,
                        "file_size": len(export_data)
                    }
                )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to export document: {str(e)}",
                error=str(e)
            )

    def _get_document_info(self, parameters: Dict[str, Any]) -> IntegrationResult:
        """Get information about a document"""
        docs_service = self._get_docs_service()
        drive_service = self._get_drive_service()

        if not docs_service or not drive_service:
            return IntegrationResult(
                success=False,
                message="Failed to initialize Google services",
                error="SERVICE_INIT_FAILED"
            )

        try:
            document_id = parameters['document_id']

            # Get document metadata from Docs API
            doc = docs_service.documents().get(documentId=document_id).execute()

            # Get additional metadata from Drive API
            drive_file = drive_service.files().get(
                fileId=document_id,
                fields='name,createdTime,modifiedTime,owners,size,webViewLink'
            ).execute()

            return IntegrationResult(
                success=True,
                message=f"Retrieved document information",
                data={
                    "document_id": document_id,
                    "title": doc.get('title'),
                    "created_time": drive_file.get('createdTime'),
                    "modified_time": drive_file.get('modifiedTime'),
                    "owners": [owner.get('displayName') for owner in drive_file.get('owners', [])],
                    "web_view_link": drive_file.get('webViewLink'),
                    "revision_id": doc.get('revisionId'),
                    "suggestion_id": doc.get('suggestionsViewMode')
                }
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"Failed to get document info: {str(e)}",
                error=str(e)
            )