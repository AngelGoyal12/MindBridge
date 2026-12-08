
import React from "react";
import { createRoot } from "react-dom/client";
import VideoConsultationDemo from "./pages/VideoConsultationDemo";

createRoot(document.getElementById("video-test-root")).render(
  <React.StrictMode>
    <VideoConsultationDemo />
  </React.StrictMode>
);
