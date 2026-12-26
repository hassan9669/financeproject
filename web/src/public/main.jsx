import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "../theme.css";
import "./public.css";
import { startPacking } from "../pack.js";
import { startPrefetch } from "../api.js";

startPacking();
startPrefetch();

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
