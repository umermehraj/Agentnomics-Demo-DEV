"""
Base integration framework for the dynamic workflow system.
Provides abstract base class and common utilities for all integrations.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
import json
import logging
import time
from datetime import datetime
from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)


class IntegrationResult(BaseModel):
    """Standard result format for all integrations"""
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    execution_time: Optional[float] = None


class FieldDefinition(BaseModel):
    """Dynamic field definition for workflow steps"""
    field_name: str
    field_type: str  # text, number, boolean, file, dropdown, multi_select, date, etc.
    label: str
    description: Optional[str] = None
    required: bool = False
    default_value: Any = None
    validation: Optional[Dict[str, Any]] = None
    options: Optional[List[str]] = None  # For dropdown/multi-select
    conditional_visibility: Optional[Dict[str, Any]] = None


class BaseIntegration(ABC):
    """Abstract base class for all workflow integrations"""

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize the integration with configuration

        Args:
            config: Integration-specific configuration dictionary
        """
        self.config = config
        self.name = self.__class__.__name__.lower().replace('integration', '')
        self.logger = logging.getLogger(f"integrations.{self.name}")

        # Validate configuration on initialization
        if not self.validate_config():
            raise ValueError(f"Invalid configuration for {self.name} integration")

    @abstractmethod
    def get_schema(self) -> Dict[str, Any]:
        """
        Return the schema definition for this integration

        Returns:
            Dictionary containing field definitions and metadata
        """
        pass

    @abstractmethod
    def get_available_actions(self) -> List[str]:
        """
        Return list of available actions for this integration

        Returns:
            List of action names
        """
        pass

    @abstractmethod
    def validate_config(self) -> bool:
        """
        Validate the integration configuration

        Returns:
            True if configuration is valid, False otherwise
        """
        pass

    @abstractmethod
    def authenticate(self) -> bool:
        """
        Perform authentication with the external service

        Returns:
            True if authentication successful, False otherwise
        """
        pass

    @abstractmethod
    def execute(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """
        Execute a specific action with given parameters

        Args:
            action: Action name to execute
            parameters: Action-specific parameters

        Returns:
            IntegrationResult with execution details
        """
        pass

    def validate_parameters(self, action: str, parameters: Dict[str, Any]) -> bool:
        """
        Validate parameters for a specific action

        Args:
            action: Action name
            parameters: Parameters to validate

        Returns:
            True if parameters are valid
        """
        schema = self.get_schema()
        action_schema = schema.get('actions', {}).get(action, {})
        required_fields = action_schema.get('required_fields', [])

        # Check required fields
        for field in required_fields:
            if field not in parameters:
                self.logger.error(f"Missing required field '{field}' for action '{action}'")
                return False

        return True

    def get_retry_config(self) -> Dict[str, Any]:
        """
        Get retry configuration for this integration

        Returns:
            Dictionary with retry settings
        """
        return {
            'max_retries': self.config.get('max_retries', 3),
            'retry_delay': self.config.get('retry_delay', 1.0),
            'backoff_multiplier': self.config.get('backoff_multiplier', 2.0)
        }

    def execute_with_retry(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """
        Execute action with automatic retry logic

        Args:
            action: Action name to execute
            parameters: Action parameters

        Returns:
            IntegrationResult with execution details
        """
        retry_config = self.get_retry_config()
        max_retries = retry_config['max_retries']
        retry_delay = retry_config['retry_delay']
        backoff_multiplier = retry_config['backoff_multiplier']

        start_time = time.time()

        for attempt in range(max_retries + 1):
            try:
                result = self.execute(action, parameters)
                result.execution_time = time.time() - start_time
                return result

            except Exception as e:
                self.logger.warning(f"Attempt {attempt + 1} failed for {action}: {str(e)}")

                if attempt == max_retries:
                    # Final attempt failed
                    return IntegrationResult(
                        success=False,
                        message=f"Failed after {max_retries + 1} attempts",
                        error=str(e),
                        execution_time=time.time() - start_time
                    )

                # Wait before retry
                time.sleep(retry_delay)
                retry_delay *= backoff_multiplier

    def test_connection(self) -> IntegrationResult:
        """
        Test the connection to the external service

        Returns:
            IntegrationResult indicating connection status
        """
        try:
            if self.authenticate():
                return IntegrationResult(
                    success=True,
                    message=f"{self.name} integration connection successful"
                )
            else:
                return IntegrationResult(
                    success=False,
                    message=f"{self.name} integration authentication failed"
                )
        except Exception as e:
            return IntegrationResult(
                success=False,
                message=f"{self.name} integration connection failed",
                error=str(e)
            )

    def get_field_definitions(self, action: str) -> List[FieldDefinition]:
        """
        Get field definitions for a specific action

        Args:
            action: Action name

        Returns:
            List of FieldDefinition objects
        """
        schema = self.get_schema()
        action_schema = schema.get('actions', {}).get(action, {})
        field_defs = action_schema.get('fields', [])

        return [FieldDefinition(**field_def) for field_def in field_defs]

    def render_template(self, template: str, context: Dict[str, Any]) -> str:
        """
        Render a template string with context variables

        Args:
            template: Template string with variables
            context: Context variables for rendering

        Returns:
            Rendered string
        """
        try:
            # Simple template rendering - can be enhanced with Jinja2 later
            rendered = template
            for key, value in context.items():
                placeholder = f"${{{key}}}"
                rendered = rendered.replace(placeholder, str(value))
            return rendered
        except Exception as e:
            self.logger.error(f"Template rendering failed: {str(e)}")
            return template


class IntegrationManager:
    """Manages all available integrations"""

    def __init__(self):
        self.integrations: Dict[str, BaseIntegration] = {}
        self.logger = logging.getLogger(__name__)

    def register_integration(self, name: str, integration: BaseIntegration):
        """Register a new integration"""
        self.integrations[name] = integration
        self.logger.info(f"Registered integration: {name}")

    def get_integration(self, name: str) -> Optional[BaseIntegration]:
        """Get an integration by name"""
        return self.integrations.get(name)

    def list_integrations(self) -> List[str]:
        """List all registered integrations"""
        return list(self.integrations.keys())

    def get_integration_schema(self, name: str) -> Optional[Dict[str, Any]]:
        """Get schema for a specific integration"""
        integration = self.get_integration(name)
        return integration.get_schema() if integration else None

    def execute_action(self, integration_name: str, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute an action on a specific integration"""
        integration = self.get_integration(integration_name)
        if not integration:
            return IntegrationResult(
                success=False,
                message=f"Integration '{integration_name}' not found",
                error="INTEGRATION_NOT_FOUND"
            )

        try:
            return integration.execute_with_retry(action, parameters)
        except Exception as e:
            self.logger.error(f"Failed to execute {action} on {integration_name}: {str(e)}")
            return IntegrationResult(
                success=False,
                message=f"Execution failed",
                error=str(e)
            )


# Global integration manager instance
integration_manager = IntegrationManager()