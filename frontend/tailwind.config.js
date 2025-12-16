// tailwind.config.js

module.exports = {
  content: [
    "./src/**/*.{js,jsx,ts,tsx,html}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          light: "#8ed1fc",    // Light blue
          DEFAULT: "#0693e3", // Medium blue
          dark: "#0572b4",    // Dark blue
        },
        white: "#ffffff",
        black: "#000000",
        // grey
        dark: "#1a202c",
      },
    },
  },
  plugins: [],
};
