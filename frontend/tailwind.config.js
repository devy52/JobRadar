/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        ndot: ['"DotGothic16"', '"JetBrains Mono"', "monospace"],
        sans: ['"Space Grotesk"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
      },
      colors: {
        nothing: {
          bg: "#000000",
          surface: "#111111",
          elevated: "#18181B",
          border: "#262626",
          muted: "#8A8A8E",
          red: "#D71921",
        },
      },
    },
  },
  plugins: [],
};
