import "bootstrap-icons/font/bootstrap-icons.css";
import "maplibre-gl/dist/maplibre-gl.css";
import "./styles.css";

import { setWorkerUrl } from "maplibre-gl";
// MapLibre looks for its worker next to its own file, which bundlers relocate.
// Importing it as a worker lets Vite build it and gives us the final URL.
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import App from "./App";
import { SignInProvider } from "./auth";

setWorkerUrl(maplibreWorkerUrl);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <SignInProvider>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </SignInProvider>
  </StrictMode>,
);
