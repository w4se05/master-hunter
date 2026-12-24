// Runs before the first paint, so a night reader never sees a flash of paper.
try { document.documentElement.dataset.theme = localStorage.getItem("theme") ?? "paper"; } catch { document.documentElement.dataset.theme = "paper"; }
