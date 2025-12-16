#!/bin/bash

# RDS Migration Script for Agentnomics
# This script dumps local PostgreSQL data and restores it to AWS RDS

# Local PostgreSQL settings
LOCAL_HOST="localhost"
LOCAL_PORT="5434"
LOCAL_DB="agentnomics"
LOCAL_USER="postgres"

# RDS settings from .env
RDS_HOST="agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com"
RDS_PORT="5432"
RDS_DB="agentdb"
RDS_USER="postgres"
RDS_PASSWORD="NMKw8OvZ17gBHp0NvFDd"

echo "🚀 Starting migration from local PostgreSQL to AWS RDS..."

# Step 1: Create dump from local database
echo "📦 Creating dump from local database..."
PGPASSWORD="agentnomics_password" pg_dump -h $LOCAL_HOST -p $LOCAL_PORT -U $LOCAL_USER -d $LOCAL_DB > agentnomics_dump.sql

if [ $? -eq 0 ]; then
    echo "✅ Local dump created successfully"
else
    echo "❌ Failed to create local dump"
    exit 1
fi

# Step 2: Restore to RDS
echo "🔄 Restoring to AWS RDS..."
PGPASSWORD=$RDS_PASSWORD psql -h $RDS_HOST -p $RDS_PORT -U $RDS_USER -d $RDS_DB < agentnomics_dump.sql

if [ $? -eq 0 ]; then
    echo "✅ Successfully migrated to RDS!"
    echo "🗑️  Cleaning up dump file..."
    rm agentnomics_dump.sql
else
    echo "❌ Failed to restore to RDS"
    exit 1
fi

echo "🎉 Migration completed successfully!"
