import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{js,ts,jsx,tsx,mdx}", "./components/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        gateway: {
          ink: "#090b16",
          muted: "#626579",
          line: "#c4c3dd",
          surface: "#ffffff",
          canvas: "#f7f7ff",
          violet: "#4f46e5",
          teal: "#14b8a6",
          blue: "#3b82f6",
          orange: "#f97316"
        }
      },
      boxShadow: {
        gateway: "0 1px 1px rgba(19, 20, 43, 0.02)",
        "gateway-lg": "0 26px 80px rgba(15, 16, 38, 0.24)"
      }
    }
  },
  plugins: []
};

export default config;
