/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        jusoor: {
          deep: '#061316',
          surface: '#0b1f24',
          card: '#0f282e',
          gold: '#eab367',
        },
      },
      fontFamily: {
        sans: ['Tajawal', 'Cairo', 'Segoe UI', 'Noto Sans Arabic', 'Tahoma', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
