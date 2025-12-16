"""
Example workflows and usage demonstrations for the dynamic workflow system
"""

import json
from datetime import datetime
from models import db, WorkflowDefinition, WorkflowStep
from .engine import workflow_engine


def create_email_notification_workflow():
    """Create a sample email notification workflow"""

    # Create workflow definition
    workflow = WorkflowDefinition(
        name="Email Notification Workflow",
        description="Send email notifications based on conditions",
        version="1.0.0",
        schema_definition={
            "input_fields": [
                {
                    "field_name": "recipient_email",
                    "field_type": "text",
                    "label": "Recipient Email",
                    "required": True
                },
                {
                    "field_name": "subject",
                    "field_type": "text",
                    "label": "Email Subject",
                    "required": True
                },
                {
                    "field_name": "message",
                    "field_type": "text",
                    "label": "Email Message",
                    "required": True
                },
                {
                    "field_name": "send_condition",
                    "field_type": "boolean",
                    "label": "Should Send Email",
                    "default_value": True
                }
            ]
        },
        created_by="system"
    )

    db.session.add(workflow)
    db.session.flush()  # Get workflow ID

    # Step 1: Check condition
    condition_step = WorkflowStep(
        workflow_id=workflow.id,
        step_name="Check Send Condition",
        step_type="condition",
        order_index=1,
        execution_config={
            "condition": "${send_condition}"
        }
    )
    db.session.add(condition_step)

    # Step 2: Send email
    email_step = WorkflowStep(
        workflow_id=workflow.id,
        step_name="Send Email Notification",
        step_type="action",
        order_index=2,
        integration_type="email",
        execution_config={
            "action": "send_email",
            "parameters": {
                "to": "${recipient_email}",
                "subject": "${subject}",
                "body": "${message}"
            },
            "execute_if": "${condition_1_result}"
        }
    )
    db.session.add(email_step)

    db.session.commit()
    return workflow


def create_slack_alert_workflow():
    """Create a sample Slack alert workflow"""

    workflow = WorkflowDefinition(
        name="Slack Alert Workflow",
        description="Send alerts to Slack channels with optional escalation",
        version="1.0.0",
        schema_definition={
            "input_fields": [
                {
                    "field_name": "alert_message",
                    "field_type": "text",
                    "label": "Alert Message",
                    "required": True
                },
                {
                    "field_name": "slack_channel",
                    "field_type": "text",
                    "label": "Slack Channel",
                    "default_value": "#alerts"
                },
                {
                    "field_name": "severity",
                    "field_type": "dropdown",
                    "label": "Severity Level",
                    "options": ["low", "medium", "high", "critical"],
                    "default_value": "medium"
                }
            ]
        },
        created_by="system"
    )

    db.session.add(workflow)
    db.session.flush()

    # Step 1: Send initial alert
    slack_step = WorkflowStep(
        workflow_id=workflow.id,
        step_name="Send Slack Alert",
        step_type="action",
        order_index=1,
        integration_type="slack",
        execution_config={
            "action": "send_rich_message",
            "parameters": {
                "channel": "${slack_channel}",
                "text": "${alert_message}",
                "color": "warning"
            }
        }
    )
    db.session.add(slack_step)

    # Step 2: Check if critical and send to escalation channel
    escalation_step = WorkflowStep(
        workflow_id=workflow.id,
        step_name="Escalate if Critical",
        step_type="action",
        order_index=2,
        integration_type="slack",
        execution_config={
            "action": "send_message",
            "parameters": {
                "channel": "#critical-alerts",
                "text": "🚨 CRITICAL ALERT: ${alert_message}"
            },
            "execute_if": "${severity} == critical"
        }
    )
    db.session.add(escalation_step)

    db.session.commit()
    return workflow


def create_document_generation_workflow():
    """Create a sample document generation workflow"""

    workflow = WorkflowDefinition(
        name="Document Generation Workflow",
        description="Generate Google Docs and share with stakeholders",
        version="1.0.0",
        schema_definition={
            "input_fields": [
                {
                    "field_name": "document_title",
                    "field_type": "text",
                    "label": "Document Title",
                    "required": True
                },
                {
                    "field_name": "content",
                    "field_type": "text",
                    "label": "Document Content",
                    "required": True
                },
                {
                    "field_name": "share_emails",
                    "field_type": "text",
                    "label": "Share with Emails (comma-separated)",
                    "required": True
                }
            ]
        },
        created_by="system"
    )

    db.session.add(workflow)
    db.session.flush()

    # Step 1: Create document
    create_doc_step = WorkflowStep(
        workflow_id=workflow.id,
        step_name="Create Google Doc",
        step_type="action",
        order_index=1,
        integration_type="google_docs",
        execution_config={
            "action": "create_document",
            "parameters": {
                "title": "${document_title}",
                "content": "${content}"
            }
        }
    )
    db.session.add(create_doc_step)

    # Step 2: Share document
    share_doc_step = WorkflowStep(
        workflow_id=workflow.id,
        step_name="Share Document",
        step_type="action",
        order_index=2,
        integration_type="google_docs",
        execution_config={
            "action": "share_document",
            "parameters": {
                "document_id": "${step_1.data.document_id}",
                "email_addresses": "${share_emails}",
                "role": "commenter"
            }
        }
    )
    db.session.add(share_doc_step)

    # Step 3: Send notification email
    notify_step = WorkflowStep(
        workflow_id=workflow.id,
        step_name="Send Notification",
        step_type="action",
        order_index=3,
        integration_type="email",
        execution_config={
            "action": "send_email",
            "parameters": {
                "to": "${share_emails}",
                "subject": "New Document: ${document_title}",
                "body": "A new document has been created and shared with you: ${step_1.data.document_url}"
            }
        }
    )
    db.session.add(notify_step)

    db.session.commit()
    return workflow


def demo_workflow_execution():
    """Demonstrate workflow execution"""

    print("Creating sample workflows...")

    # Create sample workflows
    email_workflow = create_email_notification_workflow()
    slack_workflow = create_slack_alert_workflow()
    doc_workflow = create_document_generation_workflow()

    print(f"Created workflows:")
    print(f"- Email Notification: ID {email_workflow.id}")
    print(f"- Slack Alert: ID {slack_workflow.id}")
    print(f"- Document Generation: ID {doc_workflow.id}")

    # Example: Execute email notification workflow
    print("\nExecuting email notification workflow...")
    email_result = workflow_engine.execute_workflow(
        workflow_id=email_workflow.id,
        input_parameters={
            "recipient_email": "user@example.com",
            "subject": "Test Notification",
            "message": "This is a test email from the workflow system.",
            "send_condition": True
        },
        executed_by="demo_user"
    )

    print(f"Email workflow result: {email_result}")

    # Example: Execute Slack alert workflow
    print("\nExecuting Slack alert workflow...")
    slack_result = workflow_engine.execute_workflow(
        workflow_id=slack_workflow.id,
        input_parameters={
            "alert_message": "System performance degraded",
            "slack_channel": "#alerts",
            "severity": "high"
        },
        executed_by="demo_user"
    )

    print(f"Slack workflow result: {slack_result}")

    return {
        "email_workflow": email_workflow.to_dict(),
        "slack_workflow": slack_workflow.to_dict(),
        "doc_workflow": doc_workflow.to_dict(),
        "email_result": email_result,
        "slack_result": slack_result
    }


if __name__ == "__main__":
    # Run demo
    demo_results = demo_workflow_execution()
    print(json.dumps(demo_results, indent=2))