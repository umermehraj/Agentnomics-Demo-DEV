# --- React dev image ---
    FROM node:18-alpine

    # Create app directory
    WORKDIR /app
    
    # Install deps first (leverages cache)
    COPY package*.json ./
    RUN npm install
    
    # Copy source
    COPY . .
    
    ARG REACT_APP_API_URL
    ENV REACT_APP_API_URL=$REACT_APP_API_URL

    RUN npm run build

    # Expose the CRA dev‑server port
    EXPOSE 3000
    
    # Start in dev mode with hot reload
    CMD ["npm", "start"]