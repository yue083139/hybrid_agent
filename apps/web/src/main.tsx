import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { applyHighlightAlpha, readHighlightAlpha } from "./highlightPreferences";

applyHighlightAlpha(readHighlightAlpha());

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
