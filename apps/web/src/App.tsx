import { useEffect, useState } from "react";
import { checkApi } from "./services/health";

export function App() {
  const [online, setOnline] = useState<boolean | null>(null);
  const refresh = () => { setOnline(null); void checkApi().then(setOnline); };
  useEffect(refresh, []);
  return (
    <main className="container py-5">
      <p className="text-primary fw-semibold">DEVELOPER CONSOLE</p>
      <h1>SupportPilot AI</h1>
      <section className="border rounded-4 p-4 my-4">
        <h2 className="h5">FastAPI connection</h2>
        <p role="status">{online === null ? "Checking…" : online ? "Connected" : "Offline. Start the API with make api."}</p>
        <button className="btn btn-outline-primary" disabled={online === null} onClick={refresh}>Check again</button>
      </section>
    </main>
  );
}
