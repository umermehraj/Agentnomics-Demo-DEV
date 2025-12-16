"""
Workflow management API endpoints
"""

import json
from flask import Blueprint, request, jsonify
from flask_cors import cross_origin
from datetime import datetime
from typing import Dict, Any, List

from models import (
    db, WorkflowDefinition, WorkflowStep, WorkflowExecution,
    WorkflowStepExecution, IntegrationConfig, AgentCategory, AgentItem, DashboardTile
)
from .engine import workflow_engine
from .integrations.base import integration_manager

# Create blueprint for workflow API
workflow_bp = Blueprint('workflows', __name__, url_prefix='/api/workflows')


# ===== WORKFLOW DEFINITION ENDPOINTS =====

@workflow_bp.route('', methods=['GET'])
@cross_origin()
def list_workflows():
    """Get list of all workflows"""
    try:
        workflows = WorkflowDefinition.query.filter_by(is_active=True).all()
        return jsonify([workflow.to_dict() for workflow in workflows]), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('', methods=['POST'])
@cross_origin()
def create_workflow():
    """Create a new workflow"""
    try:
        data = request.get_json()

        # Validate required fields
        if not data.get('name'):
            return jsonify({"error": "Workflow name is required"}), 400

        workflow = WorkflowDefinition(
            name=data['name'],
            description=data.get('description', ''),
            version=data.get('version', '1.0.0'),
            schema_definition=data.get('schema_definition', {}),
            created_by=data.get('created_by', 'system')
        )

        db.session.add(workflow)
        db.session.flush()  # Get the workflow ID

        # Create workflow steps if provided
        if 'steps' in data and data['steps']:
            for step_data in data['steps']:
                step = WorkflowStep(
                    workflow_id=workflow.id,
                    step_name=step_data['step_name'],
                    step_type=step_data.get('step_type', 'action'),
                    order_index=step_data.get('order_index', 1),
                    integration_type=step_data.get('integration_type'),
                    execution_config=step_data.get('execution_config', {})
                )
                db.session.add(step)

        db.session.commit()

        return jsonify({
            "message": "Workflow created successfully",
            "workflow": workflow.to_dict()
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/<int:workflow_id>', methods=['GET'])
@cross_origin()
def get_workflow(workflow_id):
    """Get a specific workflow by ID"""
    try:
        workflow = WorkflowDefinition.query.get(workflow_id)
        if not workflow:
            return jsonify({"error": "Workflow not found"}), 404

        return jsonify(workflow.to_dict()), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/<int:workflow_id>', methods=['PUT'])
@cross_origin()
def update_workflow(workflow_id):
    """Update a workflow"""
    try:
        workflow = WorkflowDefinition.query.get(workflow_id)
        if not workflow:
            return jsonify({"error": "Workflow not found"}), 404

        data = request.get_json()

        # Update fields
        if 'name' in data:
            workflow.name = data['name']
        if 'description' in data:
            workflow.description = data['description']
        if 'version' in data:
            workflow.version = data['version']
        if 'schema_definition' in data:
            workflow.schema_definition = data['schema_definition']
        if 'is_active' in data:
            workflow.is_active = data['is_active']

        # Update workflow steps if provided
        if 'steps' in data:
            # Get existing steps
            existing_steps = {step.order_index: step for step in workflow.steps}
            new_steps_data = {step_data.get('order_index', i+1): step_data for i, step_data in enumerate(data['steps'])}

            # Update existing steps and create new ones
            for order_index, step_data in new_steps_data.items():
                if order_index in existing_steps:
                    # Update existing step
                    step = existing_steps[order_index]
                    step.step_name = step_data['step_name']
                    step.step_type = step_data.get('step_type', 'action')
                    step.integration_type = step_data.get('integration_type')
                    step.execution_config = step_data.get('execution_config', {})
                    step.updated_at = datetime.utcnow()
                else:
                    # Create new step
                    step = WorkflowStep(
                        workflow_id=workflow.id,
                        step_name=step_data['step_name'],
                        step_type=step_data.get('step_type', 'action'),
                        order_index=order_index,
                        integration_type=step_data.get('integration_type'),
                        execution_config=step_data.get('execution_config', {})
                    )
                    db.session.add(step)

            # Remove steps that are no longer needed (only if they have no executions)
            for order_index, step in existing_steps.items():
                if order_index not in new_steps_data:
                    # Check if step has executions
                    from models import WorkflowStepExecution
                    has_executions = WorkflowStepExecution.query.filter_by(step_id=step.id).count() > 0
                    if not has_executions:
                        db.session.delete(step)
                    # If it has executions, we keep it but mark it as inactive or moved to end

        workflow.updated_at = datetime.utcnow()
        db.session.commit()

        return jsonify({
            "message": "Workflow updated successfully",
            "workflow": workflow.to_dict()
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/<int:workflow_id>', methods=['DELETE'])
@cross_origin()
def delete_workflow(workflow_id):
    """Delete a workflow (soft delete by setting is_active=False)"""
    try:
        workflow = WorkflowDefinition.query.get(workflow_id)
        if not workflow:
            return jsonify({"error": "Workflow not found"}), 404

        workflow.is_active = False
        workflow.updated_at = datetime.utcnow()
        db.session.commit()

        return jsonify({"message": "Workflow deleted successfully"}), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


# ===== WORKFLOW STEP ENDPOINTS =====

@workflow_bp.route('/<int:workflow_id>/steps', methods=['GET'])
@cross_origin()
def list_workflow_steps(workflow_id):
    """Get all steps for a workflow"""
    try:
        workflow = WorkflowDefinition.query.get(workflow_id)
        if not workflow:
            return jsonify({"error": "Workflow not found"}), 404

        steps = WorkflowStep.query.filter_by(workflow_id=workflow_id).order_by(WorkflowStep.order_index).all()
        return jsonify([step.to_dict() for step in steps]), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/<int:workflow_id>/steps', methods=['POST'])
@cross_origin()
def create_workflow_step(workflow_id):
    """Create a new step in a workflow"""
    try:
        workflow = WorkflowDefinition.query.get(workflow_id)
        if not workflow:
            return jsonify({"error": "Workflow not found"}), 404

        data = request.get_json()

        # Validate required fields
        if not data.get('step_name'):
            return jsonify({"error": "Step name is required"}), 400
        if not data.get('step_type'):
            return jsonify({"error": "Step type is required"}), 400

        # Get next order index
        max_order = db.session.query(db.func.max(WorkflowStep.order_index)).filter_by(workflow_id=workflow_id).scalar()
        next_order = (max_order or 0) + 1

        step = WorkflowStep(
            workflow_id=workflow_id,
            step_name=data['step_name'],
            step_type=data['step_type'],
            order_index=data.get('order_index', next_order),
            field_definitions=data.get('field_definitions', {}),
            execution_config=data.get('execution_config', {}),
            integration_type=data.get('integration_type')
        )

        db.session.add(step)
        db.session.commit()

        return jsonify({
            "message": "Step created successfully",
            "step": step.to_dict()
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/<int:workflow_id>/steps/<int:step_id>', methods=['PUT'])
@cross_origin()
def update_workflow_step(workflow_id, step_id):
    """Update a workflow step"""
    try:
        step = WorkflowStep.query.filter_by(id=step_id, workflow_id=workflow_id).first()
        if not step:
            return jsonify({"error": "Step not found"}), 404

        data = request.get_json()

        # Update fields
        if 'step_name' in data:
            step.step_name = data['step_name']
        if 'step_type' in data:
            step.step_type = data['step_type']
        if 'order_index' in data:
            step.order_index = data['order_index']
        if 'field_definitions' in data:
            step.field_definitions = data['field_definitions']
        if 'execution_config' in data:
            step.execution_config = data['execution_config']
        if 'integration_type' in data:
            step.integration_type = data['integration_type']

        step.updated_at = datetime.utcnow()
        db.session.commit()

        return jsonify({
            "message": "Step updated successfully",
            "step": step.to_dict()
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/<int:workflow_id>/steps/<int:step_id>', methods=['DELETE'])
@cross_origin()
def delete_workflow_step(workflow_id, step_id):
    """Delete a workflow step"""
    try:
        step = WorkflowStep.query.filter_by(id=step_id, workflow_id=workflow_id).first()
        if not step:
            return jsonify({"error": "Step not found"}), 404

        db.session.delete(step)
        db.session.commit()

        return jsonify({"message": "Step deleted successfully"}), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


# ===== WORKFLOW EXECUTION ENDPOINTS =====

@workflow_bp.route('/<int:workflow_id>/execute', methods=['POST'])
@cross_origin()
def execute_workflow(workflow_id):
    """Execute a workflow"""
    try:
        data = request.get_json() or {}
        input_parameters = data.get('input_parameters', {})
        executed_by = data.get('executed_by', 'api_user')

        # Execute the workflow
        result = workflow_engine.execute_workflow(
            workflow_id=workflow_id,
            input_parameters=input_parameters,
            executed_by=executed_by
        )

        status_code = 200 if result.get('success') else 400
        return jsonify(result), status_code

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/executions', methods=['GET'])
@cross_origin()
def list_executions():
    """Get list of workflow executions"""
    try:
        workflow_id = request.args.get('workflow_id', type=int)
        limit = request.args.get('limit', 50, type=int)
        offset = request.args.get('offset', 0, type=int)

        query = WorkflowExecution.query

        if workflow_id:
            query = query.filter_by(workflow_id=workflow_id)

        executions = query.order_by(WorkflowExecution.created_at.desc()).offset(offset).limit(limit).all()

        return jsonify([execution.to_dict() for execution in executions]), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/executions/<int:execution_id>', methods=['GET'])
@cross_origin()
def get_execution(execution_id):
    """Get details of a specific execution"""
    try:
        result = workflow_engine.get_execution_status(execution_id)
        if not result:
            return jsonify({"error": "Execution not found"}), 404

        return jsonify(result), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/executions/<int:execution_id>/cancel', methods=['POST'])
@cross_origin()
def cancel_execution(execution_id):
    """Cancel a running execution"""
    try:
        success = workflow_engine.cancel_execution(execution_id)

        if success:
            return jsonify({"message": "Execution cancelled successfully"}), 200
        else:
            return jsonify({"error": "Failed to cancel execution"}), 400

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ===== INTEGRATION ENDPOINTS =====

@workflow_bp.route('/integrations', methods=['GET'])
@cross_origin()
def list_integrations():
    """Get list of available integrations"""
    try:
        integrations = []

        # Get registered integrations from integration manager
        for name in integration_manager.list_integrations():
            integration = integration_manager.get_integration(name)
            if integration:
                schema = integration.get_schema()
                integrations.append(schema)

        return jsonify(integrations), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/integrations/<integration_name>/schema', methods=['GET'])
@cross_origin()
def get_integration_schema(integration_name):
    """Get schema for a specific integration"""
    try:
        schema = integration_manager.get_integration_schema(integration_name)
        if not schema:
            return jsonify({"error": "Integration not found"}), 404

        return jsonify(schema), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/integrations/<integration_name>/test', methods=['POST'])
@cross_origin()
def test_integration(integration_name):
    """Test an integration configuration"""
    try:
        data = request.get_json()
        config = data.get('config', {})

        # Get integration class
        integration = integration_manager.get_integration(integration_name)
        if not integration:
            return jsonify({"error": "Integration not found"}), 404

        # Create a test instance with the provided config
        from .integrations.email import EmailIntegration
        from .integrations.slack import SlackIntegration
        from .integrations.google_docs import GoogleDocsIntegration
        from .integrations.sms import SMSIntegration

        integration_classes = {
            'email': EmailIntegration,
            'slack': SlackIntegration,
            'google_docs': GoogleDocsIntegration,
            'sms': SMSIntegration
        }

        integration_class = integration_classes.get(integration_name)
        if not integration_class:
            return jsonify({"error": "Integration class not found"}), 404

        test_integration = integration_class(config)
        result = test_integration.test_connection()

        return jsonify({
            "success": result.success,
            "message": result.message,
            "error": result.error
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ===== AGENT-SPECIFIC WORKFLOW ENDPOINTS =====

@workflow_bp.route('/agents/by-label/<agent_label>/workflows', methods=['POST'])
@cross_origin()
def create_agent_workflow_by_label(agent_label):
    """Create or get workflow for agent by label (frontend-friendly)"""
    try:
        # Find agent by label
        agent = AgentCategory.query.filter_by(label=agent_label).first()
        if not agent:
            return jsonify({"error": f"Agent not found with label: {agent_label}"}), 404

        # Delegate to the existing endpoint logic
        return create_agent_workflow(agent.id)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/agents/<int:agent_id>/workflows', methods=['GET'])
@cross_origin()
def get_agent_workflows(agent_id):
    """Get all workflows associated with a specific agent"""
    try:
        # Verify agent exists
        agent = AgentCategory.query.get(agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        # Get workflows for this agent
        workflows = WorkflowDefinition.query.filter_by(
            agent_id=agent_id,
            is_active=True
        ).all()

        return jsonify([workflow.to_dict() for workflow in workflows]), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/agents/<int:agent_id>/documents', methods=['GET'])
@cross_origin()
def get_agent_documents(agent_id):
    """Get all documents associated with a specific agent"""
    try:
        # Verify agent exists
        agent = AgentCategory.query.get(agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        # Get all items (documents) for this agent
        items = AgentItem.query.filter_by(category_id=agent_id).all()

        return jsonify({
            'agent': {
                'id': agent.id,
                'label': agent.label,
                'icon': agent.icon,
                'description': agent.description
            },
            'documents': [item.to_dict() for item in items]
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/agents/<int:agent_id>/dashboard-tiles', methods=['GET'])
@cross_origin()
def get_agent_dashboard_tiles(agent_id):
    """Get all dashboard tiles for a specific agent"""
    try:
        # Verify agent exists
        agent = AgentCategory.query.get(agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        # Get all dashboard tiles for this agent's label
        from sqlalchemy import select
        tiles = db.session.execute(
            select(DashboardTile).where(DashboardTile.agent_label == agent.label)
        ).scalars().all()

        return jsonify([tile.to_dict() for tile in tiles]), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/agents/<int:agent_id>/workflows', methods=['POST'])
@cross_origin()
def create_agent_workflow(agent_id):
    """Create a new workflow for a specific agent with prepopulated agent block and dashboard queries"""
    try:
        # Verify agent exists
        agent = AgentCategory.query.get(agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        # Check if workflow already exists for this agent
        existing_workflow = WorkflowDefinition.query.filter_by(
            agent_id=agent_id,
            is_active=True
        ).first()

        if existing_workflow:
            return jsonify({
                "message": "Agent workflow already exists",
                "workflow": existing_workflow.to_dict()
            }), 200

        data = request.get_json()

        # Get agent documents
        items = AgentItem.query.filter_by(category_id=agent_id).all()
        documents = [item.to_dict() for item in items]

        # Get dashboard tiles for this agent
        from sqlalchemy import select
        tiles = db.session.execute(
            select(DashboardTile).where(DashboardTile.agent_label == agent.label)
        ).scalars().all()

        # Create nodes list starting with agent block
        nodes = []
        connections = []

        # Position agent block on the left
        agent_block = {
            'id': 'agent_block_1',
            'type': 'agent',
            'x': 100,
            'y': 250,
            'locked': True,  # Cannot be deleted
            'data': {
                'name': agent.label,
                'agent_id': agent.id,
                'agent_label': agent.label,
                'description': agent.description or '',
                'documents': documents,
                'config': {
                    'retrieval_mode': 'hybrid',
                    'top_k': 10,
                    'similarity_threshold': 0.7,
                    'enable_reranking': True
                }
            }
        }
        nodes.append(agent_block)

        # Create dashboard query blocks (positioned on the right)
        dashboard_blocks = []
        for idx, tile in enumerate(tiles):
            block_id = f'dashboard_query_{idx + 1}'
            dashboard_block = {
                'id': block_id,
                'type': 'dashboard_query',
                'x': 600,
                'y': 100 + (idx * 200),  # Vertical spacing of 200px
                'data': {
                    'name': tile.name,
                    'tile_id': tile.id,
                    'description': tile.description or '',
                    'query': tile.query,
                    'variables': tile.variables or '',
                    'report_file': tile.report_file,
                    'report_path': tile.report_path
                }
            }
            nodes.append(dashboard_block)
            dashboard_blocks.append(block_id)

        # Create connections from agent block to each dashboard query
        for block_id in dashboard_blocks:
            connections.append({
                'id': f'conn_agent_to_{block_id}',
                'from': 'agent_block_1',
                'to': block_id,
                'sourceHandle': 'output',
                'targetHandle': 'input'
            })

        # Create workflow with agent association
        workflow = WorkflowDefinition(
            name=data.get('name', f'{agent.label} Workflow'),
            description=data.get('description', f'Workflow for {agent.label} agent'),
            version='1.0.0',
            agent_id=agent.id,
            agent_label=agent.label,
            schema_definition={
                'input_fields': data.get('input_fields', []),
                'visual_layout': {
                    'nodes': nodes,
                    'connections': connections
                }
            },
            created_by=data.get('created_by', 'system')
        )

        db.session.add(workflow)
        db.session.commit()

        return jsonify({
            "message": "Agent workflow created successfully",
            "workflow": workflow.to_dict()
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


# ===== WORKFLOW TEMPLATES =====

@workflow_bp.route('/templates', methods=['GET'])
@cross_origin()
def list_workflow_templates():
    """Get list of workflow templates"""
    try:
        # For now, return some predefined templates
        templates = [
            {
                "id": "email_notification",
                "name": "Email Notification",
                "description": "Send email notifications based on conditions",
                "category": "communication",
                "steps": [
                    {
                        "step_name": "Check Condition",
                        "step_type": "condition",
                        "order_index": 1,
                        "execution_config": {
                            "condition": "${trigger_condition}"
                        }
                    },
                    {
                        "step_name": "Send Email",
                        "step_type": "action",
                        "order_index": 2,
                        "integration_type": "email",
                        "execution_config": {
                            "action": "send_email",
                            "parameters": {
                                "to": "${recipient_email}",
                                "subject": "${email_subject}",
                                "body": "${email_body}"
                            },
                            "execute_if": "${condition_1_result}"
                        }
                    }
                ]
            },
            {
                "id": "slack_alert",
                "name": "Slack Alert",
                "description": "Send alerts to Slack channels",
                "category": "communication",
                "steps": [
                    {
                        "step_name": "Send Slack Message",
                        "step_type": "action",
                        "order_index": 1,
                        "integration_type": "slack",
                        "execution_config": {
                            "action": "send_message",
                            "parameters": {
                                "channel": "${slack_channel}",
                                "text": "${alert_message}"
                            }
                        }
                    }
                ]
            },
            {
                "id": "document_generation",
                "name": "Document Generation",
                "description": "Generate and share Google Docs",
                "category": "documentation",
                "steps": [
                    {
                        "step_name": "Create Document",
                        "step_type": "action",
                        "order_index": 1,
                        "integration_type": "google_docs",
                        "execution_config": {
                            "action": "create_document",
                            "parameters": {
                                "title": "${document_title}",
                                "content": "${document_content}"
                            }
                        }
                    },
                    {
                        "step_name": "Share Document",
                        "step_type": "action",
                        "order_index": 2,
                        "integration_type": "google_docs",
                        "execution_config": {
                            "action": "share_document",
                            "parameters": {
                                "document_id": "${step_1.data.document_id}",
                                "email_addresses": "${share_with_emails}",
                                "role": "reader"
                            }
                        }
                    }
                ]
            }
        ]

        return jsonify(templates), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@workflow_bp.route('/templates/<template_id>/create', methods=['POST'])
@cross_origin()
def create_from_template(template_id):
    """Create a new workflow from a template"""
    try:
        data = request.get_json()
        workflow_name = data.get('name')
        template_parameters = data.get('parameters', {})

        if not workflow_name:
            return jsonify({"error": "Workflow name is required"}), 400

        # Get template (this would normally come from a database)
        templates = {
            "email_notification": {
                "name": "Email Notification Template",
                "description": "Email notification workflow template",
                "steps": [
                    {
                        "step_name": "Check Condition",
                        "step_type": "condition",
                        "order_index": 1,
                        "execution_config": {
                            "condition": "${trigger_condition}"
                        }
                    },
                    {
                        "step_name": "Send Email",
                        "step_type": "action",
                        "order_index": 2,
                        "integration_type": "email",
                        "execution_config": {
                            "action": "send_email",
                            "parameters": {
                                "to": "${recipient_email}",
                                "subject": "${email_subject}",
                                "body": "${email_body}"
                            },
                            "execute_if": "${condition_1_result}"
                        }
                    }
                ]
            }
        }

        template = templates.get(template_id)
        if not template:
            return jsonify({"error": "Template not found"}), 404

        # Create workflow from template
        workflow = WorkflowDefinition(
            name=workflow_name,
            description=data.get('description', template['description']),
            version='1.0.0',
            created_by=data.get('created_by', 'system')
        )

        db.session.add(workflow)
        db.session.flush()  # Get the workflow ID

        # Create steps from template
        for step_data in template['steps']:
            step = WorkflowStep(
                workflow_id=workflow.id,
                step_name=step_data['step_name'],
                step_type=step_data['step_type'],
                order_index=step_data['order_index'],
                execution_config=step_data.get('execution_config', {}),
                integration_type=step_data.get('integration_type')
            )
            db.session.add(step)

        db.session.commit()

        return jsonify({
            "message": "Workflow created from template successfully",
            "workflow": workflow.to_dict()
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500