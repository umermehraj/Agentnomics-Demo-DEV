"""
Migration: Add DashboardTileV3 fields to dashboard_tiles_v2 table

This migration adds the new fields required for the tile generator:
- generated_sql: Stores the validated SQL query
- chart_template: Stores the ECharts blueprint
- sql_generation_attempt: Tracks retry attempts

This script can be run against an existing database to add these columns.
"""

import os
import sys
from sqlalchemy import create_engine, text

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql://user:password@localhost/agentnomics')


def migrate_up():
    """Apply the migration"""
    engine = create_engine(DATABASE_URL)

    with engine.connect() as conn:
        print("Adding generated_sql column...")
        try:
            conn.execute(
                text("""
                ALTER TABLE dashboard_tiles_v2
                ADD COLUMN generated_sql TEXT;
            """)
            )
            print("✓ Added generated_sql")
        except Exception as e:
            if "already exists" in str(e):
                print("✓ generated_sql already exists")
            else:
                raise

        print("Adding sql_generation_attempt column...")
        try:
            conn.execute(
                text("""
                ALTER TABLE dashboard_tiles_v2
                ADD COLUMN sql_generation_attempt INTEGER DEFAULT 0;
            """)
            )
            print("✓ Added sql_generation_attempt")
        except Exception as e:
            if "already exists" in str(e):
                print("✓ sql_generation_attempt already exists")
            else:
                raise

        print("Adding chart_template column...")
        try:
            conn.execute(
                text("""
                ALTER TABLE dashboard_tiles_v2
                ADD COLUMN chart_template JSONB;
            """)
            )
            print("✓ Added chart_template")
        except Exception as e:
            if "already exists" in str(e):
                print("✓ chart_template already exists")
            else:
                raise

        conn.commit()

    print("\n✓ Migration completed successfully")


def migrate_down():
    """Rollback the migration"""
    engine = create_engine(DATABASE_URL)

    with engine.connect() as conn:
        print("Removing generated_sql column...")
        try:
            conn.execute(
                text("""
                ALTER TABLE dashboard_tiles_v2
                DROP COLUMN generated_sql;
            """)
            )
            print("✓ Removed generated_sql")
        except Exception as e:
            if "does not exist" in str(e):
                print("✓ generated_sql doesn't exist")
            else:
                raise

        print("Removing sql_generation_attempt column...")
        try:
            conn.execute(
                text("""
                ALTER TABLE dashboard_tiles_v2
                DROP COLUMN sql_generation_attempt;
            """)
            )
            print("✓ Removed sql_generation_attempt")
        except Exception as e:
            if "does not exist" in str(e):
                print("✓ sql_generation_attempt doesn't exist")
            else:
                raise

        print("Removing chart_template column...")
        try:
            conn.execute(
                text("""
                ALTER TABLE dashboard_tiles_v2
                DROP COLUMN chart_template;
            """)
            )
            print("✓ Removed chart_template")
        except Exception as e:
            if "does not exist" in str(e):
                print("✓ chart_template doesn't exist")
            else:
                raise

        conn.commit()

    print("\n✓ Rollback completed successfully")


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'down':
        migrate_down()
    else:
        migrate_up()
