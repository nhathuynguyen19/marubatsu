/** Tailwind config gộp cho frontend Marubatsu (thay cho Play CDN).
 * Gộp cả 2 họ config đang có trong các trang: brand (Học) + maru (Tra cứu),
 * fontFamily đủ cả mincho + shippori. darkMode 'class' như cũ.
 * Build: ./tailwindcss -c tailwind.config.js -i input.css -o ../frontend/assets/app.css --minify
 * File config + input nằm ngoài thư mục sync (tools/) nên không bị đẩy lên laptop.
 */
/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: [
    '/home/hatch/workspace/marubatsu/frontend/*.html',
    '/home/hatch/workspace/marubatsu/frontend/assets/*.js',
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: '#2F4B7C',
          dark: '#243A61',
          light: '#4A6FA5',
          bright: '#7FA3D8',
          soft: '#E8EDF5',
          softdark: '#26344D',
        },
        maru: '#2F4B7C',
        maruLight: '#E3E9F2',
      },
      fontFamily: {
        sans: ['"Be Vietnam Pro"', '"Noto Sans JP"', 'sans-serif'],
        jp: ['"Klee One"', '"Noto Sans JP"', '"Be Vietnam Pro"', 'sans-serif'],
        fraunces: ['Fraunces', 'serif'],
        mincho: ['"Shippori Mincho B1"', 'serif'],
        shippori: ['"Shippori Mincho B1"', 'serif'],
      },
    },
  },
  plugins: [],
};
