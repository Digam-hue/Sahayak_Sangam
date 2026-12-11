import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        heading: ['"Manrope"', '"Noto Sans"', '"Noto Sans Telugu"', '"Noto Sans Devanagari"', "sans-serif"],
        sans: ['"Inter"', '"Noto Sans"', '"Noto Sans Telugu"', '"Noto Sans Devanagari"', "system-ui", "sans-serif"],
      },
      colors: {
        paper: "#F7F8F4",
        mint: "#D9EEE5",
        attention: "#FFF1D9",
        urgent: {
          DEFAULT: "#A33327",
          hover: "#8C2A20",
          soft: "#FCEBE7",
        },
        navy: {
          900: "#132F3B",
          800: "#132F3B",
          700: "#1D4252",
        },
        teal: {
          600: "#087F70",
          700: "#06695C",
          50: "#D9EEE5",
        },
      },
    },
  },
  plugins: [],
} satisfies Config;
