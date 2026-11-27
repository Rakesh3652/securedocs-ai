// App.jsx
// The top-level component: places the Sidebar and the ChatArea side by side.

import Sidebar from "./components/Sidebar";    // "./" = start from this file's folder
import ChatArea from "./components/ChatArea";

export default function App() {
  return (
    // The outer box: fills the whole screen, children side by side
    <div className="flex h-screen bg-paper text-ink">
      <Sidebar />
      <ChatArea />
    </div>
  );
}