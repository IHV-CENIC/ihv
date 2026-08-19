import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { TooltipProvider } from "@/components/ui/tooltip";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import "./styles.css";
import FieldCaptureWorkspace from "./FieldCaptureWorkspace";
import MapApp from "./MapApp";

maplibregl.setWorkerUrl("/maplibre-gl-worker.mjs");

const app =
  window.location.pathname === "/field-capture" ? <FieldCaptureWorkspace /> : <MapApp />;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <TooltipProvider>{app}</TooltipProvider>
  </StrictMode>,
);
