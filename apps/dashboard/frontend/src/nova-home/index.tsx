import { Conversation } from "./Conversation";
import { CheckIn } from "./CheckIn";
import { WorkStatus } from "./WorkStatus";
import { createRoot } from "react-dom/client";
import { NovaNotifications } from "../components/NovaNotifications";
import "./transition.js";

if (window.location.hostname === "nova.home.arpa") {
  createRoot(document.getElementById("nova-notifications")!).render(<NovaNotifications />);
  createRoot(document.getElementById("nova-jobs")!).render(<><Conversation /><WorkStatus /><CheckIn /></>);
}
