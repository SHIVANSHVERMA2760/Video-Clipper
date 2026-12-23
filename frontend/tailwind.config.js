/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        dark: {
          950: '#111315',
          900: '#16191d',
          850: '#1c2026',
          800: '#232830',
          700: '#2e343e',
          600: '#3f4754',
        },
        brand: {
          400: '#7aa2d4',
          500: '#4b7ec2',
          600: '#3b6aa8',
        },
        accent: {
          red: '#c95a5a',
          yellow: '#c49a47',
          green: '#4d9a73',
          cyan: '#5c95a8',
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
