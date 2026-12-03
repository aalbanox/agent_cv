import { useEffect, useState } from 'react';

export default function ServerWaitNotice() {
  const [showNotice, setShowNotice] = useState(false);

  useEffect(() => {
    const timeout = window.setTimeout(() => setShowNotice(true), 3000);
    return () => window.clearTimeout(timeout);
  }, []);

  return (
    <p className="server-wait-notice" role="status" hidden={!showNotice}>
      El servidor está tardando en responder. Si estaba inactivo, la primera solicitud puede demorar. Mantén esta página abierta.
    </p>
  );
}
