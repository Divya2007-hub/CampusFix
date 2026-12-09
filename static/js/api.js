// Share request encoding and friendly error handling across screens.
export async function api(path, method = "GET", body) {
  let response;
  try {
    // Same-origin paths keep the app independent of its deployment hostname.
    response = await fetch("/api" + path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Couldn’t reach CampusFix. Check your connection and try again.");
  }
  // Keep the status for illustrated 404s while surfacing readable API feedback.
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    const error = new Error(data?.detail || "Something went wrong. Try again shortly.");
    error.status = response.status;
    throw error;
  }
  return data;
}
