"""T08: perfil maestro privado. No llama a LLM ni acepta identidad del cliente."""
import json
from cryptography.fernet import Fernet
from agente_cv.adapters.parser import InvalidCV, MAX_BYTES
from agente_cv.db.models import CV
from agente_cv.ports.documents import ParserPort
from agente_cv.ports.masker import MaskerPort
from agente_cv.ports.repository import RepositoryPort
from agente_cv.schemas.analysis import CVAnalisisInput


class MasterCVService:
    def __init__(self, repo: RepositoryPort, parser: ParserPort, masker: MaskerPort | None = None,
                 cipher: Fernet | None = None):
        self.repo, self.parser, self.masker, self.cipher = repo, parser, masker, cipher

    def create(self, archivo: bytes, nombre: str) -> CV:
        if len(archivo) > MAX_BYTES:
            raise InvalidCV('El CV no puede superar 5 MB.')
        parsed = self.parser.parse(archivo, nombre)
        if not parsed.nombre_archivo or len(parsed.nombre_archivo) > 255:
            raise InvalidCV('Nombre de archivo inválido.')
        if self.masker is None or self.cipher is None:
            raise RuntimeError('Servicios de privacidad no configurados.')
        masked = self.masker.mask(parsed.texto)
        if not masked.texto_enmascarado.strip() or not isinstance(masked.mapa, dict):
            raise RuntimeError('El enmascarador devolvió datos inválidos.')
        if any(not isinstance(k, str) or not isinstance(v, str) or not k for k, v in masked.mapa.items()):
            raise RuntimeError('Mapa de enmascarado inválido.')
        if self.masker.restore(masked.texto_enmascarado, masked.mapa) != parsed.texto:
            raise RuntimeError('El enmascarado no es reversible.')
        return self.repo.add(
            CV(
                nombre_archivo=parsed.nombre_archivo,
                archivo=self.cipher.encrypt(archivo),
                texto_enmascarado=masked.texto_enmascarado,
                secciones_detectadas=list(parsed.secciones_detectadas),
                mapa_enmascarado_cifrado=self.cipher.encrypt(
                    json.dumps(masked.mapa, ensure_ascii=False).encode("utf-8")
                ),
            )
        )

    def list(self) -> list[CV]:
        return self.repo.list(CV)

    def get(self, cv_id: str) -> CV:
        cv = self.repo.get(CV, cv_id)
        if cv is None:
            raise LookupError('CV no encontrado.')
        return cv

    def delete(self, cv_id: str) -> None:
        if not self.repo.delete(CV, cv_id):
            raise LookupError('CV no encontrado.')

    def analysis_input(self, cv_id: str) -> CVAnalisisInput:
        cv = self.get(cv_id)
        if cv.mapa_enmascarado_cifrado is None:
            raise ValueError('Perfil anterior sin garantía de enmascarado; vuelve a cargarlo.')
        return CVAnalisisInput(texto_enmascarado=cv.texto_enmascarado,
                               secciones_detectadas=cv.secciones_detectadas)
    def get_masked_data(self, cv_id: str) -> tuple[str, dict[str, str]]:
        """Obtiene el texto enmascarado y su mapa descifrado para uso interno."""
        cv = self.get(cv_id)

        if (
            self.cipher is None
            or cv.mapa_enmascarado_cifrado is None
        ):
            raise RuntimeError(
                "No se puede recuperar el mapa de privacidad de forma segura."
            )

        mapa = json.loads(
            self.cipher.decrypt(cv.mapa_enmascarado_cifrado).decode("utf-8")
        )

        if not isinstance(mapa, dict):
            raise ValueError("El mapa de enmascaramiento no es válido.")

        return cv.texto_enmascarado, mapa

    def restore_for_export(self, cv_id: str, texto: str) -> str:
        cv = self.get(cv_id)
        if self.masker is None or self.cipher is None or cv.mapa_enmascarado_cifrado is None:
            raise RuntimeError('No se puede restaurar el perfil de forma segura.')
        mapa = json.loads(self.cipher.decrypt(cv.mapa_enmascarado_cifrado))
        return self.masker.restore(texto, mapa)
