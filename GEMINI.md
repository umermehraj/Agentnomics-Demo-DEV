# Project Overview

This is a full-stack AI-powered analytics application that provides intelligent document processing and querying capabilities for healthcare procurement data. The application combines a React frontend with a Python Flask backend, using LlamaIndex for RAG (Retrieval Augmented Generation) functionality.

**Tech Stack:**

*   **Frontend:** React 18 with Create React App, Tailwind CSS, ECharts for visualizations
*   **Backend:** Python Flask with CORS enabled, LlamaIndex for RAG
*   **AI/ML:** OpenAI GPT models, BM25 retriever for hybrid search capabilities

# Building and Running

**Prerequisites:**

*   Node.js (for frontend)
*   Python 3.8+ (for backend)
*   OpenAI API key
*   LlamaCloud API key (optional)

**Setup Instructions:**

1.  **Clone the repository:**
    ```bash
    git clone <repository-url>
    cd Agentnomics-Demo
    ```
2.  **Create Python virtual environment:**
    ```bash
    python -m venv venv
    source venv/bin/activate  # On Windows: venv\Scripts\activate
    ```
3.  **Install Python dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
4.  **Install Node.js dependencies:**
    ```bash
    # Install root dependencies (for concurrently)
    npm install

    # Install frontend dependencies
    cd frontend
    npm install
    cd ..
    ```
5.  **Environment Configuration:**
    ```bash
    # Copy the example environment file
    cp .env.example .env

    # Edit .env and add your API keys:
    # OPENAI_API_KEY=your_openai_api_key_here
    # LLAMA_CLOUD_API_KEY=your_llama_cloud_api_key_here
    ```

**Usage:**

*   **Start all services at once (Recommended):**
    ```bash
    npm run start-all
    ```
    This will start:
    *   Backend server (Flask) on http://127.0.0.1:5000
    *   Actions service (background processing)
    *   Frontend development server on http://localhost:3000
*   **Run with Docker:**
    ```bash
    docker build -t my-streamlit-app .
    docker run -p 8501:8501 my-streamlit-app
    ```

# Development Conventions

*   The `master` branch is the production-ready branch.
*   The `develop` branch is for all new changes.
*   Create feature branches from `develop` (e.g., `feature/your-branch-name`).
*   Merge completed feature branches back into `develop`.
*   After testing, merge `develop` into `master`.
