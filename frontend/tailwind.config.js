/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17231f",
        pine: "#165c4b",
        mint: "#dff3ea",
        cream: "#f6f7f2",
        amber: "#c66a22",
      },
      boxShadow: {
        panel: "0 18px 50px rgba(26, 48, 40, .08)",
      },
      fontFamily: {
        sans: ["Inter", "PingFang SC", "Microsoft YaHei", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
