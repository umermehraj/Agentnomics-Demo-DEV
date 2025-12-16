from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.postgresql import UUID, TEXT, TIMESTAMP, JSONB
from datetime import datetime
import uuid
import json
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

AGENT_BUILDER_ACCESS_TAG = "agent_builder"

class AgentCategory(db.Model):
    __tablename__ = 'agent_categories'

    id = db.Column(db.Integer, primary_key=True)
    label = db.Column(db.String(255), nullable=False)
    icon = db.Column(db.String(100), nullable=False)
    description = db.Column(TEXT)
    prompt = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationship to items
    items = db.relationship('AgentItem', backref='category', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'label': self.label,
            'icon': self.icon,
            'description': self.description,
            'items': [item.to_dict() for item in self.items],
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

class AgentItem(db.Model):
    __tablename__ = 'agent_items'

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('agent_categories.id'), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    path = db.Column(db.String(500))
    file = db.Column(db.String(500))
    description = db.Column(TEXT)
    icon = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'path': self.path,
            'file': self.file,
            'description': self.description,
            'icon': self.icon,
            'agent_label': self.category.label if hasattr(self, "category") and self.category else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

class DashboardTile(db.Model):
    __tablename__ = 'dashboard_tiles'

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    agent_label = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(TEXT)
    variables = db.Column(TEXT)  # Comma-separated
    query = db.Column(TEXT, nullable=False)
    report_file = db.Column(db.String(500))
    report_path = db.Column(db.String(500))

    stored_content = db.Column(TEXT)
    content_type = db.Column(db.String(50))
    last_executed = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "UUID": self.uuid,
            "Name": self.name,
            "Description": self.description,
            "Variables": self.variables,
            "Query": self.query,
            "stored_content": self.stored_content,
            "content_type": self.content_type,
            "last_executed": self.last_executed.isoformat() if self.last_executed else None,
            "agent_label": self.agent_label,
            "report_file": self.report_file,   # ✅ include new fields
            "report_path": self.report_path,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

class CommonPrompt(db.Model):
    __tablename__ = 'common_prompts'

    id = db.Column(db.Integer, primary_key=True)
    agent_label = db.Column(db.String(255), nullable=False)
    report_title = db.Column(db.String, nullable=True)   # NEW
    prompt_text = db.Column(TEXT, nullable=False)
    name = db.Column(db.String(255))
    workflow_file = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'agent_label': self.agent_label,
            "report_title": self.report_title,
            'prompt_text': self.prompt_text,
            'name': self.name,
            'workflow_file': self.workflow_file,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


# ===== NEW WORKFLOW SYSTEM MODELS =====

class WorkflowDefinition(db.Model):
    __tablename__ = 'workflow_definitions'

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(TEXT)
    version = db.Column(db.String(50), default='1.0.0')
    schema_definition = db.Column(JSONB)  # Dynamic field schema
    created_by = db.Column(db.String(255))

    # Agent association (nullable for backwards compatibility)
    agent_id = db.Column(db.Integer, db.ForeignKey('agent_categories.id'), nullable=True)
    agent_label = db.Column(db.String(255), nullable=True)  # Denormalized for quick access

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

    # Relationships
    agent = db.relationship('AgentCategory', backref='workflows', lazy=True)
    steps = db.relationship('WorkflowStep', backref='workflow', lazy=True, cascade='all, delete-orphan', order_by='WorkflowStep.order_index')
    executions = db.relationship('WorkflowExecution', backref='workflow', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'uuid': self.uuid,
            'name': self.name,
            'description': self.description,
            'version': self.version,
            'schema_definition': self.schema_definition,
            'created_by': self.created_by,
            'is_active': self.is_active,
            'agent_id': self.agent_id,
            'agent_label': self.agent_label,
            'steps': [step.to_dict() for step in self.steps],
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class WorkflowStep(db.Model):
    __tablename__ = 'workflow_steps'

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    workflow_id = db.Column(db.Integer, db.ForeignKey('workflow_definitions.id'), nullable=False)
    step_name = db.Column(db.String(255), nullable=False)
    step_type = db.Column(db.String(50), nullable=False)  # 'analysis', 'action', 'condition', 'loop'
    order_index = db.Column(db.Integer, nullable=False)
    field_definitions = db.Column(JSONB)  # Dynamic field schema for this step
    execution_config = db.Column(JSONB)   # Step-specific configuration
    integration_type = db.Column(db.String(100))  # Which integration to use
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    executions = db.relationship('WorkflowStepExecution', backref='step', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'uuid': self.uuid,
            'workflow_id': self.workflow_id,
            'step_name': self.step_name,
            'step_type': self.step_type,
            'order_index': self.order_index,
            'field_definitions': self.field_definitions,
            'execution_config': self.execution_config,
            'integration_type': self.integration_type,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class WorkflowExecution(db.Model):
    __tablename__ = 'workflow_executions'

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    workflow_id = db.Column(db.Integer, db.ForeignKey('workflow_definitions.id'), nullable=False)
    execution_status = db.Column(db.String(50), nullable=False, default='pending')  # pending, running, completed, failed, cancelled
    input_parameters = db.Column(JSONB)
    execution_results = db.Column(JSONB)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    error_log = db.Column(TEXT)
    executed_by = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    step_executions = db.relationship('WorkflowStepExecution', backref='execution', lazy=True, cascade='all, delete-orphan', order_by='WorkflowStepExecution.created_at')

    def to_dict(self):
        return {
            'id': self.id,
            'uuid': self.uuid,
            'workflow_id': self.workflow_id,
            'execution_status': self.execution_status,
            'input_parameters': self.input_parameters,
            'execution_results': self.execution_results,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'error_log': self.error_log,
            'executed_by': self.executed_by,
            'step_executions': [se.to_dict() for se in self.step_executions],
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class WorkflowStepExecution(db.Model):
    __tablename__ = 'workflow_step_executions'

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    execution_id = db.Column(db.Integer, db.ForeignKey('workflow_executions.id'), nullable=False)
    step_id = db.Column(db.Integer, db.ForeignKey('workflow_steps.id'), nullable=False)
    step_status = db.Column(db.String(50), nullable=False, default='pending')  # pending, running, completed, failed, skipped
    input_data = db.Column(JSONB)
    output_data = db.Column(JSONB)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    error_message = db.Column(TEXT)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'uuid': self.uuid,
            'execution_id': self.execution_id,
            'step_id': self.step_id,
            'step_status': self.step_status,
            'input_data': self.input_data,
            'output_data': self.output_data,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'error_message': self.error_message,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class IntegrationConfig(db.Model):
    __tablename__ = 'integration_configs'

    id = db.Column(db.Integer, primary_key=True)
    integration_name = db.Column(db.String(100), nullable=False, unique=True)
    display_name = db.Column(db.String(255))
    description = db.Column(TEXT)
    config_schema = db.Column(JSONB)  # Required fields for this integration
    auth_type = db.Column(db.String(50))  # api_key, oauth, basic_auth, none
    is_enabled = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'integration_name': self.integration_name,
            'display_name': self.display_name,
            'description': self.description,
            'config_schema': self.config_schema,
            'auth_type': self.auth_type,
            'is_enabled': self.is_enabled,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class AppUser(db.Model):
    """
    Lightweight user table used for demo RBAC.
    """
    __tablename__ = 'app_users'

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    full_name = db.Column(db.String(255))
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='user')  # 'admin' or 'user'
    access_tags = db.Column(JSONB, nullable=False, default=list)  # ["finance", "sales"]
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.Index('idx_app_users_email', 'email'),
    )

    def set_password(self, raw_password: str):
        if not raw_password:
            raise ValueError("Password cannot be empty")
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        if not raw_password:
            return False
        return check_password_hash(self.password_hash, raw_password)

    def has_builder_privileges(self) -> bool:
        if self.role == 'admin':
            return True
        tags = {
            (tag or '').strip().lower()
            for tag in (self.access_tags or [])
            if (tag or '').strip()
        }
        return AGENT_BUILDER_ACCESS_TAG in tags

    def to_dict(self):
        can_manage_agents = self.has_builder_privileges()
        return {
            'id': self.id,
            'email': self.email,
            'full_name': self.full_name,
            'role': self.role,
            'access_tags': self.access_tags or [],
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'can_manage_agents': can_manage_agents,
        }


class AgentRoleAccess(db.Model):
    """
    Maps agents to logical access tags (e.g., departments or teams).
    Users with matching access_tags can view the agent.
    """
    __tablename__ = 'agent_role_access'

    id = db.Column(db.Integer, primary_key=True)
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id', ondelete='CASCADE'), nullable=False)
    access_tag = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('agent_id', 'access_tag', name='uq_agent_role_access'),
        db.Index('idx_agent_role_access_agent', 'agent_id'),
        db.Index('idx_agent_role_access_tag', 'access_tag'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'agent_id': self.agent_id,
            'access_tag': self.access_tag,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
