#!/usr/bin/env python3
"""
Migration script to add agent association to workflow_definitions table
"""
import os
import sys
from sqlalchemy import text
from server import app, db

def run_migration():
    """Run the database migration"""
    with app.app_context():
        try:
            print("🔄 Starting migration: Add agent association to workflows...")

            # Check if columns already exist
            check_sql = text("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_name = 'workflow_definitions'
                AND column_name IN ('agent_id', 'agent_label')
            """)

            result = db.session.execute(check_sql)
            existing_columns = [row[0] for row in result]

            if 'agent_id' in existing_columns and 'agent_label' in existing_columns:
                print("✅ Columns already exist. Migration already applied.")
                return True

            print(f"📝 Found existing columns: {existing_columns}")

            # Add agent_id column if it doesn't exist
            if 'agent_id' not in existing_columns:
                print("➕ Adding agent_id column...")
                db.session.execute(text("""
                    ALTER TABLE workflow_definitions
                    ADD COLUMN agent_id INTEGER
                """))
                print("✅ Added agent_id column")

            # Add agent_label column if it doesn't exist
            if 'agent_label' not in existing_columns:
                print("➕ Adding agent_label column...")
                db.session.execute(text("""
                    ALTER TABLE workflow_definitions
                    ADD COLUMN agent_label VARCHAR(255)
                """))
                print("✅ Added agent_label column")

            # Add foreign key constraint
            print("➕ Adding foreign key constraint...")
            try:
                db.session.execute(text("""
                    ALTER TABLE workflow_definitions
                    ADD CONSTRAINT fk_workflow_agent
                    FOREIGN KEY (agent_id) REFERENCES agent_categories(id) ON DELETE SET NULL
                """))
                print("✅ Added foreign key constraint")
            except Exception as e:
                if 'already exists' in str(e).lower():
                    print("⚠️  Foreign key constraint already exists")
                else:
                    raise

            # Create indexes
            print("➕ Creating indexes...")
            try:
                db.session.execute(text("""
                    CREATE INDEX idx_workflow_agent_id ON workflow_definitions(agent_id)
                """))
                print("✅ Created index idx_workflow_agent_id")
            except Exception as e:
                if 'already exists' in str(e).lower():
                    print("⚠️  Index idx_workflow_agent_id already exists")
                else:
                    raise

            try:
                db.session.execute(text("""
                    CREATE INDEX idx_workflow_agent_label ON workflow_definitions(agent_label)
                """))
                print("✅ Created index idx_workflow_agent_label")
            except Exception as e:
                if 'already exists' in str(e).lower():
                    print("⚠️  Index idx_workflow_agent_label already exists")
                else:
                    raise

            # Commit all changes
            db.session.commit()
            print("✅ Migration committed successfully!")

            # Verify the changes
            print("\n🔍 Verifying migration...")
            verify_sql = text("""
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_name = 'workflow_definitions'
                AND column_name IN ('agent_id', 'agent_label')
            """)

            result = db.session.execute(verify_sql)
            print("\nNew columns:")
            for row in result:
                print(f"  - {row[0]}: {row[1]} (nullable: {row[2]})")

            print("\n✅ Migration completed successfully!")
            return True

        except Exception as e:
            print(f"\n❌ Migration failed: {e}")
            db.session.rollback()
            return False

if __name__ == '__main__':
    success = run_migration()
    sys.exit(0 if success else 1)