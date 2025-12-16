# PostgreSQL Setup for Agentnomics Demo

This README explains how to set up PostgreSQL from scratch for the Agentnomics Demo application and populate it with data from the sidebar configuration.

## Overview

The Agentnomics Demo application uses PostgreSQL as its database to store:
- **Agent Categories**: Main organizational categories (Compliance Manager, Inventory Manager, etc.)
- **Agent Items**: Individual CSV file references mapped to categories
- **Dashboard Tiles**: Pre-configured analytics dashboards
- **Common Prompts**: Template prompts for data analysis

The database structure is now populated from `/frontend/public/config/sidebar_config.json` to ensure consistency between the UI configuration and backend data.

## Prerequisites

- PostgreSQL installed and running
- Python 3.8+ with required dependencies
- Node.js for frontend development

## Database Setup

### 1. Install PostgreSQL

**macOS (using Homebrew):**
```bash
brew install postgresql
brew services start postgresql
```

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install postgresql postgresql-contrib
sudo systemctl start postgresql
sudo systemctl enable postgresql
```

**Windows:**
Download and install from https://www.postgresql.org/download/windows/

### 2. Create Database and User

```bash
# Connect to PostgreSQL as superuser
sudo -u postgres psql

# Create database and user
CREATE DATABASE agentnomics;
CREATE USER agentnomics_user WITH PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE agentnomics TO agentnomics_user;
\q
```

### 3. Configure Environment Variables

Create or update your `.env` file in the project root:

```bash
# Database Configuration
DATABASE_URL=postgresql://agentnomics_user:your_password@localhost:5432/agentnomics
DB_HOST=localhost
DB_PORT=5432
DB_NAME=agentnomics
DB_USER=agentnomics_user
DB_PASSWORD=your_password

# API Keys (required for AI functionality)
OPENAI_API_KEY=your_openai_api_key
LLAMA_CLOUD_API_KEY=your_llama_cloud_key

# Flask Environment
FLASK_ENV=development
```

## Data Population

### 1. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 2. Populate Database from Sidebar Configuration

Run the population script that reads from `sidebar_config.json`:

```bash
python populate_from_sidebar_config.py
```

This script will:
- Clear any existing data
- Create database tables if they don't exist
- Parse `/frontend/public/config/sidebar_config.json`
- Create agent categories matching the JSON structure
- Map CSV files to agent items
- Generate dashboard tiles for key datasets
- Create common prompts for data analysis

### 3. Verify Population

The script should output something like:
```
🎉 Database Population Summary
============================================================

📁 Agent Categories Created: 8
  • ClipboardList Compliance Manager (1 items)
  • ClipboardCheck Inventory Manager (3 items)
  • Folders Procurement Manager (4 items)
  • Warehouse Warehouse Manager (3 items)
  • Receipt Pricing Manager (0 items)
  • Receipt Pricing Manager - Rebates (3 items)
  • Receipt Pricing Manager - Pricing (2 items)
  • Store Store Manager (1 items)

📄 Agent Items Created: 17
📊 Dashboard Tiles Created: 6
💭 Common Prompts Created: 10
```

## Application Startup

### 1. Start Backend Server

```bash
cd backend
python server.py
```

The server will start on http://localhost:5001

### 2. Start Frontend Development Server

```bash
cd frontend
npm install
npm start
```

The frontend will start on http://localhost:3000

### 3. Verify Integration

Test the API endpoints:

```bash
# Test sidebar configuration
curl http://localhost:5001/api/sidebar

# Test dashboard tiles
curl http://localhost:5001/api/dashboard/tiles

# Test common prompts
curl http://localhost:5001/api/common-prompts
```

## Data Structure

### Agent Categories
Based on `sidebar_config.json`:
- **Compliance Manager**: Regulatory and compliance tracking
- **Inventory Manager**: Stock levels and inventory management
- **Procurement Manager**: Supplier relationships and contracts
- **Warehouse Manager**: Logistics and warehouse operations
- **Pricing Manager**: Revenue and pricing strategies (with subcategories)
- **Store Manager**: Sales and retail operations

### CSV File Mapping
Each category contains agent items that reference CSV files in `/frontend/public/reports/`:
- Cisco operations (compliance, inventory, procurement, warehouse)
- Foxconn manufacturing data
- Solectron electronics services
- Rebate and pricing agreements
- Sales transaction data

## Troubleshooting

### Database Connection Issues
1. Verify PostgreSQL is running: `pg_isready`
2. Check connection settings in `.env`
3. Ensure database and user exist
4. Test connection: `psql postgresql://agentnomics_user:password@localhost:5432/agentnomics`

### Population Script Errors
1. Ensure all Python dependencies are installed
2. Verify `sidebar_config.json` exists and is valid JSON
3. Check that CSV files referenced in the config exist in `/frontend/public/reports/`
4. Run script with verbose output to see detailed error messages

### API Endpoint Issues
1. Confirm backend server is running on port 5001
2. Check for CORS issues in browser console
3. Verify database tables were created successfully
4. Test endpoints directly with curl/Postman

## Maintenance

### Re-populating Database
To refresh the database with updated sidebar configuration:

```bash
python populate_from_sidebar_config.py
```

This will clear existing data and repopulate from the current `sidebar_config.json`.

### Adding New Categories/Items
1. Update `/frontend/public/config/sidebar_config.json`
2. Add corresponding CSV files to `/frontend/public/reports/`
3. Run the population script to update the database
4. Restart the backend server

### Database Backup
```bash
pg_dump agentnomics > agentnomics_backup.sql
```

### Database Restore
```bash
psql agentnomics < agentnomics_backup.sql
```

## File Structure

```
/
├── backend/
│   ├── server.py              # Main Flask application
│   ├── models.py              # Database models
│   └── ...
├── frontend/
│   ├── public/
│   │   ├── config/
│   │   │   └── sidebar_config.json    # UI configuration source
│   │   └── reports/                   # CSV data files
│   └── ...
├── populate_from_sidebar_config.py    # Database population script
├── validate_csv_migration.py          # Validation script
├── .env                               # Environment configuration
├── requirements.txt                   # Python dependencies
└── POSTGRESQL_SETUP_README.md        # This file
```

## Support

For issues or questions:
1. Check the troubleshooting section above
2. Verify all prerequisites are met
3. Ensure environment variables are correctly set
4. Test database connectivity independently