#!/usr/bin/env python3

import os
import sys
from pathlib import Path

# Add the backend directory to the Python path
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))
project_root = backend_dir.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.join(project_root, '.env'))

from flask import Flask
from models import db, AgentCategory, AgentItem, DashboardTile, CommonPrompt

def create_app():
    """Create and configure the Flask app for database operations."""
    app = Flask(__name__)

    # Database configuration
    database_url = os.getenv('DATABASE_URL')
    if database_url:
        # Use DATABASE_URL if provided (for production/Docker)
        app.config['SQLALCHEMY_DATABASE_URI'] = database_url
    else:
        # Fallback to individual environment variables
        db_host = os.getenv('DB_HOST', 'localhost')
        db_port = os.getenv('DB_PORT', '5432')
        db_name = os.getenv('DB_NAME', 'agentnomics')
        db_user = os.getenv('DB_USER', 'postgres')
        db_password = os.getenv('DB_PASSWORD', 'password')
        app.config['SQLALCHEMY_DATABASE_URI'] = f'postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}'

    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # Initialize database
    db.init_app(app)

    return app

def init_database():
    """Initialize the database with tables."""
    app = create_app()

    with app.app_context():
        try:
            # Create all tables
            db.create_all()
            print("✅ Database tables created successfully!")

            # Print table info
            print("\n📋 Created tables:")
            print("- agent_categories")
            print("- agent_items")
            print("- dashboard_tiles")
            print("- common_prompts")

            return True

        except Exception as e:
            print(f"❌ Error creating database: {e}")
            return False

def reset_database():
    """Drop all tables and recreate them (USE WITH CAUTION)."""
    app = create_app()

    with app.app_context():
        try:
            # Drop all tables
            db.drop_all()
            print("🗑️  Dropped all existing tables")

            # Recreate tables
            db.create_all()
            print("✅ Database reset successfully!")

            return True

        except Exception as e:
            print(f"❌ Error resetting database: {e}")
            return False

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description='Database initialization script')
    parser.add_argument('--reset', action='store_true', help='Reset database (drop all tables)')

    args = parser.parse_args()

    if args.reset:
        confirm = input("⚠️  This will delete all data. Are you sure? (yes/no): ")
        if confirm.lower() == 'yes':
            reset_database()
        else:
            print("❌ Reset cancelled")
    else:
        init_database()