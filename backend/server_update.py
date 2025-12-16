"""
Server Updates for SQL Generation System

Add this code to server.py to register the SQL Generation blueprint.
This file is meant to be a reference to show where the changes should be made.

1. Import the SQL Generation blueprint registration function after line 26:
```python
from models_phase1 import Agent, Report, AgentReport, DashboardTileV2, CAQ, VectorDocument
# Import SQL Generation models and blueprint
from models_sql import UploadedFile
from sql_generation.routes import register_blueprint as register_sql_blueprint
```

2. Register the SQL Generation blueprint after line 81:
```python
if SHOW_WORKFLOWS:
    from workflow_system.api import workflow_bp
    app.register_blueprint(workflow_bp)

# Register SQL Generation blueprint
register_sql_blueprint(app)
```

These changes enable the SQL Generation API routes.
"""