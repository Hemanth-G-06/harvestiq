/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        portal: {
          green: '#1B9A46',
          greenHover: '#158039',
          mint: '#F4F9F5',
          dark: '#14291D',
          muted: '#64748B',
          border: '#E5E7EB'
        },
        tomato: {
          50: '#fff5f3',
          100: '#ffe6e1',
          500: '#e03e2d',
          600: '#c92d1d',
          700: '#a72215',
          900: '#5c150f'
        },
        leaf: {
          50: '#F4F9F5',
          100: '#dcf2e4',
          500: '#1B9A46',
          600: '#1B9A46',
          700: '#14291D'
        }
      }
    }
  },
  plugins: []
};
