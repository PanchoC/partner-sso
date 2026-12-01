// Configuración de Tailwind con la línea gráfica de Grupo Partner Latam.
// Recompile el CSS cada vez que cambie las clases de las plantillas (ver README).
/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['../templates/**/*.html', '../apps/**/*.py'],
  theme: {
    extend: {
      colors: {
        azul: { DEFAULT: '#009FE3', osc: '#0077B0', claro: '#E6F5FC' },
        gris: { DEFAULT: '#9D9D9C', osc: '#5B5B5A' },
        tinta: { DEFAULT: '#0E1A24', 2: '#16283A' },
      },
      fontFamily: { sans: ['Archivo', 'Helvetica', 'Arial', 'sans-serif'] },
    },
  },
  plugins: [],
};
