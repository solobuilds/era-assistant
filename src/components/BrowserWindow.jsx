import React from "react";
import BrowserControlPanel from "./browser/BrowserControlPanel";

/**
 * BrowserWindow (Legacy wrapper)
 * ------------------------------
 * This file is kept to avoid touching a lot of existing wiring in `App.jsx`.
 * The old WEB_AGENT_VIEW UI is replaced with the new cyber-neon glassmorphism
 * BrowserControlPanel.
 *
 * Props (compatible with old usage):
 * - imageSrc: base64 screenshot (png)
 * - logs: string[]
 * - onClose: () => void
 * - socket: socket.io client
 *
 * Additional (optional) props:
 * - state: structured browser state if you emit it from backend
 */
const BrowserWindow = ({ imageSrc, logs, onClose, socket, state }) => {
  return (
    <div className="w-full h-full">
      <BrowserControlPanel
        socket={socket}
        logs={logs || []}
        imageSrc={imageSrc}
        onClose={onClose}
        state={state}
      />
    </div>
  );
};

export default BrowserWindow;
