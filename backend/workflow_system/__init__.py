"""
Dynamic Workflow System

This package provides a flexible, database-driven workflow system with:
- Dynamic field definitions
- Multiple integration support (Email, Slack, Google Docs, SMS)
- Conditional logic and loops
- Real-time execution tracking
- RESTful API for management

Usage:
    from workflow_system.engine import workflow_engine
    from workflow_system.api import workflow_bp

    # Execute a workflow
    result = workflow_engine.execute_workflow(
        workflow_id=1,
        input_parameters={"user_email": "user@example.com"}
    )

    # Register API blueprint
    app.register_blueprint(workflow_bp)
"""

from .engine import workflow_engine, WorkflowExecutionEngine
from .api import workflow_bp
from .integrations.base import integration_manager

__version__ = "1.0.0"
__all__ = ["workflow_engine", "workflow_bp", "integration_manager", "WorkflowExecutionEngine"]