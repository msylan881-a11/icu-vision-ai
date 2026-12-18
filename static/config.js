// Deployment mode configuration.
// USE_LOCAL_BACKEND = true  -> everything runs in the browser (localStorage).
//   Required for Firebase Hosting (static-only, no server).
// USE_LOCAL_BACKEND = false -> calls a real FastAPI backend.
//   Set API_BASE to the backend URL (e.g. Render) when using split hosting.
window.USE_LOCAL_BACKEND = true;
window.API_BASE = "";
