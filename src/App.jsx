
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import Login from "./pages/Login";
import Registro from "./pages/Registro";
import SubirCV from "./pages/SubirCV";
import Progreso from "./pages/Progreso";
import Aprobar from "./pages/Aprobar";
import InfoPage from "./pages/InfoPage";
import Preparacion from "./pages/Preparacion";
import Historial from "./pages/Historial";
import MisDatos from "./pages/MisDatos";
import Administracion from "./pages/Administracion";
import Biblioteca from "./pages/Biblioteca";
import Revision from "./pages/Revision";
import Ofertas from "./pages/Ofertas";

import RutaProtegida from "./components/RutaProtegida";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/login" replace />} />
        <Route path="/login" element={<Login />} />
        <Route path="/registro" element={<Registro />} />
        <Route path="/recuperar" element={<InfoPage topic="recuperar" />} />
        <Route path="/privacidad" element={<InfoPage topic="privacidad" />} />
        <Route path="/terminos" element={<InfoPage topic="terminos" />} />

        <Route
          path="/subir-cv"
          element={
            <RutaProtegida>
              <SubirCV />
            </RutaProtegida>
          }
        />

        <Route
          path="/progreso"
          element={
            <RutaProtegida>
              <Progreso />
            </RutaProtegida>
          }
        />

        <Route
          path="/aprobar"
          element={
            <RutaProtegida>
              <Aprobar />
            </RutaProtegida>
          }
        />

        <Route
          path="/preparacion"
          element={
            <RutaProtegida>
              <Preparacion />
            </RutaProtegida>
          }
        />
        <Route path="/historial" element={<RutaProtegida><Historial /></RutaProtegida>} />
        <Route path="/mis-datos" element={<RutaProtegida><MisDatos /></RutaProtegida>} />

        <Route path="/admin" element={<RutaProtegida><Administracion /></RutaProtegida>} />
        <Route path="/admin/catalogo" element={<Navigate to="/admin?seccion=catalogo" replace />} />

        <Route
          path="/biblioteca"
          element={
            <RutaProtegida>
              <Biblioteca />
            </RutaProtegida>
          }
        />

        <Route
          path="/adaptaciones/:adaptacionId/revision"
          element={
            <RutaProtegida>
              <Revision />
            </RutaProtegida>
          }
        />

        <Route path="/ofertas" element={<RutaProtegida><Ofertas /></RutaProtegida>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
