/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: { extend: { colors: { ink: "#080b10", panel: "#10161d", panel2: "#151d26", line: "#26323f", lime: "#c4f36b", cyan: "#8be8df" }, boxShadow: { glass: "0 20px 80px rgba(0,0,0,.22)" } } },
  plugins: [],
};
