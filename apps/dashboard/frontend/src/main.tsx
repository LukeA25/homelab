import "./nova-home/transition.css";

const path = window.location.pathname;

if (path === "/") {
  document.documentElement.classList.add("nova-home-document");
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", "#12271f");
  void import("./nova-home");
} else {
  void import("./legacy");
}
