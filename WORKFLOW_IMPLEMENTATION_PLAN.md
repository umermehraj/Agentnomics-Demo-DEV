# Dynamic Workflow System Implementation Plan

## Executive Summary

This document outlines the implementation plan for a flexible, dynamic workflow system that can handle various integrations (Slack, Email, Google Docs, SMS, etc.) with configurable fields and actions. The system will replace the current CSV-based workflow definitions with a robust, database-driven approach.

## Current State Analysis

### Existing Infrastructure
- **Backend**: Flask application with PostgreSQL database
- **Current Workflows**: CSV files in `/frontend/public/workflows/`
- **Current Actions**: Primarily email via SendGrid, some SAP ABAP code generation
- **Current Structure**: Fixed 4-column format (Task, Description, Analysis Query, Action Query)
- **Limitations**:
  - Inflexible field structure
  - Limited action types
  - No dynamic parameter handling
  - No execution tracking

## Proposed Architecture

### 1. Database Schema Design

#### WorkflowDefinition Table
```sql
- id (Primary Key)
- name (VARCHAR) - Workflow name
- description (TEXT) - Workflow description
- version (VARCHAR) - Version control
- schema_definition (JSONB) - Dynamic field schema
- created_by (VARCHAR)
- created_at (TIMESTAMP)
- updated_at (TIMESTAMP)
- is_active (BOOLEAN)
```

#### WorkflowStep Table
```sql
- id (Primary Key)
- workflow_id (Foreign Key)
- step_name (VARCHAR)
- step_type (ENUM: 'analysis', 'action', 'condition', 'loop')
- order_index (INTEGER)
- field_definitions (JSONB) - Dynamic field schema for this step
- execution_config (JSONB) - Step-specific configuration
- integration_type (VARCHAR) - Which integration to use
- created_at (TIMESTAMP)
- updated_at (TIMESTAMP)
```

#### WorkflowExecution Table
```sql
- id (Primary Key)
- workflow_id (Foreign Key)
- execution_status (ENUM: 'pending', 'running', 'completed', 'failed', 'cancelled')
- input_parameters (JSONB)
- execution_results (JSONB)
- started_at (TIMESTAMP)
- completed_at (TIMESTAMP)
- error_log (TEXT)
- executed_by (VARCHAR)
```

#### WorkflowStepExecution Table
```sql
- id (Primary Key)
- execution_id (Foreign Key)
- step_id (Foreign Key)
- step_status (ENUM: 'pending', 'running', 'completed', 'failed', 'skipped')
- input_data (JSONB)
- output_data (JSONB)
- started_at (TIMESTAMP)
- completed_at (TIMESTAMP)
- error_message (TEXT)
```

#### IntegrationConfig Table
```sql
- id (Primary Key)
- integration_name (VARCHAR) - 'slack', 'email', 'google_docs', etc.
- config_schema (JSONB) - Required fields for this integration
- auth_type (ENUM: 'api_key', 'oauth', 'basic_auth', 'none')
- is_enabled (BOOLEAN)
- created_at (TIMESTAMP)
```

### 2. Dynamic Field System

#### Field Type Support
- **Text Fields**: Single line, multi-line, rich text
- **Numeric Fields**: Integer, decimal, currency
- **Selection Fields**: Dropdown, multi-select, radio buttons
- **Boolean Fields**: Checkbox, toggle
- **File Fields**: File upload, file picker
- **Date/Time Fields**: Date, time, datetime
- **Reference Fields**: Links to other data sources
- **Computed Fields**: Calculated based on other fields

#### Field Configuration Schema
```json
{
  "field_name": "recipient_email",
  "field_type": "text",
  "label": "Recipient Email",
  "description": "Email address to send the report to",
  "required": true,
  "validation": {
    "pattern": "^[\\w\\.-]+@[\\w\\.-]+\\.[a-zA-Z]{2,}$",
    "error_message": "Please enter a valid email address"
  },
  "default_value": "",
  "conditional_visibility": {
    "field": "action_type",
    "operator": "equals",
    "value": "email"
  }
}
```

### 3. Integration Plugin Architecture

#### Base Integration Class
```python
class BaseIntegration:
    def __init__(self, config: dict):
        self.config = config

    def validate_config(self) -> bool:
        # Validate required configuration fields
        pass

    def authenticate(self) -> bool:
        # Handle authentication
        pass

    def execute(self, action: str, parameters: dict) -> dict:
        # Execute the integration action
        pass

    def get_schema(self) -> dict:
        # Return the schema for this integration
        pass
```

#### Planned Integrations

##### Email Integration (SendGrid/SMTP)
- **Actions**: Send email, send bulk email, send templated email
- **Parameters**: to, cc, bcc, subject, body, attachments, template_id
- **Authentication**: API key or SMTP credentials

##### Slack Integration
- **Actions**: Send message, create channel, invite users, post file
- **Parameters**: channel, message, user, file_path, thread_ts
- **Authentication**: OAuth 2.0 or Bot Token

##### Google Docs Integration
- **Actions**: Create document, update document, share document, export document
- **Parameters**: title, content, template_id, share_emails, export_format
- **Authentication**: OAuth 2.0 with Google API

##### SMS Integration (Twilio)
- **Actions**: Send SMS, send MMS, send bulk SMS
- **Parameters**: to, message, media_url, from_number
- **Authentication**: API key and secret

##### File Operations
- **Actions**: Create file, read file, move file, delete file, upload to cloud
- **Parameters**: file_path, content, destination, cloud_provider
- **Authentication**: Various based on storage provider

##### Database Operations
- **Actions**: Execute query, bulk insert, data export
- **Parameters**: query, connection_string, table_name, data
- **Authentication**: Database credentials

##### Webhook Integration
- **Actions**: Send HTTP request, receive webhook
- **Parameters**: url, method, headers, payload, auth_type
- **Authentication**: Various (API key, basic auth, OAuth)

### 4. Workflow Execution Engine

#### Execution Flow
1. **Input Validation**: Validate all required fields using dynamic schema
2. **Step Sequencing**: Execute steps in defined order with dependency management
3. **Variable Management**: Pass data between steps using context variables
4. **Error Handling**: Comprehensive error handling with rollback capabilities
5. **Logging**: Detailed execution logs for debugging and auditing

#### Advanced Features
- **Conditional Logic**: If/then/else statements based on step outputs
- **Loops**: Iterate over data sets or repeat until conditions are met
- **Parallel Execution**: Run independent steps simultaneously
- **Timeouts**: Configure step and workflow timeouts
- **Retries**: Automatic retry with backoff for failed operations

#### Context Variables
```python
# Example context structure
{
    "workflow": {
        "id": "wf_123",
        "name": "procurement_analysis",
        "execution_id": "exec_456"
    },
    "user": {
        "id": "user_789",
        "email": "user@company.com",
        "permissions": ["read", "execute"]
    },
    "step_outputs": {
        "step_1": {"supplier_count": 15, "total_cost": 50000},
        "step_2": {"risk_items": ["item_a", "item_b"]}
    },
    "global_variables": {
        "company_name": "Agentnomics",
        "current_date": "2024-01-15"
    }
}
```

### 5. API Design

#### Workflow Management Endpoints
```
GET /api/workflows - List all workflows
POST /api/workflows - Create new workflow
GET /api/workflows/{id} - Get workflow details
PUT /api/workflows/{id} - Update workflow
DELETE /api/workflows/{id} - Delete workflow
POST /api/workflows/{id}/clone - Clone workflow
GET /api/workflows/{id}/schema - Get workflow field schema
```

#### Execution Endpoints
```
POST /api/workflows/{id}/execute - Execute workflow
GET /api/executions - List executions
GET /api/executions/{id} - Get execution details
POST /api/executions/{id}/cancel - Cancel execution
GET /api/executions/{id}/logs - Get execution logs
POST /api/executions/{id}/retry - Retry failed execution
```

#### Integration Endpoints
```
GET /api/integrations - List available integrations
GET /api/integrations/{type}/schema - Get integration schema
POST /api/integrations/{type}/test - Test integration configuration
GET /api/integrations/{type}/auth - Get authentication URL (for OAuth)
```

### 6. Frontend Considerations

#### Dynamic Form Generation
- Render forms based on workflow field schema
- Real-time validation and conditional field display
- Rich field types (date pickers, file uploads, etc.)

#### Workflow Builder Interface
- Drag-and-drop workflow designer
- Visual step sequencing
- Integration configuration wizard
- Testing and preview capabilities

#### Execution Monitoring
- Real-time execution status
- Progress indicators
- Error display and resolution
- Execution history and analytics

### 7. Migration Strategy

#### Phase 1: Infrastructure Setup
- Create new database tables
- Implement base integration framework
- Build workflow execution engine

#### Phase 2: Core Integrations
- Implement email integration (enhance existing)
- Add Slack integration
- Add basic file operations

#### Phase 3: Advanced Features
- Add Google Docs integration
- Implement SMS integration
- Add conditional logic and loops

#### Phase 4: Migration Tools
- Build CSV-to-database migration tool
- Create workflow import/export functionality
- Implement backward compatibility layer

#### Phase 5: Enhanced Integrations
- Add webhook support
- Implement database operations
- Add custom integration support

### 8. Security Considerations

#### Authentication & Authorization
- Role-based access control for workflow management
- Secure storage of integration credentials
- Audit logging for all actions

#### Data Security
- Encryption of sensitive configuration data
- Secure handling of API keys and tokens
- Input validation and sanitization

#### Integration Security
- OAuth flow implementation for third-party services
- Rate limiting for API calls
- Secure webhook endpoint handling

### 9. Monitoring & Observability

#### Metrics to Track
- Workflow execution success/failure rates
- Average execution times
- Integration response times
- Error frequencies by type

#### Logging Strategy
- Structured logging with correlation IDs
- Different log levels for different components
- Integration with external logging systems

#### Alerting
- Failed execution notifications
- Integration downtime alerts
- Performance degradation warnings

### 10. Testing Strategy

#### Unit Testing
- Individual integration tests
- Workflow engine component tests
- Database model tests

#### Integration Testing
- End-to-end workflow execution tests
- Third-party service integration tests
- Database transaction tests

#### Performance Testing
- Concurrent execution testing
- Large dataset processing tests
- Load testing for API endpoints

## Implementation Timeline

### Phase 1 (Weeks 1-3): Foundation
- Database schema creation
- Base integration framework
- Basic workflow execution engine

### Phase 2 (Weeks 4-6): Core Features
- Email integration enhancement
- Slack integration
- Basic workflow management API

### Phase 3 (Weeks 7-9): Advanced Features
- Google Docs integration
- SMS integration
- Conditional logic implementation

### Phase 4 (Weeks 10-11): Migration & Testing
- CSV migration tools
- Comprehensive testing
- Documentation

### Phase 5 (Week 12): Deployment & Monitoring
- Production deployment
- Monitoring setup
- User training

## Success Metrics

- **Flexibility**: Support for 10+ different field types
- **Extensibility**: Easy addition of new integrations
- **Performance**: Sub-second workflow execution for simple workflows
- **Reliability**: 99.9% uptime for workflow executions
- **User Adoption**: Migration of all existing CSV workflows

## Risk Mitigation

### Technical Risks
- **Complex Integration Issues**: Implement comprehensive testing and fallback mechanisms
- **Performance Bottlenecks**: Design with scalability in mind, implement caching
- **Data Migration Challenges**: Build robust migration tools with rollback capabilities

### Business Risks
- **User Resistance**: Provide training and maintain backward compatibility
- **Integration Outages**: Implement retry logic and graceful degradation
- **Security Vulnerabilities**: Regular security audits and penetration testing

## Conclusion

This dynamic workflow system will provide a robust, scalable foundation for handling diverse business processes with flexible integrations. The modular architecture ensures easy extensibility while maintaining performance and security standards.