// Apply the saved theme before first paint so there is no flash. A file, not an inline script,
// so the Content-Security-Policy can keep script-src 'self'.
try {
  var t = localStorage.getItem("pfms.theme");
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
} catch (e) {}
