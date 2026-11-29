import "./nova-home/transition.css";

const path = window.location.pathname;

if (path === "/") {
  void import("./nova-home");
} else {
  void import("./legacy");
}
