// vite.config.js
// Settings for Vite, the tool that runs and builds our React app.

import { defineConfig } from "vite";         // helper that gives editor autocomplete for settings
import react from "@vitejs/plugin-react";     // lets Vite understand React and JSX
import tailwindcss from "@tailwindcss/vite"; // lets Vite understand Tailwind classes

export default defineConfig({
  plugins: [react(), tailwindcss()],         // turn both plugins on
});