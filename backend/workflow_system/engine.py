"""
Workflow execution engine with dynamic field support and conditional logic
"""

import json
import logging
import time
from datetime import datetime
from typing import Dict, Any, List, Optional, Union
from enum import Enum
import re

from sqlalchemy import and_
from models import (
    db, WorkflowDefinition, WorkflowStep, WorkflowExecution,
    WorkflowStepExecution, IntegrationConfig
)
from .integrations.base import integration_manager
from .integrations.email import EmailIntegration
from .integrations.slack import SlackIntegration
from .integrations.google_docs import GoogleDocsIntegration
from .integrations.sms import SMSIntegration

logger = logging.getLogger(__name__)


class ExecutionStatus(Enum):
    """Workflow execution status enum"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepStatus(Enum):
    """Workflow step status enum"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class WorkflowContext:
    """Context object to store workflow execution state and variables"""

    def __init__(self, workflow_id: int, execution_id: int, input_parameters: Dict[str, Any]):
        self.workflow_id = workflow_id
        self.execution_id = execution_id
        self.input_parameters = input_parameters
        self.variables = {}
        self.step_outputs = {}
        self.current_step_index = 0
        self.errors = []

    def set_variable(self, name: str, value: Any):
        """Set a variable in the context"""
        self.variables[name] = value

    def get_variable(self, name: str, default: Any = None) -> Any:
        """Get a variable from the context"""
        return self.variables.get(name, default)

    def set_step_output(self, step_id: int, output: Dict[str, Any]):
        """Store output from a completed step"""
        self.step_outputs[step_id] = output

    def get_step_output(self, step_id: int) -> Optional[Dict[str, Any]]:
        """Get output from a previously executed step"""
        return self.step_outputs.get(step_id)

    def add_error(self, error: str):
        """Add an error to the context"""
        self.errors.append(error)

    def render_template(self, template: str) -> str:
        """Render a template string with context variables"""
        try:
            # Simple template rendering with variable substitution
            rendered = template

            # Substitute variables from context
            for key, value in self.variables.items():
                placeholder = f"${{{key}}}"
                rendered = rendered.replace(placeholder, str(value))

            # Substitute input parameters
            for key, value in self.input_parameters.items():
                placeholder = f"${{{key}}}"
                rendered = rendered.replace(placeholder, str(value))

            # Substitute step outputs (e.g., ${step_1.result})
            for step_id, output in self.step_outputs.items():
                if isinstance(output, dict):
                    for output_key, output_value in output.items():
                        placeholder = f"${{step_{step_id}.{output_key}}}"
                        rendered = rendered.replace(placeholder, str(output_value))

            return rendered
        except Exception as e:
            logger.error(f"Template rendering failed: {str(e)}")
            return template


class WorkflowExecutionEngine:
    """Main workflow execution engine"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self._register_integrations()

    def _register_integrations(self):
        """Register all available integrations"""
        try:
            # Register built-in integrations
            integrations = {
                'email': EmailIntegration,
                'slack': SlackIntegration,
                'google_docs': GoogleDocsIntegration,
                'sms': SMSIntegration
            }

            # Load real configs from environment variables and database
            import os
            from dotenv import load_dotenv

            # Ensure .env file is loaded
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            env_path = os.path.join(project_root, '.env')
            load_dotenv(dotenv_path=env_path)

            api_key = os.getenv('SENDGRID_API_KEY', 'mock')
            self.logger.info(f"Loading SendGrid API key: {'SUCCESS' if api_key != 'mock' else 'FAILED - using mock'}")

            configs = {
                'email': {
                    'api_key': api_key,
                    'from_email': 'saalik@agentnomics.ai',
                    'from_name': 'Agentnomics'
                },
                'slack': {'webhook_url': 'https://hooks.slack.com/mock', 'token': 'mock'},
                'google_docs': {'credentials_path': 'mock.json'},
                'sms': {'account_sid': 'mock', 'auth_token': 'mock', 'from_number': '+1234567890'}
            }

            for name, integration_class in integrations.items():
                try:
                    # Create integration with real config
                    config = configs.get(name, {})
                    integration = integration_class(config)
                    integration_manager.register_integration(name, integration)
                    self.logger.info(f"Registered integration: {name}")
                except Exception as e:
                    self.logger.warning(f"Failed to register integration {name}: {str(e)}")

        except Exception as e:
            self.logger.error(f"Failed to register integrations: {str(e)}")

    def execute_workflow(self, workflow_id: int, input_parameters: Dict[str, Any],
                        executed_by: str = "system") -> Dict[str, Any]:
        """
        Execute a workflow with given parameters

        Args:
            workflow_id: ID of the workflow to execute
            input_parameters: Input parameters for the workflow
            executed_by: User/system executing the workflow

        Returns:
            Dictionary with execution results
        """
        try:
            # Load workflow definition
            workflow = WorkflowDefinition.query.get(workflow_id)
            if not workflow:
                return {
                    "success": False,
                    "error": f"Workflow {workflow_id} not found"
                }

            if not workflow.is_active:
                return {
                    "success": False,
                    "error": f"Workflow {workflow_id} is not active"
                }

            # Create execution record
            execution = WorkflowExecution(
                workflow_id=workflow_id,
                execution_status=ExecutionStatus.PENDING.value,
                input_parameters=input_parameters,
                executed_by=executed_by,
                started_at=datetime.utcnow()
            )

            db.session.add(execution)
            db.session.commit()

            # Create execution context
            context = WorkflowContext(workflow_id, execution.id, input_parameters)

            try:
                # Update status to running
                execution.execution_status = ExecutionStatus.RUNNING.value
                db.session.commit()

                # Execute workflow steps
                result = self._execute_workflow_steps(workflow, execution, context)

                # Update execution with results
                execution.execution_status = ExecutionStatus.COMPLETED.value if result["success"] else ExecutionStatus.FAILED.value
                execution.completed_at = datetime.utcnow()
                execution.execution_results = result

                if context.errors:
                    execution.error_log = "\n".join(context.errors)

                db.session.commit()

                return {
                    "success": result["success"],
                    "execution_id": execution.id,
                    "workflow_id": workflow_id,
                    "results": result,
                    "errors": context.errors
                }

            except Exception as e:
                # Mark execution as failed
                execution.execution_status = ExecutionStatus.FAILED.value
                execution.completed_at = datetime.utcnow()
                execution.error_log = str(e)
                db.session.commit()

                return {
                    "success": False,
                    "execution_id": execution.id,
                    "workflow_id": workflow_id,
                    "error": str(e)
                }

        except Exception as e:
            self.logger.error(f"Workflow execution failed: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def _execute_workflow_steps(self, workflow: WorkflowDefinition,
                               execution: WorkflowExecution,
                               context: WorkflowContext) -> Dict[str, Any]:
        """Execute all steps in a workflow"""
        try:
            steps = sorted(workflow.steps, key=lambda s: s.order_index)
            results = []

            for step in steps:
                try:
                    context.current_step_index = step.order_index

                    # Check if step should be executed (conditional logic)
                    if not self._should_execute_step(step, context):
                        self._mark_step_skipped(execution.id, step, "Condition not met")
                        continue

                    # Execute the step
                    step_result = self._execute_step(step, execution, context)
                    results.append(step_result)

                    # If step failed and workflow should stop
                    if not step_result.get("success", False):
                        if step.execution_config and step.execution_config.get("stop_on_failure", True):
                            context.add_error(f"Step '{step.step_name}' failed, stopping workflow")
                            break

                except Exception as e:
                    self.logger.error(f"Step execution failed: {str(e)}")
                    context.add_error(f"Step '{step.step_name}' execution failed: {str(e)}")

                    # Mark step as failed
                    self._mark_step_failed(execution.id, step, str(e))

                    # Stop workflow if step is critical
                    if step.execution_config and step.execution_config.get("stop_on_failure", True):
                        break

            # Determine overall success
            success = len(context.errors) == 0 and len(results) > 0

            return {
                "success": success,
                "step_results": results,
                "context_variables": context.variables,
                "errors": context.errors
            }

        except Exception as e:
            self.logger.error(f"Workflow step execution failed: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def _execute_step(self, step: WorkflowStep, execution: WorkflowExecution,
                     context: WorkflowContext) -> Dict[str, Any]:
        """Execute a single workflow step"""
        try:
            # Create step execution record
            step_execution = WorkflowStepExecution(
                execution_id=execution.id,
                step_id=step.id,
                step_status=StepStatus.RUNNING.value,
                started_at=datetime.utcnow()
            )

            db.session.add(step_execution)
            db.session.commit()

            try:
                result = None

                if step.step_type == "action":
                    result = self._execute_action_step(step, context)
                elif step.step_type == "analysis":
                    result = self._execute_analysis_step(step, context)
                elif step.step_type == "condition":
                    result = self._execute_condition_step(step, context)
                elif step.step_type == "loop":
                    result = self._execute_loop_step(step, context)
                else:
                    raise ValueError(f"Unknown step type: {step.step_type}")

                # Update step execution with results
                step_execution.step_status = StepStatus.COMPLETED.value
                step_execution.completed_at = datetime.utcnow()
                step_execution.output_data = result

                # Store step output in context
                if result and isinstance(result, dict):
                    context.set_step_output(step.id, result)

                db.session.commit()

                return {
                    "success": True,
                    "step_id": step.id,
                    "step_name": step.step_name,
                    "result": result
                }

            except Exception as e:
                # Mark step as failed
                step_execution.step_status = StepStatus.FAILED.value
                step_execution.completed_at = datetime.utcnow()
                step_execution.error_message = str(e)
                db.session.commit()

                return {
                    "success": False,
                    "step_id": step.id,
                    "step_name": step.step_name,
                    "error": str(e)
                }

        except Exception as e:
            self.logger.error(f"Step execution setup failed: {str(e)}")
            return {
                "success": False,
                "step_id": step.id,
                "step_name": step.step_name,
                "error": str(e)
            }

    def _execute_action_step(self, step: WorkflowStep, context: WorkflowContext) -> Dict[str, Any]:
        """Execute an action step (integration call)"""
        try:
            integration_type = step.integration_type
            if not integration_type:
                raise ValueError("Action step requires integration_type")

            # Get integration instance
            integration = integration_manager.get_integration(integration_type)
            if not integration:
                raise ValueError(f"Integration '{integration_type}' not found")

            # Get execution config
            exec_config = step.execution_config or {}
            action = exec_config.get("action")
            if not action:
                raise ValueError("Action step requires 'action' in execution_config")

            # Prepare parameters by rendering templates
            parameters = {}
            if exec_config.get("parameters"):
                for key, value in exec_config["parameters"].items():
                    if isinstance(value, str):
                        parameters[key] = context.render_template(value)
                    else:
                        parameters[key] = value

            # Execute the action
            result = integration.execute_with_retry(action, parameters)

            # Convert IntegrationResult to dict
            return {
                "success": result.success,
                "message": result.message,
                "data": result.data,
                "error": result.error,
                "execution_time": result.execution_time
            }

        except Exception as e:
            self.logger.error(f"Action step execution failed: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def _execute_analysis_step(self, step: WorkflowStep, context: WorkflowContext) -> Dict[str, Any]:
        """Execute an analysis step (data processing)"""
        try:
            exec_config = step.execution_config or {}
            analysis_type = exec_config.get("analysis_type", "query")

            if analysis_type == "query":
                # Execute a query against current data
                query = exec_config.get("query", "")
                rendered_query = context.render_template(query)

                # For now, return the rendered query
                # In a real implementation, this would execute against a data source
                return {
                    "success": True,
                    "analysis_type": analysis_type,
                    "query": rendered_query,
                    "result": f"Analysis completed: {rendered_query}"
                }
            else:
                raise ValueError(f"Unknown analysis type: {analysis_type}")

        except Exception as e:
            self.logger.error(f"Analysis step execution failed: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def _execute_condition_step(self, step: WorkflowStep, context: WorkflowContext) -> Dict[str, Any]:
        """Execute a condition step (if/then logic)"""
        try:
            exec_config = step.execution_config or {}
            condition = exec_config.get("condition", "")

            # Render condition template
            rendered_condition = context.render_template(condition)

            # Evaluate condition (simple evaluation for now)
            result = self._evaluate_condition(rendered_condition, context)

            # Store result in context
            context.set_variable(f"condition_{step.id}_result", result)

            return {
                "success": True,
                "condition": rendered_condition,
                "result": result
            }

        except Exception as e:
            self.logger.error(f"Condition step execution failed: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def _execute_loop_step(self, step: WorkflowStep, context: WorkflowContext) -> Dict[str, Any]:
        """Execute a loop step (iteration logic)"""
        try:
            exec_config = step.execution_config or {}
            loop_type = exec_config.get("loop_type", "for")

            if loop_type == "for":
                # For loop over a list
                items = exec_config.get("items", [])
                if isinstance(items, str):
                    # Render template to get list
                    rendered_items = context.render_template(items)
                    try:
                        items = json.loads(rendered_items)
                    except json.JSONDecodeError:
                        items = rendered_items.split(",")

                results = []
                for i, item in enumerate(items):
                    context.set_variable("loop_item", item)
                    context.set_variable("loop_index", i)

                    # Execute loop body (would need to define sub-steps)
                    loop_result = {
                        "iteration": i,
                        "item": item,
                        "result": f"Processed {item}"
                    }
                    results.append(loop_result)

                return {
                    "success": True,
                    "loop_type": loop_type,
                    "iterations": len(results),
                    "results": results
                }
            else:
                raise ValueError(f"Unknown loop type: {loop_type}")

        except Exception as e:
            self.logger.error(f"Loop step execution failed: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def _should_execute_step(self, step: WorkflowStep, context: WorkflowContext) -> bool:
        """Determine if a step should be executed based on conditions"""
        try:
            exec_config = step.execution_config or {}
            condition = exec_config.get("execute_if")

            if not condition:
                return True  # No condition, always execute

            # Render condition template
            rendered_condition = context.render_template(condition)

            # Evaluate condition
            return self._evaluate_condition(rendered_condition, context)

        except Exception as e:
            self.logger.error(f"Step condition evaluation failed: {str(e)}")
            return True  # Default to execute on error

    def _evaluate_condition(self, condition: str, context: WorkflowContext) -> bool:
        """Evaluate a condition string"""
        try:
            # Simple condition evaluation
            # In a real implementation, this would use a proper expression parser

            # Handle simple comparisons
            if "==" in condition:
                left, right = condition.split("==", 1)
                return left.strip() == right.strip()
            elif "!=" in condition:
                left, right = condition.split("!=", 1)
                return left.strip() != right.strip()
            elif condition.lower() in ["true", "1", "yes"]:
                return True
            elif condition.lower() in ["false", "0", "no"]:
                return False
            else:
                # Try to evaluate as boolean
                return bool(condition.strip())

        except Exception as e:
            self.logger.error(f"Condition evaluation failed: {str(e)}")
            return False

    def _mark_step_skipped(self, execution_id: int, step: WorkflowStep, reason: str):
        """Mark a step as skipped"""
        step_execution = WorkflowStepExecution(
            execution_id=execution_id,
            step_id=step.id,
            step_status=StepStatus.SKIPPED.value,
            started_at=datetime.utcnow(),
            completed_at=datetime.utcnow(),
            error_message=reason
        )
        db.session.add(step_execution)
        db.session.commit()

    def _mark_step_failed(self, execution_id: int, step: WorkflowStep, error: str):
        """Mark a step as failed"""
        step_execution = WorkflowStepExecution(
            execution_id=execution_id,
            step_id=step.id,
            step_status=StepStatus.FAILED.value,
            started_at=datetime.utcnow(),
            completed_at=datetime.utcnow(),
            error_message=error
        )
        db.session.add(step_execution)
        db.session.commit()

    def get_execution_status(self, execution_id: int) -> Optional[Dict[str, Any]]:
        """Get the status of a workflow execution"""
        try:
            execution = WorkflowExecution.query.get(execution_id)
            if not execution:
                return None

            return execution.to_dict()

        except Exception as e:
            self.logger.error(f"Failed to get execution status: {str(e)}")
            return None

    def cancel_execution(self, execution_id: int) -> bool:
        """Cancel a running workflow execution"""
        try:
            execution = WorkflowExecution.query.get(execution_id)
            if not execution:
                return False

            if execution.execution_status == ExecutionStatus.RUNNING.value:
                execution.execution_status = ExecutionStatus.CANCELLED.value
                execution.completed_at = datetime.utcnow()
                db.session.commit()
                return True

            return False

        except Exception as e:
            self.logger.error(f"Failed to cancel execution: {str(e)}")
            return False


# Global workflow engine instance
workflow_engine = WorkflowExecutionEngine()