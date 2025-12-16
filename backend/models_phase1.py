"""
Phase 1 Database Models - New Schema for Agent Hierarchy and Structured Data

This module contains the new database models for the restructured Agentnomics platform.
These models will coexist with the old models during migration.
"""

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.postgresql import UUID, TEXT, TIMESTAMP, JSONB
from sqlalchemy import CheckConstraint, Index, UniqueConstraint
from datetime import datetime
import uuid

# Import pgvector for vector embeddings
try:
    from pgvector.sqlalchemy import Vector
    PGVECTOR_AVAILABLE = True
except ImportError:
    PGVECTOR_AVAILABLE = False
    print("Warning: pgvector not installed. Run: pip install pgvector")

# Import db instance from existing models to share the same connection
from models import db


# ===== AGENTS TABLE =====

class Agent(db.Model):
    """
    Stores agent definitions with 3-level hierarchy support
    Level 0 = Parent (e.g., Pricing Manager)
    Level 1 = Child (e.g., Rebate Manager)
    Level 2 = Grandchild (e.g., Rebate Agreements, Rebate Details)
    """
    __tablename__ = 'agents'

    # Primary Key
    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    # Basic Information
    name = db.Column(db.String(255), nullable=False)  # Display name: "Pricing Manager"
    label = db.Column(db.String(255), unique=True, nullable=False)  # URL slug: "pricing-manager"
    icon = db.Column(db.String(100), default='FileChartColumn')
    description = db.Column(TEXT)

    # AI Configuration
    system_prompt = db.Column(TEXT)  # LLM instructions for this agent

    # Hierarchy
    level = db.Column(db.Integer, default=0, nullable=False)
    parent_agent_id = db.Column(db.Integer, db.ForeignKey('agents.id', ondelete='CASCADE'), nullable=True)

    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    parent = db.relationship('Agent', remote_side=[id], backref='children')
    reports = db.relationship('AgentReport', back_populates='agent', cascade='all, delete-orphan')
    dashboard_tiles = db.relationship('DashboardTileV2', back_populates='agent', cascade='all, delete-orphan')
    caqs = db.relationship('CAQ', back_populates='agent', cascade='all, delete-orphan')
    home_tab_assignment = db.relationship(
        'AgentHomeTab',
        back_populates='agent',
        uselist=False,
        cascade='all, delete-orphan'
    )
    tab_memberships = db.relationship(
        'HomeTabMembership',
        back_populates='agent',
        cascade='all, delete-orphan'
    )
    home_tabs = db.relationship(
        'HomeTab',
        secondary='home_tab_memberships',
        back_populates='agents',
        viewonly=True
    )

    # Constraints
    __table_args__ = (
        CheckConstraint('level IN (0, 1, 2)', name='check_agent_level'),
        Index('idx_agents_parent', 'parent_agent_id'),
        Index('idx_agents_level', 'level'),
        Index('idx_agents_label', 'label'),
    )

    def to_dict(self, include_children=False):
        data = {
            'id': self.id,
            'uuid': str(self.uuid),
            'name': self.name,
            'label': self.label,
            'icon': self.icon,
            'description': self.description,
            'system_prompt': self.system_prompt,
            'level': self.level,
            'parent_agent_id': self.parent_agent_id,
            'home_tab': self.home_tab_assignment.tab_name if self.home_tab_assignment else None,
            'home_tab_order': self.home_tab_assignment.tab_order if self.home_tab_assignment else None,
            'home_tab_agent_order': self.home_tab_assignment.agent_order if self.home_tab_assignment else None,
            'home_tabs': sorted({
                membership.tab.name
                for membership in self.tab_memberships
                if membership.tab is not None and membership.tab.name
            }),
            'home_tab_ids': sorted({
                membership.tab_id
                for membership in self.tab_memberships
                if membership.tab_id is not None
            }),
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

        if self.home_tab_assignment and self.home_tab_assignment.tab_name:
            primary_tab = self.home_tab_assignment.tab_name
            if primary_tab not in data['home_tabs']:
                data['home_tabs'].append(primary_tab)

        if include_children:
            data['children'] = [child.to_dict() for child in self.children]

        return data

    def get_all_child_reports(self):
        """
        Return all reports linked to this agent or any of its descendants.

        This mirrors the behavior expected by dashboard execution code that
        walks main agents (level 0) down to sub-agents to gather table access.
        """
        reports = []

        # Direct reports linked to this agent
        for link in self.reports:
            if link.report:
                reports.append(link.report)

        # Recurse through children
        for child in self.children:
            reports.extend(child.get_all_child_reports())

        # Deduplicate while preserving order
        seen_ids = set()
        unique_reports = []
        for report in reports:
            if report.id not in seen_ids:
                seen_ids.add(report.id)
                unique_reports.append(report)

        return unique_reports


class AgentHomeTab(db.Model):
    """
    Stores homepage tab assignments for agents
    Allows grouping main agents into tabs on the frontend landing page
    """
    __tablename__ = 'agent_home_tabs'

    id = db.Column(db.Integer, primary_key=True)
    agent_id = db.Column(db.Integer, nullable=False, unique=True)
    agent_uuid = db.Column(UUID(as_uuid=True), db.ForeignKey('agents.uuid', ondelete='CASCADE'), nullable=False, unique=True)
    tab_name = db.Column(db.String(100), nullable=False)
    tab_order = db.Column(db.Integer, default=0)
    agent_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    agent = db.relationship('Agent', back_populates='home_tab_assignment')

    __table_args__ = (
        Index('idx_agent_home_tabs_name', 'tab_name'),
        Index('idx_agent_home_tabs_uuid', 'agent_uuid'),
        Index('idx_agent_home_tabs_order', 'tab_name', 'tab_order', 'agent_order'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'agent_id': self.agent_id,
            'agent_uuid': str(self.agent_uuid) if self.agent_uuid else None,
            'tab_name': self.tab_name,
            'tab_order': self.tab_order,
            'agent_order': self.agent_order,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class HomeTab(db.Model):
    """
    Stores reusable homepage tabs that can contain multiple agents.
    """
    __tablename__ = 'home_tabs'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    tab_order = db.Column(db.Integer, default=0)
    description = db.Column(TEXT)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    memberships = db.relationship(
        'HomeTabMembership',
        back_populates='tab',
        cascade='all, delete-orphan'
    )
    agents = db.relationship(
        'Agent',
        secondary='home_tab_memberships',
        back_populates='home_tabs',
        viewonly=True
    )

    __table_args__ = (
        Index('idx_home_tabs_name', 'name'),
    )

    def to_dict(self, include_agents=False):
        data = {
            'id': self.id,
            'name': self.name,
            'tab_order': self.tab_order,
            'description': self.description,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'agent_ids': [membership.agent_id for membership in self.memberships],
            'agent_count': len(self.memberships),
        }

        if include_agents:
            data['agents'] = [agent.to_dict() for agent in self.agents]

        return data


class HomeTabMembership(db.Model):
    """
    Association table linking agents to reusable home tabs.
    """
    __tablename__ = 'home_tab_memberships'

    id = db.Column(db.Integer, primary_key=True)
    tab_id = db.Column(db.Integer, db.ForeignKey('home_tabs.id', ondelete='CASCADE'), nullable=False)
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id', ondelete='CASCADE'), nullable=False)
    agent_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tab = db.relationship('HomeTab', back_populates='memberships')
    agent = db.relationship('Agent', back_populates='tab_memberships')

    __table_args__ = (
        UniqueConstraint('tab_id', 'agent_id', name='uq_home_tab_agent'),
        Index('idx_home_tab_memberships_tab', 'tab_id'),
        Index('idx_home_tab_memberships_agent', 'agent_id'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'tab_id': self.tab_id,
            'agent_id': self.agent_id,
            'agent_order': self.agent_order,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


# ===== REPORTS TABLE =====

class Report(db.Model):
    """
    Stores metadata about CSV datasets
    Files are stored in S3, metadata stored here
    """
    __tablename__ = 'reports'

    # Primary Key
    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    # File Information
    title = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)

    # S3 Storage
    s3_key = db.Column(db.String(500), nullable=False)
    s3_bucket = db.Column(db.String(255), default='agentnomics-files-20251007-222827')
    s3_region = db.Column(db.String(50), default='us-west-2')

    # Database Storage (for Phase 2 SQL queries)
    db_table_name = db.Column(db.String(255))
    db_schema = db.Column(db.String(100), default='public')

    # Dataset Metadata
    description = db.Column(TEXT)
    icon = db.Column(db.String(100), default='FileSpreadsheet')
    row_count = db.Column(db.Integer)
    column_count = db.Column(db.Integer)

    # Column Schema (JSON)
    columns = db.Column(JSONB)

    # Vector Store
    vector_collection_name = db.Column(db.String(255))  # e.g., "report_12_metadata"

    # Deterministic DDL storage for SQL generation
    schema_ddl = db.Column(TEXT)

    # File Metadata
    file_size_bytes = db.Column(db.BigInteger)
    file_hash = db.Column(db.String(64))  # SHA-256 for deduplication

    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    agents = db.relationship('AgentReport', back_populates='report', cascade='all, delete-orphan')

    # Indexes
    __table_args__ = (
        Index('idx_reports_s3_key', 's3_key'),
        Index('idx_reports_db_table', 'db_table_name'),
        Index('idx_reports_hash', 'file_hash'),
        Index('idx_reports_collection', 'vector_collection_name'),
    )

    def to_dict(self, include_preview=False):
        data = {
            'id': self.id,
            'uuid': str(self.uuid),
            'title': self.title,
            'original_filename': self.original_filename,
            's3_key': self.s3_key,
            's3_bucket': self.s3_bucket,
            's3_region': self.s3_region,
            'db_table_name': self.db_table_name,
            'description': self.description,
            'icon': self.icon,
            'row_count': self.row_count,
            'column_count': self.column_count,
            'columns': self.columns,
            'vector_collection_name': self.vector_collection_name,
            'schema_ddl': self.schema_ddl,
            'file_size_bytes': self.file_size_bytes,
            'file_hash': self.file_hash,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

        # TODO: In future, fetch first 50 rows from S3 if include_preview=True

        return data


# ===== AGENT_REPORTS JUNCTION TABLE =====

class AgentReport(db.Model):
    """
    Links agents to their data sources (many-to-many)
    """
    __tablename__ = 'agent_reports'

    # Foreign Keys
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id', ondelete='CASCADE'), primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id', ondelete='CASCADE'), primary_key=True)

    # Ordering
    display_order = db.Column(db.Integer, default=0)

    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    agent = db.relationship('Agent', back_populates='reports')
    report = db.relationship('Report', back_populates='agents')

    # Indexes
    __table_args__ = (
        Index('idx_agent_reports_agent', 'agent_id'),
        Index('idx_agent_reports_report', 'report_id'),
        Index('idx_agent_reports_order', 'agent_id', 'display_order'),
    )

    def to_dict(self):
        return {
            'agent_id': self.agent_id,
            'report_id': self.report_id,
            'display_order': self.display_order,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class ReportLineage(db.Model):
    """
    Stores SAP service/entity-set lineage metadata for a report without enforcing
    database-level foreign keys (for compatibility with legacy schemas).
    """
    __tablename__ = 'report_lineage'

    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, nullable=False, unique=True, index=True)
    report_uuid = db.Column(UUID(as_uuid=True), nullable=True)
    service_id = db.Column(db.String(255))
    service_title = db.Column(db.String(255))
    service_role = db.Column(db.String(255))
    service_url = db.Column(db.String(500))
    entity_set_id = db.Column(db.String(255))
    entity_set_label = db.Column(db.String(255))
    entity_set_description = db.Column(TEXT)
    ingested_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index('idx_report_lineage_service', 'service_id'),
        Index('idx_report_lineage_entity_set', 'entity_set_id'),
    )

    def to_dict(self):
        return {
            'service_id': self.service_id,
            'service_title': self.service_title,
            'service_role': self.service_role,
            'service_url': self.service_url,
            'entity_set_id': self.entity_set_id,
            'entity_set_label': self.entity_set_label,
            'entity_set_description': self.entity_set_description,
            'ingested_at': self.ingested_at.isoformat() if self.ingested_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


# ===== DASHBOARD TILES V2 =====

class DashboardTileV2(db.Model):
    """
    Stores dashboard widgets/visualizations
    Organized by tabs and groups
    """
    __tablename__ = 'dashboard_tiles_v2'

    # Primary Key
    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    # Ownership
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id', ondelete='CASCADE'), nullable=False)

    # Display Information
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(TEXT)

    # Query Configuration - renamed to avoid SQLAlchemy conflict with .query attribute
    query_text = db.Column('query', TEXT, nullable=False)  # DB column is 'query', attribute is 'query_text'
    query_type = db.Column(db.String(20), default='natural')  # 'natural' or 'sql'

    # Variables (parameterized queries)
    variables = db.Column(JSONB, default={})

    # Visualization Configuration (NO DATA)
    chart_type = db.Column(db.String(50))  # 'bar', 'line', 'pie', 'table', 'metric'
    chart_config = db.Column(JSONB)  # ECharts option template

    # Organization (tabs and groups)
    tab_number = db.Column(db.Integer, default=0)
    tab_name = db.Column(db.String(100))
    group_number = db.Column(db.Integer, default=0)
    order_index = db.Column(db.Integer, default=0)

    # Caching
    cached_result = db.Column(JSONB)
    cache_expires_at = db.Column(db.DateTime)
    last_executed = db.Column(db.DateTime)

    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    agent = db.relationship('Agent', back_populates='dashboard_tiles')

    # Constraints
    __table_args__ = (
        CheckConstraint("query_type IN ('natural', 'sql')", name='check_query_type'),
        Index('idx_tiles_agent', 'agent_id'),
        Index('idx_tiles_tab', 'agent_id', 'tab_number'),
        Index('idx_tiles_order', 'agent_id', 'tab_number', 'group_number', 'order_index'),
    )

    def to_dict(self, include_cached=False):
        data = {
            'id': self.id,
            'uuid': str(self.uuid),
            'agent_id': self.agent_id,
            'name': self.name,
            'description': self.description,
            'query': self.query_text,  # Use the model attribute
            'query_type': self.query_type,
            'variables': self.variables,
            'chart_type': self.chart_type,
            'chart_config': self.chart_config,
            'tab_number': self.tab_number,
            'tab_name': self.tab_name,
            'group_number': self.group_number,
            'order_index': self.order_index,
            'last_executed': self.last_executed.isoformat() if self.last_executed else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

        if include_cached and self.cached_result:
            data['cached_result'] = self.cached_result
            data['cache_expires_at'] = self.cache_expires_at.isoformat() if self.cache_expires_at else None

        return data


# ===== CAQS (Common Asked Questions) =====

class CAQ(db.Model):
    """
    Common Asked Questions - pre-defined prompts for agents
    Organized by category with support for variables
    """
    __tablename__ = 'caqs'

    # Primary Key
    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    # Ownership
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id', ondelete='CASCADE'), nullable=False)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id', ondelete='CASCADE'), nullable=True)

    # Content
    name = db.Column(db.String(255), nullable=False)
    prompt = db.Column(TEXT, nullable=False)

    # Variables
    variables = db.Column(JSONB, default={})

    # Organization
    category = db.Column(db.String(100))  # "Financial Analysis", "Inventory Reports"
    order_index = db.Column(db.Integer, default=0)

    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    agent = db.relationship('Agent', back_populates='caqs')
    report = db.relationship('Report', backref='caqs')

    # Indexes
    __table_args__ = (
        Index('idx_caqs_agent', 'agent_id'),
        Index('idx_caqs_category', 'category'),
        Index('idx_caqs_order', 'agent_id', 'category', 'order_index'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'uuid': str(self.uuid),
            'agent_id': self.agent_id,
            'report_id': self.report_id,
            'name': self.name,
            'prompt': self.prompt,
            'variables': self.variables,
            'category': self.category,
            'order_index': self.order_index,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


# ===== VECTOR DOCUMENTS (pgvector storage) =====

class VectorDocument(db.Model):
    """
    Stores vector embeddings for semantic search using pgvector
    Replaces filesystem-based vector stores
    """
    __tablename__ = 'vector_documents'

    # Primary Key
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Content
    content = db.Column(TEXT, nullable=False)
    # Vector embedding (OpenAI ada-002 = 1536 dimensions)
    embedding = db.Column(Vector(1536)) if PGVECTOR_AVAILABLE else None

    # Organization
    collection_name = db.Column(db.String(255), nullable=False)  # "agent_5_metadata"
    doc_type = db.Column(db.String(50))  # "schema", "value_catalog", "chunk"

    # Metadata (for filtering) - renamed to avoid SQLAlchemy reserved word
    doc_metadata = db.Column('metadata', JSONB)  # Column name in DB is 'metadata', attribute is 'doc_metadata'

    # Timestamp
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Indexes
    __table_args__ = (
        Index('idx_vector_collection', 'collection_name'),
        Index('idx_vector_doc_type', 'doc_type'),
        Index('idx_vector_metadata', 'metadata', postgresql_using='gin'),  # Uses DB column name
    )

    def to_dict(self):
        return {
            'id': str(self.id),
            'content': self.content,
            'collection_name': self.collection_name,
            'doc_type': self.doc_type,
            'metadata': self.doc_metadata,  # Use the model attribute
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
