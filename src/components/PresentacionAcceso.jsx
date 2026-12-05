import { Icon } from './Icon';

export default function PresentacionAcceso() {
  return (
    <aside className="login-aside" aria-labelledby="presentacion-acceso">
      <div className="login-aside-inner">
        <h2 id="presentacion-acceso">Tu experiencia.<br /><em>Mejor presentada.</em></h2>
        <p>Adapta tu currículum a una oferta concreta y decide qué cambios aplicar antes de exportar.</p>
        <ul>
          <li><Icon name="shield" />Los datos de contacto reconocidos se ocultan antes del análisis.</li>
          <li><Icon name="history" />Revisa y compara las versiones guardadas.</li>
          <li><Icon name="lock" />Tu CV original permanece intacto.</li>
        </ul>
      </div>
    </aside>
  );
}
