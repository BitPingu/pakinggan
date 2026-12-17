// Base URL for the FastAPI backend.
const API_BASE_URL = import.meta.env.DEV
  ? `http://${window.location.hostname}:8000`
  : import.meta.env.VITE_API_URL

export default API_BASE_URL
