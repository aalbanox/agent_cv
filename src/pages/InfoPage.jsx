import { Link } from 'react-router-dom';
import './InfoPage.css';

const CONTENT = {
  recuperar: {
    eyebrow: 'Acceso a cuenta',
    title: 'Recuperación de contraseña',
    body: 'La recuperación automática de contraseña se habilitará junto con el servicio de autenticación en el servidor (CU01). Por ahora, puedes crear una nueva cuenta o iniciar sesión con tus credenciales actuales.',
    backTo: '/login',
    backLabel: 'Volver a iniciar sesión',
  },
  privacidad: {
    eyebrow: 'Protección de datos',
    title: 'Privacidad y manejo del CV',
    body: 'AgenteCV está diseñado para enmascarar datos personales antes de enviar texto a los modelos de lenguaje y no almacenar información sensible en los registros de ejecución.',
    backTo: '/login',
    backLabel: 'Volver al inicio',
  },
  terminos: {
    eyebrow: 'Uso responsable',
    title: 'Términos y fidelidad',
    body: 'Todas las sugerencias generadas preservan la trazabilidad hacia la información real del postulante y deben ser aprobadas individualmente antes de exportar el documento final.',
    backTo: '/login',
    backLabel: 'Volver al inicio',
  },
};

export default function InfoPage({ topic = 'privacidad' }) {
  const info = CONTENT[topic] || CONTENT.privacidad;

  return (
    <div className="info-page">
      <main className="info-card">
        <span className="info-eyebrow">{info.eyebrow}</span>
        <h1>{info.title}</h1>
        <p>{info.body}</p>
        <Link to={info.backTo} className="info-back">
          ← {info.backLabel}
        </Link>
      </main>
    </div>
  );
}
