# Simple AWS Deployment Guide for Agentnomics Demo Application

This guide provides step-by-step instructions to deploy the Agentnomics AI-powered analytics application on your existing AWS EC2 instance.

## Your Existing AWS Infrastructure

✅ **Already Set Up:**
- **Region**: us-east-2 (Ohio)
- **VPC**: vpc-0e41938bd9945e2e0 (172.31.0.0/16)
- **EC2 Instance**: i-0c429e9370ab70600 (t2.micro)
  - **Public IP**: 18.221.101.228
  - **Public DNS**: ec2-18-221-101-228.us-east-2.compute.amazonaws.com
  - **Private IP**: 172.31.46.134
  - **Key Pair**: agentpem
- **RDS Database**: agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com
  - Engine: PostgreSQL 17.4
  - Username: postgres
- **Security Groups**: 
  - launch-wizard-1 (sg-0aa4976ad395cc23f) - allows HTTP and SSH
  - ec2-rds-1 (sg-05b256b017779eb2f) - allows RDS connection

## Prerequisites

1. Your EC2 key pair file (`agentpem.pem`)
2. OpenAI API key
3. Database password for your RDS instance
4. SSH client (Terminal on Mac/Linux, PuTTY on Windows)

## Step 1: Connect to Your EC2 Instance

### Console Method:
1. Go to **AWS Console** → **EC2** → **Instances**
2. Select instance `i-0c429e9370ab70600` (agentnomics)
3. Click **Connect** → **SSH client**
4. Follow the instructions shown

### CLI Method:
```bash
# Make sure your key file has correct permissions
chmod 400 agentpem.pem

# Connect to your instance
ssh -i "agentpem.pem" ec2-user@18.221.101.228
```

## Step 2: Update Security Group for Application Access

### Console Method:
1. Go to **EC2** → **Security Groups** → `launch-wizard-1` (sg-0aa4976ad395cc23f)
2. **Inbound rules** → **Edit inbound rules** → **Add rule**:
   - **Type**: Custom TCP
   - **Port**: 5001
   - **Source**: 0.0.0.0/0 (or your IP for security)
3. **Save rules**

### CLI Method:
```bash
# Add rule to allow access to port 5001
aws ec2 authorize-security-group-ingress \
    --group-id sg-0aa4976ad395cc23f \
    --protocol tcp \
    --port 5001 \
    --cidr 0.0.0.0/0 \
    --region us-east-2
```

## Step 3: Install Dependencies on EC2

Once connected to your EC2 instance, run these commands:

```bash
# Update system
sudo yum update -y

# Install Python 3.11 and pip
sudo yum install -y python3.11 python3.11-pip

# Install Node.js (for building frontend)
curl -fsSL https://rpm.nodesource.com/setup_18.x | sudo bash -
sudo yum install -y nodejs

# Install Git
sudo yum install -y git

# Install PostgreSQL client (for database connection testing)
sudo yum install -y postgresql15
```

## Step 4: Clone and Setup Application

```bash
# Clone your repository (replace with your actual repo URL)
git clone https://github.com/your-username/Agentnomics-Demo.git
cd Agentnomics-Demo

# Create Python virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt

# Install frontend dependencies and build
cd frontend
npm install
npm run build
cd ..

# Install root dependencies (for concurrently)
npm install
```

## Step 5: Configure Environment Variables

```bash
# Create environment file
cp .env.example .env

# Edit the environment file
nano .env
```

Add these values to your `.env` file:
```bash
FLASK_ENV=production
DATABASE_URL=postgresql://postgres:YOUR_DB_PASSWORD@agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com:5432/postgres
OPENAI_API_KEY=your_openai_api_key_here
LLAMA_CLOUD_API_KEY=your_llama_cloud_api_key_here
```

**Replace:**
- `YOUR_DB_PASSWORD` with your actual RDS password
- `your_openai_api_key_here` with your OpenAI API key

## Step 6: Test Database Connection

```bash
# Test PostgreSQL connection
psql -h agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com -U postgres -d postgres

# If connection works, exit with \q
```

## Step 7: Initialize Database

```bash
# Activate virtual environment if not already active
source venv/bin/activate

# Run database migration
cd backend
python run_migration.py
cd ..
```

## Step 8: Start the Application

```bash
# Start the backend server (serves both API and frontend)
source venv/bin/activate
cd backend
python server.py
```

The Flask backend serves both the API and the built frontend static files.

## Step 9: Access Your Application

Your application will be available at:
- **Public URL**: http://18.221.101.228:5001
- **Public DNS**: http://ec2-18-221-101-228.us-east-2.compute.amazonaws.com:5001

## Step 10: Set Up as System Service (Optional)

To keep your application running after you disconnect:

```bash
# Create systemd service file
sudo nano /etc/systemd/system/agentnomics.service
```

Add this content:
```ini
[Unit]
Description=Agentnomics Application
After=network.target

[Service]
Type=simple
User=ec2-user
WorkingDirectory=/home/ec2-user/Agentnomics-Demo/backend
Environment=PATH=/home/ec2-user/Agentnomics-Demo/venv/bin
ExecStart=/home/ec2-user/Agentnomics-Demo/venv/bin/python /home/ec2-user/Agentnomics-Demo/backend/server.py
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
# Enable and start the service
sudo systemctl daemon-reload
sudo systemctl enable agentnomics
sudo systemctl start agentnomics

# Check status
sudo systemctl status agentnomics
```

## Complete CLI Commands Summary

Here are all the CLI commands you might need:

### Initial Setup:
```bash
# Connect to EC2
chmod 400 agentpem.pem
ssh -i "agentpem.pem" ec2-user@18.221.101.228

# Update security group
aws ec2 authorize-security-group-ingress \
    --group-id sg-0aa4976ad395cc23f \
    --protocol tcp \
    --port 5001 \
    --cidr 0.0.0.0/0 \
    --region us-east-2
```

### On EC2 Instance:
```bash
# System updates and dependencies
sudo yum update -y
sudo yum install -y python3.11 python3.11-pip git postgresql15
curl -fsSL https://rpm.nodesource.com/setup_18.x | sudo bash -
sudo yum install -y nodejs

# Application setup
git clone https://github.com/your-username/Agentnomics-Demo.git
cd Agentnomics-Demo
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
npm install

# Environment configuration
cp .env.example .env
# Edit .env file with your values

# Database setup
cd backend && python run_migration.py && cd ..

# Start application
source venv/bin/activate
cd backend
python server.py
```

### Service Management:
```bash
# Create and manage systemd service
sudo systemctl daemon-reload
sudo systemctl enable agentnomics
sudo systemctl start agentnomics
sudo systemctl status agentnomics
sudo systemctl stop agentnomics
sudo systemctl restart agentnomics
```

### Monitoring:
```bash
# View application logs
sudo journalctl -u agentnomics -f

# Check if application is running
sudo netstat -tlnp | grep :5001

# Check system resources
htop
df -h
free -h
```

## Troubleshooting

### Common Issues:

1. **Port 5001 not accessible**:
   ```bash
   # Check if security group allows port 5001
   aws ec2 describe-security-groups --group-ids sg-0aa4976ad395cc23f --region us-east-2
   ```

2. **Database connection failed**:
   ```bash
   # Test database connection
   psql -h agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com -U postgres -d postgres
   ```

3. **Application not starting**:
   ```bash
   # Check Python virtual environment
   source venv/bin/activate
   which python
   
   # Check dependencies
   pip list
   
   # Run backend directly to see errors
   cd backend
   python server.py
   ```

4. **Frontend not loading**:
   ```bash
   # Rebuild frontend
   cd frontend
   npm run build
   cd ..
   ```

## Security Considerations

1. **Restrict port 5001 access** to your IP only:
   ```bash
   aws ec2 authorize-security-group-ingress \
       --group-id sg-0aa4976ad395cc23f \
       --protocol tcp \
       --port 5001 \
       --cidr YOUR_IP/32 \
       --region us-east-2
   ```

2. **Use environment variables** for sensitive data (already configured)

3. **Keep system updated**:
   ```bash
   sudo yum update -y
   ```

## Estimated Monthly Costs

- **EC2 t2.micro** (existing): ~$8-10
- **RDS t4g.micro** (existing): ~$15-20
- **Data Transfer**: ~$1-5
- **Total**: ~$25-35/month

Your Agentnomics application should now be running on your EC2 instance! Access it at http://18.221.101.228:5001
