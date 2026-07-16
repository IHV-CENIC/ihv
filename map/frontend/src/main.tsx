import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "maplibre-gl/dist/maplibre-gl.css";
import { TooltipProvider } from "@/components/ui/tooltip";
import "./styles.css";
import MapApp from "./MapApp";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <TooltipProvider>
      <MapApp />
    </TooltipProvider>
  </StrictMode>,
);
