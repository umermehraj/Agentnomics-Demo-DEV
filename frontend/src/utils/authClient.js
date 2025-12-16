import { API_BASE_URL } from "../config/api";

let authToken = null;
let fetchWrapped = false;
let originalFetch = typeof window !== "undefined" ? window.fetch : null;

function shouldAttachAuth(input) {
  if (!input) return false;
  const extractUrl = (candidate) => {
    if (typeof candidate === "string") return candidate;
    if (candidate && typeof candidate === "object" && "url" in candidate) {
      return candidate.url;
    }
    return "";
  };
  const url = extractUrl(input) || "";
  return url.startsWith(API_BASE_URL) || url.startsWith("/api/");
}

function ensureFetchWrapper() {
  if (fetchWrapped || typeof window === "undefined" || typeof window.fetch !== "function") {
    return;
  }
  originalFetch = window.fetch.bind(window);
  window.fetch = (input, options = {}) => {
    const headers = new Headers(options.headers || {});
    if (authToken && shouldAttachAuth(input)) {
      headers.set("Authorization", `Bearer ${authToken}`);
    }
    const finalOptions = {
      ...options,
      headers,
    };
    return originalFetch(input, finalOptions);
  };
  fetchWrapped = true;
}

ensureFetchWrapper();

export function setAuthToken(token) {
  authToken = token || null;
  ensureFetchWrapper();
}

export function clearAuthToken() {
  authToken = null;
}

export function getAuthToken() {
  return authToken;
}

export function authFetch(url, options = {}) {
  ensureFetchWrapper();
  const headers = { ...(options.headers || {}) };
  if (authToken && shouldAttachAuth(url)) {
    headers["Authorization"] = `Bearer ${authToken}`;
  }
  const finalOptions = {
    ...options,
    headers,
  };
  const fetchImpl = originalFetch || fetch;
  return fetchImpl(url, finalOptions);
}
