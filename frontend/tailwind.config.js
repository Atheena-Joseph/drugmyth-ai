/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#F8F7F4",
        navy: {
          900: "#0F2438",
          800: "#17344E",
          700: "#244A6B",
        },
        teal: {
          700: "#0F766E",
          600: "#0D9488",
          100: "#CCFBF1",
        },
      },
      fontFamily: {
        sans: [
          "Noto Sans",
          "Noto Sans Malayalam",
          "system-ui",
          "-apple-system",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};
