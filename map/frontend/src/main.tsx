import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { TooltipProvider } from "@/components/ui/tooltip";
import "./styles.css";
import FieldCaptureWorkspace from "./FieldCaptureWorkspace";
import MapApp from "./MapApp";

const app =
  window.location.pathname === "/field-capture" ? <FieldCaptureWorkspace /> : <MapApp />;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <TooltipProvider>{app}</TooltipProvider>
  </StrictMode>,
);
