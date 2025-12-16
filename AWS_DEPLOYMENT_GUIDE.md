# AWS Deployment Guide for Agentnomics Demo Application

This guide provides step-by-step instructions to deploy the Agentnomics AI-powered analytics application on AWS using your existing infrastructure.

## Your Existing AWS Infrastructure

✅ **Already Set Up:**
- **Region**: us-east-2 (Ohio)
- **VPC**: vpc-0e41938bd9945e2e0 (172.31.0.0/16)
- **RDS Database**: agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com
  - Engine: PostgreSQL 17.4
  - Username: postgres
  - Instance: db.t4g.micro
- **Security Groups**: 
  - RDS Security Group: sg-0ba3dd677c3b309e6 (rds-ec2-1)
  - EC2 Security Group: sg-05b256b017779eb2f (ec2-rds-1)
- **Subnets**: 6 subnets across 3 availability zones

## Architecture Overview

The application consists of:
- **Frontend**: React 18 application (served as static files)
- **Backend**: Python Flask API with LlamaIndex for RAG functionality
- **Database**: Your existing PostgreSQL RDS instance
- **Storage**: S3 for document storage and vector stores
- **Compute**: ECS Fargate for containerized deployment

## Prerequisites

1. AWS Account with administrative access
2. Docker installed locally (for building the image)
3. Domain name (optional, for custom domain)
4. OpenAI API key
5. LlamaCloud API key (optional)
6. **Database password** for your existing RDS instance

## Placeholder Explanations

Throughout this guide, you'll see placeholders that need to be replaced with your actual values:

- `898949652546`: Your AWS account ID (already identified)
- `your-openai-api-key`: Your actual OpenAI API key starting with "sk-"
- `your-database-password`: The password for your existing RDS instance
- `yourdomain.com`: Your actual domain name if using a custom domain
- `[TIMESTAMP]`: Replace with current timestamp for unique S3 bucket names

## Step 1: Create Additional Security Groups

Since you already have a VPC and RDS setup, we just need to create security groups for the Application Load Balancer and ECS tasks.

### 1.1 Create ALB Security Group

1. Go to **AWS Console** → **EC2** → **Security Groups** (make sure you're in **us-east-2** region)
2. Click **Create security group**
3. Configure:
   - **Name**: `agentnomics-alb-sg`
   - **Description**: `Security group for ALB`
   - **VPC**: Select `vpc-0e41938bd9945e2e0` (your existing VPC)
4. **Inbound rules** → **Add rule**:
   - **Type**: HTTP, **Port**: 80, **Source**: `0.0.0.0/0`
   - **Type**: HTTPS, **Port**: 443, **Source**: `0.0.0.0/0`
5. **Create security group**
6. **Note down the Security Group ID** (e.g., sg-xxxxxxxxx)

### 1.2 Create ECS Security Group

1. Create another security group:
   - **Name**: `agentnomics-ecs-sg`
   - **Description**: `Security group for ECS tasks`
   - **VPC**: Select `vpc-0e41938bd9945e2e0`
2. **Inbound rules** → **Add rule**:
   - **Type**: Custom TCP, **Port**: 5001, **Source**: Select the ALB security group you just created
3. **Create security group**
4. **Note down the Security Group ID**

### 1.3 Update Existing RDS Security Group

Your RDS instance uses security group `sg-0ba3dd677c3b309e6`. We need to allow connections from ECS:

1. Go to **Security Groups** → Find `rds-ec2-1` (sg-0ba3dd677c3b309e6)
2. **Inbound rules** → **Edit inbound rules** → **Add rule**:
   - **Type**: PostgreSQL, **Port**: 5432, **Source**: Select your new ECS security group
3. **Save rules**

## Step 2: Set Up S3 Storage

### 2.1 Create S3 Buckets

**Documents Bucket:**
1. Go to **AWS Console** → **S3** → **Create bucket**
2. **Bucket name**: `agentnomics-documents-[TIMESTAMP]` 
   - Replace `[TIMESTAMP]` with current timestamp (e.g., `agentnomics-documents-20241004`)
   - Bucket names must be globally unique
3. **Region**: `US East (Ohio) us-east-2`
4. **Block Public Access**: Keep all boxes checked (recommended)
5. **Bucket Versioning**: Enable (optional)
6. **Default encryption**: Enable with Amazon S3 managed keys (SSE-S3)
7. Click **Create bucket**
8. **Note down the bucket name**

**Vector Stores Bucket:**
1. Repeat above steps with:
   - **Bucket name**: `agentnomics-vectorstores-[TIMESTAMP]`
2. **Note down the bucket name**

## Step 3: Create IAM Roles

### 3.1 ECS Task Execution Role

1. Go to **AWS Console** → **IAM** → **Roles** → **Create role**
2. **Trusted entity type**: AWS service
3. **Use case**: Elastic Container Service → Elastic Container Service Task
4. Click **Next**
5. **Permissions policies**: Search and select `AmazonECSTaskExecutionRolePolicy`
6. Click **Next**
7. **Role name**: `agentnomics-execution-role`
8. **Description**: `Execution role for Agentnomics ECS tasks`
9. Click **Create role**
10. **Note down the Role ARN** (e.g., `arn:aws:iam::898949652546:role/agentnomics-execution-role`)

### 3.2 ECS Task Role

1. Create another role with same trusted entity (ECS Task)
2. **Don't attach any policies yet** - we'll create a custom one
3. **Role name**: `agentnomics-task-role`
4. Click **Create role**
5. **Click on the role** → **Add permissions** → **Create inline policy**
6. **JSON tab** → paste this policy (replace bucket names with your actual bucket names):

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": [
                "s3:GetObject",
                "s3:PutObject",
                "s3:DeleteObject",
                "s3:ListBucket"
            ],
            "Resource": [
                "arn:aws:s3:::agentnomics-documents-[TIMESTAMP]",
                "arn:aws:s3:::agentnomics-documents-[TIMESTAMP]/*",
                "arn:aws:s3:::agentnomics-vectorstores-[TIMESTAMP]",
                "arn:aws:s3:::agentnomics-vectorstores-[TIMESTAMP]/*"
            ]
        }
    ]
}
```

7. **Policy name**: `agentnomics-s3-policy`
8. Click **Create policy**
9. **Note down the Role ARN**

## Step 4: Build and Push Docker Image

### 4.1 Create ECR Repository

1. Go to **AWS Console** → **Elastic Container Registry** → **Repositories** (ensure you're in **us-east-2**)
2. Click **Create repository**
3. **Repository name**: `agentnomics-demo`
4. **Visibility settings**: Private
5. Click **Create repository**
6. **Click on the repository** → **View push commands**
7. **Note down the repository URI** (e.g., `898949652546.dkr.ecr.us-east-2.amazonaws.com/agentnomics-demo`)

### 4.2 Build and Push Image (Local Terminal)

**Important**: You need Docker installed on your local machine for this step.

1. **Open terminal** in your project directory
2. **Build the image**:
   ```bash
   docker build -t agentnomics-demo .
   ```
3. **Get login token**:
   ```bash
   aws ecr get-login-password --region us-east-2 | docker login --username AWS --password-stdin 898949652546.dkr.ecr.us-east-2.amazonaws.com
   ```
4. **Tag the image**:
   ```bash
   docker tag agentnomics-demo:latest 898949652546.dkr.ecr.us-east-2.amazonaws.com/agentnomics-demo:latest
   ```
5. **Push to ECR**:
   ```bash
   docker push 898949652546.dkr.ecr.us-east-2.amazonaws.com/agentnomics-demo:latest
   ```

## Step 5: Set Up ECS

### 5.1 Create ECS Cluster

1. Go to **AWS Console** → **Elastic Container Service** → **Clusters** (ensure you're in **us-east-2**)
2. Click **Create cluster**
3. **Cluster name**: `agentnomics-cluster`
4. **Infrastructure**: AWS Fargate (serverless)
5. Click **Create**

### 5.2 Create CloudWatch Log Group

1. Go to **AWS Console** → **CloudWatch** → **Log groups**
2. Click **Create log group**
3. **Log group name**: `/ecs/agentnomics`
4. **Retention setting**: 7 days (or your preference)
5. Click **Create**

### 5.3 Create Task Definition

1. Go to **ECS** → **Task definitions** → **Create new task definition**
2. **Task definition family**: `agentnomics-task`
3. **Launch type**: AWS Fargate
4. **Operating system/Architecture**: Linux/X86_64
5. **Task size**:
   - **CPU**: 0.5 vCPU
   - **Memory**: 1 GB
6. **Task roles**:
   - **Task execution role**: `agentnomics-execution-role`
   - **Task role**: `agentnomics-task-role`

**Container Configuration:**
1. **Container name**: `agentnomics-container`
2. **Image URI**: `898949652546.dkr.ecr.us-east-2.amazonaws.com/agentnomics-demo:latest`
3. **Port mappings**: 
   - **Container port**: 5001
   - **Protocol**: TCP
4. **Environment variables** → **Add environment variable** (add each one):
   - `FLASK_ENV` = `production`
   - `DATABASE_URL` = `postgresql://postgres:your-database-password@agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com:5432/postgres`
     - Replace `your-database-password` with your actual RDS password
   - `OPENAI_API_KEY` = `your-openai-api-key`
   - `LLAMA_CLOUD_API_KEY` = `your-llama-cloud-api-key` (if you have one)
   - `AWS_S3_BUCKET_DOCUMENTS` = `agentnomics-documents-[TIMESTAMP]`
   - `AWS_S3_BUCKET_VECTORSTORES` = `agentnomics-vectorstores-[TIMESTAMP]`

5. **Logging**:
   - **Log driver**: awslogs
   - **awslogs-group**: `/ecs/agentnomics`
   - **awslogs-region**: `us-east-2`
   - **awslogs-stream-prefix**: `ecs`

6. Click **Create**

## Step 6: Set Up Application Load Balancer

### 6.1 Create Target Group

1. Go to **AWS Console** → **EC2** → **Target Groups**
2. Click **Create target group**
3. **Target type**: IP addresses
4. **Target group name**: `agentnomics-targets`
5. **Protocol**: HTTP, **Port**: 5001
6. **VPC**: Select `vpc-0e41938bd9945e2e0` (your existing VPC)
7. **Health check settings**:
   - **Health check path**: `/` (or `/health` if you have a health endpoint)
   - **Health check port**: Traffic port
8. Click **Next** → **Create target group** (don't register targets yet)
9. **Note down the Target Group ARN**

### 6.2 Create Application Load Balancer

1. Go to **EC2** → **Load Balancers** → **Create load balancer**
2. Choose **Application Load Balancer**
3. **Load balancer name**: `agentnomics-alb`
4. **Scheme**: Internet-facing
5. **IP address type**: IPv4
6. **VPC**: Select `vpc-0e41938bd9945e2e0`
7. **Mappings**: Select the **public subnets**:
   - `subnet-0cc5baa5847359067` (us-east-2a, 172.31.0.0/20)
   - `subnet-05e346c41c36e363c` (us-east-2b, 172.31.16.0/20)
   - `subnet-0d4dcdc8fd2541b7e` (us-east-2c, 172.31.32.0/20)
8. **Security groups**: Select your ALB security group (`agentnomics-alb-sg`)
9. **Listeners and routing**:
   - **Protocol**: HTTP, **Port**: 80
   - **Default action**: Forward to `agentnomics-targets`
10. Click **Create load balancer**
11. **Note down the Load Balancer DNS name** (e.g., `agentnomics-alb-123456789.us-east-2.elb.amazonaws.com`)

## Step 7: Create ECS Service

1. Go to **ECS** → **Clusters** → `agentnomics-cluster` → **Services** → **Create**
2. **Launch type**: Fargate
3. **Task Definition**: Select `agentnomics-task` (latest revision)
4. **Service name**: `agentnomics-service`
5. **Number of tasks**: 2 (for high availability)
6. **Deployment configuration**: Rolling update
7. **Networking**:
   - **VPC**: `vpc-0e41938bd9945e2e0`
   - **Subnets**: Select the **public subnets** (same ones used for ALB):
     - `subnet-0cc5baa5847359067` (us-east-2a)
     - `subnet-05e346c41c36e363c` (us-east-2b)
     - `subnet-0d4dcdc8fd2541b7e` (us-east-2c)
   - **Security groups**: Select `agentnomics-ecs-sg`
   - **Auto-assign public IP**: ENABLED
8. **Load balancing**:
   - **Load balancer type**: Application Load Balancer
   - **Load balancer**: Select `agentnomics-alb`
   - **Container to load balance**: `agentnomics-container:5001`
   - **Target group**: Select `agentnomics-targets`
9. Click **Create**

**Wait for deployment** (5-10 minutes). The service will start tasks and register them with the load balancer.

## Step 8: Test Your Deployment

### 8.1 Check Service Health

1. Go to **ECS** → **Clusters** → `agentnomics-cluster` → **Services** → `agentnomics-service`
2. **Tasks** tab → Verify tasks are in **RUNNING** status
3. If tasks are failing, check **Logs** tab for error messages

### 8.2 Test Load Balancer

1. Go to **EC2** → **Load Balancers** → `agentnomics-alb`
2. Copy the **DNS name** (e.g., `agentnomics-alb-123456789.us-east-2.elb.amazonaws.com`)
3. **Open in browser**: `http://[DNS-NAME]`
4. You should see your Agentnomics application

### 8.3 Check Target Health

1. Go to **EC2** → **Target Groups** → `agentnomics-targets`
2. **Targets** tab → Verify targets show **healthy** status
3. If unhealthy, check security groups and health check settings

## Step 9: Database Migration (Important!)

Your application needs to initialize the database tables. You have two options:

### Option A: Using ECS Exec (Recommended)

1. **Enable ECS Exec** on your service:
   - Go to **ECS** → **Clusters** → `agentnomics-cluster` → **Services** → `agentnomics-service`
   - **Update service** → **Configuration** → Check **Enable Execute Command**
   - **Update**

2. **Run migration** (you'll need AWS CLI for this):
   ```bash
   # Get task ID
   aws ecs list-tasks --cluster agentnomics-cluster --service-name agentnomics-service --region us-east-2
   
   # Execute command (replace TASK-ID with actual task ID)
   aws ecs execute-command \
       --cluster agentnomics-cluster \
       --task TASK-ID \
       --container agentnomics-container \
       --interactive \
       --command "/bin/bash" \
       --region us-east-2
   
   # Inside the container:
   cd /app/backend
   python run_migration.py
   ```

### Option B: Temporary Migration Task

1. Create a one-time task with the same task definition
2. Override the command to run migration
3. Let it complete and stop

## Step 10: Domain and SSL (Optional)

### 10.1 Request SSL Certificate

1. Go to **AWS Console** → **Certificate Manager** → **Request certificate** (ensure you're in **us-east-2**)
2. **Domain names**: 
   - `yourdomain.com`
   - `www.yourdomain.com`
3. **Validation method**: DNS validation (recommended)
4. Click **Request**
5. **Follow DNS validation steps** (add CNAME records to your domain)
6. **Wait for validation** (can take up to 30 minutes)

### 10.2 Add HTTPS Listener to Load Balancer

1. Go to **EC2** → **Load Balancers** → `agentnomics-alb` → **Listeners**
2. **Add listener**:
   - **Protocol**: HTTPS, **Port**: 443
   - **Default actions**: Forward to `agentnomics-targets`
   - **Security policy**: ELBSecurityPolicy-TLS-1-2-2017-01 (or latest)
   - **Default SSL certificate**: Choose your certificate
3. **Save**

### 10.3 Update DNS Records

1. **In your domain registrar**, create an **A record** or **CNAME**:
   - **Name**: `@` (for root domain) or `www`
   - **Value**: Your load balancer DNS name
   - **TTL**: 300 (5 minutes)

## Step 11: Monitoring Setup

### 11.1 CloudWatch Alarms

1. Go to **CloudWatch** → **Alarms** → **Create alarm**

**High CPU Alarm:**
- **Metric**: ECS → By Service → CPUUtilization
- **Service**: `agentnomics-cluster/agentnomics-service`
- **Statistic**: Average
- **Period**: 5 minutes
- **Threshold**: Greater than 80%
- **Evaluation periods**: 2
- **Alarm name**: `agentnomics-high-cpu`

**High Memory Alarm:**
- Same steps but choose **MemoryUtilization** metric

### 11.2 Log Monitoring

1. Go to **CloudWatch** → **Log groups** → `/ecs/agentnomics`
2. Set up **log insights** queries for error monitoring
3. Create **metric filters** for specific error patterns

## Step 12: Auto Scaling (Optional)

### 12.1 Set Up Service Auto Scaling

1. Go to **ECS** → **Clusters** → `agentnomics-cluster` → **Services** → `agentnomics-service`
2. **Auto Scaling** tab → **Create**
3. **Minimum capacity**: 2
4. **Desired capacity**: 2  
5. **Maximum capacity**: 10
6. **IAM role**: Create new role (AWSApplicationAutoscalingECSServiceRole)
7. **Add scaling policy**:
   - **Policy name**: `agentnomics-cpu-scaling`
   - **ECS service metric**: Average CPU utilization
   - **Target value**: 70%
   - **Scale-out cooldown**: 300 seconds
   - **Scale-in cooldown**: 300 seconds

## Troubleshooting Common Issues

### Tasks Keep Stopping

**Check CloudWatch Logs:**
1. Go to **CloudWatch** → **Log groups** → `/ecs/agentnomics`
2. Look for error messages in the latest log streams

**Common Issues:**
- **Database connection failed**: 
  - Verify RDS endpoint: `agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com`
  - Check security group `sg-0ba3dd677c3b309e6` allows connections from ECS security group
  - Verify database password in environment variables
- **Environment variables missing**: Verify all required env vars are set
- **Image pull errors**: Check ECR repository permissions
- **Port conflicts**: Ensure container port 5001 is correctly configured

### Load Balancer Health Checks Failing

1. **Check Target Group health**: EC2 → Target Groups → `agentnomics-targets`
2. **Verify security groups**: 
   - ALB security group allows HTTP/HTTPS from internet
   - ECS security group allows traffic from ALB security group on port 5001
3. **Check health check path**: Ensure your app responds to the health check endpoint
4. **Review container logs**: Look for application startup errors

### Database Connection Issues

1. **Verify RDS endpoint**: Your endpoint is `agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com:5432`
2. **Security groups**: 
   - RDS security group `sg-0ba3dd677c3b309e6` should allow connections from ECS security group
   - You may need to add your ECS security group to the existing rules
3. **Database name**: Use `postgres` (the default database) or create a new database named `agentnomics`

## Your Existing Infrastructure Summary

- **Region**: us-east-2 (Ohio)
- **VPC**: vpc-0e41938bd9945e2e0
- **RDS Endpoint**: agentdb.c3emquookhq3.us-east-2.rds.amazonaws.com
- **RDS Security Group**: sg-0ba3dd677c3b309e6
- **Available Subnets**:
  - Public: subnet-0cc5baa5847359067, subnet-05e346c41c36e363c, subnet-0d4dcdc8fd2541b7e
  - Private: subnet-057dc542ca22eb2b2, subnet-0d545dccdadee01c5, subnet-0ade18b48117edd7a

## Estimated Monthly Costs

- **ECS Fargate** (2 tasks, 0.5 vCPU, 1GB RAM): ~$30-60
- **RDS t4g.micro** (existing): ~$15-20  
- **Application Load Balancer**: ~$20
- **S3 Storage**: ~$5-15 (depending on usage)
- **Data Transfer**: ~$5-10
- **CloudWatch Logs**: ~$2-5
- **Total**: ~$75-130/month

## Security Best Practices

1. **Use AWS Secrets Manager** for sensitive environment variables instead of plain text
2. **Enable VPC Flow Logs** for network monitoring
3. **Implement AWS WAF** on the Application Load Balancer for web application protection
4. **Regular security updates** for container images
5. **Enable CloudTrail** for API logging and auditing
6. **Use least privilege** IAM policies

## Next Steps After Deployment

1. **Monitor application performance** using CloudWatch metrics
2. **Set up backup strategies** for RDS and S3
3. **Implement CI/CD pipeline** for automated deployments
4. **Configure log aggregation** and alerting
5. **Plan for disaster recovery** across multiple availability zones
6. **Optimize costs** by monitoring usage patterns

Your Agentnomics application should now be running on AWS using your existing infrastructure! Access it using your load balancer DNS name or custom domain.
