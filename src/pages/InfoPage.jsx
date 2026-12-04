import { Link, useLocation } from 'react-router-dom';
import './InfoPage.css';

const CONTENT = {
  recuperar: {
    eyebrow: 'Acceso a cuenta',
    title: 'Recuperación de contraseña',
    body: 'La recuperación de contraseña todavía no está disponible. Contacta a quien te proporcionó el código de invitación si necesitas ayuda para acceder a tu cuenta.',
    backTo: '/login',
    backLabel: 'Volver a iniciar sesión',
  },
  privacidad: {
    eyebrow: 'Protección de datos',
    title: 'Privacidad y manejo del CV',
    body: 'AgenteCV enmascara los datos personales que detecta en el CV antes de enviar su texto al proveedor de IA configurado. La aplicación conserva el CV original cifrado para la revisión y la exportación.',
    backTo: '/login',
    backLabel: 'Volver al inicio',
  },
  terminos: {
    eyebrow: 'Uso responsable',
    title: 'Términos y fidelidad',
    body: 'Revisa cada sugerencia y compárala con el texto de tu CV antes de decidir. En el archivo final solo se aplican los cambios que hayas aprobado.',
    backTo: '/login',
    backLabel: 'Volver al inicio',
  },
};

export default function InfoPage({ topic = 'privacidad' }) {
  const info = CONTENT[topic] || CONTENT.privacidad;
  const { state } = useLocation();
  const desdeApp = topic === 'privacidad' && state?.desdeApp;

  return (
    <div className="info-page">
      <main className="info-card">
        <span className="info-eyebrow">{info.eyebrow}</span>
        <h1>{info.title}</h1>
        <p>{info.body}</p>
        <Link to={desdeApp ? "/subir-cv" : info.backTo} className="info-back">
          ← {desdeApp ? "Volver a AgenteCV" : info.backLabel}
        </Link>
      </main>
    </div>
  );
}
