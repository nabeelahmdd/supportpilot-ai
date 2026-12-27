export async function checkApi(): Promise<boolean> {
  try {
    const response = await fetch("/api/v1/health");
    return response.ok && (await response.json()).status === "ok";
  } catch {
    return false;
  }
}
