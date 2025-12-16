#!/usr/bin/env python3
"""
Database migration script to update status_message column from VARCHAR(500) to TEXT
"""

import os
import sys
from sqlalchemy import create_engine, text

# Get database URL from environment or use your default
DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql://your_username:your_password@localhost:5432/agentnomics')

def migrate_status_message():
    """Update status_message column to TEXT type"""
    try:
        engine = create_engine(DATABASE_URL)
        with engine.connect() as connection:
            # Check if table exists
            result = connection.execute(text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name = 'uploaded_files'
                )
            """))
            table_exists = result.scalar()
            
            if not table_exists:
                print("⚠️  Table 'uploaded_files' does not exist yet. Run the application first to create tables.")
                return
            
            # Update the column type
            connection.execute(text('ALTER TABLE uploaded_files ALTER COLUMN status_message TYPE TEXT;'))
            connection.commit()
            print("✅ Successfully updated status_message column to TEXT type")
            
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        print("This might be fine if:")
        print("  - The column is already TEXT type")
        print("  - The database credentials are different")
        print("  - The server will handle this automatically on restart")

if __name__ == "__main__":
    print("Running status_message column migration...")
    migrate_status_message()
