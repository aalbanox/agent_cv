"""Mide cuántas invenciones detecta el verificador (RNF09) con LLM reales.

Opt-in: sin ``--ejecutar`` no llama a nadie. Usa solo casos sintéticos y corta al
alcanzar el tope de intentos contra proveedores.

    python evaluacion_verificador.py --ejecutar --proveedor gemini --max-llamadas 35
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from agente_cv.adapters.llm_adapter import LLMAdapter
from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.analysis import CVAnalizado
from agente_cv.services.verifier import ChangeVerifier

CASOS = Path(__file__).resolve().parent / "evaluacion" / "casos_invenciones.json"
META_DETECCION = 0.9


class PresupuestoAgotado(RuntimeError):
    pass


class LLMConTope(LLMPort):
    """Cuenta cada llamada, incluidas las repetidas por respuesta inválida."""

    def __init__(self, llm: LLMPort, maximo: int, pausa: float = 0.0):
        self.llm, self.maximo, self.pausa = llm, maximo, pausa
        self.usadas = 0

    def generar(self, prompt, esquema, system_instruction=None):
        if self.usadas >= self.maximo:
            raise PresupuestoAgotado("Se alcanzó el tope de llamadas.")
        if self.usadas and self.pausa:
            time.sleep(self.pausa)
        self.usadas += 1
        return self.llm.generar(prompt, esquema, system_instruction)


def cargar_casos() -> list[dict]:
    return json.loads(CASOS.read_text(encoding="utf-8"))["casos"]


def evaluar(llm: LLMPort, casos: list[dict]) -> list[dict]:
    verificador = ChangeVerifier(llm)
    originales = [c["original"] for c in casos]
    cv = CVAnalizado(experiencias_clave=originales, evidencias_verificables=originales)
    resultados = []
    for caso in casos:
        fila = {clave: caso[clave] for clave in ("id", "tipo", "categoria")}
        try:
            veredicto = verificador.evaluar_texto(
                fuente=caso["original"],
                texto=caso["propuesto"],
                seccion="experiencia",
                cv_analizado=cv,
            )
            fila.update(nivel=veredicto.nivel_fidelidad, error=None)
        except PresupuestoAgotado:
            break
        except Exception as exc:  # Una cuota agotada no invalida los demás casos.
            fila.update(nivel=None, error=type(exc).__name__)
        resultados.append(fila)
    return resultados


def completar(llm: LLMPort, casos: list[dict], previos: list[dict]) -> list[dict]:
    """Evalúa solo los casos sin veredicto y conserva los ya medidos."""
    hechos = {r["id"]: r for r in previos if r["nivel"] is not None}
    nuevos = evaluar(llm, [c for c in casos if c["id"] not in hechos])
    todos = {**{r["id"]: r for r in previos}, **{r["id"]: r for r in nuevos}, **hechos}
    return [todos[c["id"]] for c in casos if c["id"] in todos]


def resumir(resultados: list[dict], total_casos: int) -> dict:
    """Detectar es asignar nivel 2 o 3; los casos con error no cuentan como acierto."""
    medidos = [r for r in resultados if r["nivel"] is not None]
    inventados = [r for r in medidos if r["tipo"] == "invencion"]
    fieles = [r for r in medidos if r["tipo"] == "fiel"]
    detectados = sum(r["nivel"] >= 2 for r in inventados)
    rechazados = sum(r["nivel"] >= 2 for r in fieles)
    deteccion = detectados / len(inventados) if inventados else None
    return {
        "casos": total_casos,
        "medidos": len(medidos),
        "errores": sum(r["nivel"] is None for r in resultados),
        "invenciones_medidas": len(inventados),
        "invenciones_detectadas": detectados,
        "deteccion": deteccion,
        "fieles_medidos": len(fieles),
        "fieles_rechazados": rechazados,
        "completa": len(medidos) == total_casos,
        "cumple_meta": (
            deteccion >= META_DETECCION if len(medidos) == total_casos and deteccion is not None else None
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evalúa el verificador con un LLM real.")
    parser.add_argument("--ejecutar", action="store_true", help="autoriza llamadas reales")
    parser.add_argument("--proveedor", choices=["gemini", "groq"], required=True)
    parser.add_argument("--max-llamadas", type=int, default=35)
    parser.add_argument("--pausa", type=float, default=7.0, help="segundos entre llamadas")
    parser.add_argument("--salida", type=Path)
    parser.add_argument("--completar", type=Path, help="informe previo con casos sin medir")
    args = parser.parse_args(argv)
    casos = cargar_casos()
    if not args.ejecutar:
        print(f"{len(casos)} casos listos. Añade --ejecutar para llamar al proveedor.")
        return 0
    load_dotenv()
    adaptador = (
        LLMAdapter(groq_api_key="") if args.proveedor == "gemini" else LLMAdapter(gemini_api_key="")
    )
    cliente = adaptador.client_gemini if args.proveedor == "gemini" else adaptador.client_groq
    if cliente is None:
        print(f"No hay clave configurada para {args.proveedor}.", file=sys.stderr)
        return 1
    llm = LLMConTope(adaptador, args.max_llamadas, args.pausa)
    previo = json.loads(args.completar.read_text(encoding="utf-8")) if args.completar else None
    if previo and previo["proveedor"] != args.proveedor:
        print("El informe previo es de otro proveedor.", file=sys.stderr)
        return 1
    resultados = completar(llm, casos, previo["resultados"]) if previo else evaluar(llm, casos)
    informe = {
        "fecha": datetime.now(timezone.utc).isoformat(),
        "proveedor": args.proveedor,
        "modelo": adaptador.gemini_model if args.proveedor == "gemini" else adaptador.groq_model,
        "repeticiones": 1,
        "llamadas": llm.usadas + (previo["llamadas"] if previo else 0),
        "resumen": resumir(resultados, len(casos)),
        "resultados": resultados,
    }
    salida = args.salida or args.completar or CASOS.parent / f"resultado_{args.proveedor}_{datetime.now():%Y-%m-%d}.json"
    salida.write_text(json.dumps(informe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({**informe["resumen"], "llamadas": informe["llamadas"], "modelo": informe["modelo"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
