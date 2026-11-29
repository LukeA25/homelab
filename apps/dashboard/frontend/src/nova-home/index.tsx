import { createRoot } from "react-dom/client";
import { NovaNotifications } from "../components/NovaNotifications";
import "./transition.js";

if (window.location.hostname === "nova.home.arpa") {
  createRoot(document.getElementById("nova-notifications")!).render(<NovaNotifications />);
}
