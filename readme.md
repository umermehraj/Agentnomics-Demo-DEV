# Agentnomics.ai Demo Application

This is a full-stack AI-powered analytics application that provides intelligent document processing and querying capabilities for healthcare procurement data. The application combines a React frontend with a Python Flask backend, using LlamaIndex for RAG (Retrieval Augmented Generation) functionality.

## How it works

The application first formats the data into a more readable format for the LLM.
Next, the more readable data file is given to the llamaindex API to be chunked, indexed, and stored in a VectorDB.
Once the user asks a question to the Agent, the users's question is used to fetch relevant context from the vectorDB.
This relevant context, along with the user's question, is then fed to a custom prompt template.
This prompt is then fed to the LLM to generate a response.
Finally, the LLM's response is outputted by the Agent back to the user in a natural language.

**Tech Stack:**
- Frontend: React 18 with Create React App, Tailwind CSS, ECharts for visualizations
- Backend: Python Flask with CORS enabled, LlamaIndex for RAG
- AI/ML: OpenAI GPT models, BM25 retriever for hybrid search capabilities

## Installation

### Prerequisites
- Node.js (for frontend)
- Python 3.8+ (for backend)
- OpenAI API key
- LlamaCloud API key (optional)

### Setup Instructions

1. **Clone the repository:**
```bash
git clone <repository-url>
cd Agentnomics-Demo
```

2. **Create Python virtual environment:**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install Python dependencies:**
```bash
pip install -r requirements.txt
```

4. **Install Node.js dependencies:**
```bash
# Install root dependencies (for concurrently)
npm install

# Install frontend dependencies
cd frontend
npm install
cd ..
```

5. **Environment Configuration:**
```bash
# Copy the example environment file
cp .env.example .env

# Edit .env and add your API keys:
# OPENAI_API_KEY=your_openai_api_key_here
# LLAMA_CLOUD_API_KEY=your_llama_cloud_api_key_here
```

## Usage

### Option 1: Start All Services at Once (Recommended)
```bash
# Start all services concurrently
npm run start-all
```

This will start:
- Backend server (Flask) on http://127.0.0.1:5000
- Actions service (background processing)
- Frontend development server on http://localhost:3000

### Option 2: Start Services Manually

**Terminal 1 - Backend Server:**
```bash
python3 backend/server.py
```

**Terminal 2 - Actions Service:**
```bash
python3 actions.py
```

**Terminal 3 - Frontend:**
```bash
cd frontend
npm start
```

### Option 3: Streamlit Standalone (Alternative Interface)
```bash
source venv/bin/activate
streamlit run app.py
```

## Application Access

- **Main Application:** http://localhost:3000 (React frontend)
- **Backend API:** http://127.0.0.1:5000 (Flask server)
- **Streamlit Interface:** http://localhost:8501 (if using streamlit option)

## Docker container

To run the docker container use the following commands:

```
docker build -t my-streamlit-app .
docker run -p 8501:8501 my-streamlit-app
```

## Dependencies (more to be added)

```
pip install langchain pypdf2 python-dotenv streamlit
pip install -U langchain-community
pip install openai
pip install tiktoken
pip install faiss-cpu
pip install langchain-qdrant
pip install pywin32
```


## Repository convention

The 'master' branch is the production-ready branch, that reflects the most up-to-date presentable/usable version of our codebase.

The 'develop' branch is the branch that will be used for any and all changes
- Prior to updating the 'master' branch, everything must first be tested in the 'develop' branch to ensure seamless transition to a new version of the code in the 'master' branch
- To make any changes, a branch must be created from the 'develop' branch, and upon completion should be merged back into 'develop'. If testing is successful, only then is 'develop' merged with 'master'
- Active changes will be made in temporary repositories that will fall under broader categories such as:
    - feature
    - bugfix
    - hotfix
    - etc.
- For example, if the change is a feature, the branch will be named as follows: 'feature/your-branch-name'
- Once the changes that the branch was created for are completed, they must be merged into 'develop', tested to ensure everything works as expected, and delete the temporary branch

## Creating a temporary branch

Follow these steps to create a temporary branch:

```
git checkout develop
git checkout -b your-branch-name
```

Whenever you want to make the first push of this new branch, do:

```
git push origin your-branch-name
```
## Merging and deleting a temporary branch

To merge and then delete a temporary branch upon successful testing, follow these steps:

```
git checkout develop
git merge your-branch-name
```

Upon testing develop and ensuring everything works properly, to delete your temporary branch:
```
git branch -d your-branch-name
```

## Update the master

Upon merging all new changes into develop, and testing it to make sure everything works properly, to update the master:

```
git checkout master
git merge develop
git push origin master
```