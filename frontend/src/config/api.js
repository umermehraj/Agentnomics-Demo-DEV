// API Configuration
// Automatically uses correct URL based on environment:
// - Development (npm start): http://localhost:5001
// - Production (npm run build): http://18.221.101.228:5001
export const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:5001';

// Log the API URL being used (helpful for debugging)
console.log('🔗 API Base URL:', API_BASE_URL);

// Feature flags
export const SHOW_WORKFLOWS = false;  // Set to true to enable workflow features

// Helper function to build API URLs
export const buildApiUrl = (endpoint) => `${API_BASE_URL}${endpoint}`;