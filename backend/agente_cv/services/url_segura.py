"""Lectura de ofertas por enlace sin permitir acceso a destinos internos (RN20).

Se resuelve el nombre, se exige que todas sus direcciones sean públicas y se
conecta a la dirección ya validada, para que un segundo DNS no cambie el destino.
No se ejecuta contenido activo ni se siguen más de tres redirecciones.
"""
import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

MAX_BYTES = 1_000_000
MAX_REDIRECCIONES = 3
TIEMPO_TOTAL = 10.0
MIN_TEXTO = 80
MAX_TEXTO = 100_000
TIPOS = ("text/html", "text/plain")


class EnlaceNoLegible(ValueError):
    """El enlace no se puede o no se debe leer. El detalle no se muestra."""


def resolver_dns(host: str, puerto: int) -> list[str]:
    return [info[4][0] for info in socket.getaddrinfo(host, puerto, type=socket.SOCK_STREAM)]


def es_publica(direccion: str) -> bool:
    try:
        ip = ipaddress.ip_address(direccion)
    except ValueError:
        return False
    # En IPv6 solo se admite unidifusión global; así quedan fuera las direcciones
    # locales, de sitio, mapeadas, de traducción y los rangos especiales.
    if ip.version == 6 and (
        ip not in ipaddress.ip_network("2000::/3") or ip.sixtofour or ip.teredo
    ):
        return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def validar_url(url: str) -> tuple[str, str, int, str]:
    """Devuelve esquema, host, puerto y ruta, o rechaza la dirección."""
    if len(url) > 2000 or any(ord(c) <= 32 for c in url):
        raise EnlaceNoLegible("formato")
    try:
        partes = urlsplit(url)
        puerto = partes.port
    except ValueError:
        raise EnlaceNoLegible("formato") from None
    esquema = partes.scheme.lower()
    if esquema not in ("http", "https"):
        raise EnlaceNoLegible("esquema")
    if partes.username is not None or partes.password is not None or "\\" in partes.netloc:
        raise EnlaceNoLegible("credenciales")
    host = partes.hostname
    if not host:
        raise EnlaceNoLegible("host")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        raise EnlaceNoLegible("host") from None
    puerto = puerto if puerto is not None else (443 if esquema == "https" else 80)
    if puerto not in (80, 443):
        raise EnlaceNoLegible("puerto")
    ruta = partes.path or "/"
    if partes.query:
        ruta += "?" + partes.query
    try:
        ruta.encode("ascii")
    except UnicodeError:
        raise EnlaceNoLegible("ruta") from None
    return esquema, host, puerto, ruta


class _Conexion(http.client.HTTPConnection):
    def __init__(self, ip: str, host: str, puerto: int, tls: bool, espera: float):
        super().__init__(host, puerto, timeout=espera)
        self.ip, self.tls = ip, tls
        # La cabecera Host omite el puerto propio del esquema.
        self.default_port = 443 if tls else 80

    def connect(self):
        self.sock = socket.create_connection((self.ip, self.port), self.timeout)
        if self.tls:
            self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=self.host)


def abrir(ip: str, esquema: str, host: str, puerto: int, ruta: str, limite: float):
    """Una petición GET a la IP validada. Devuelve (estado, cabeceras, leer, cerrar)."""
    espera = max(0.1, limite - time.monotonic())
    conexion = _Conexion(ip, host, puerto, esquema == "https", espera)

    enchufe: list[socket.socket] = []

    def cortar():
        for abierto in enchufe or [conexion.sock]:
            if abierto is not None:
                try:
                    abierto.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    # Un servidor que gotea bytes no debe superar el tiempo total.
    vigia = threading.Timer(espera, cortar)
    vigia.daemon = True
    vigia.start()

    def cerrar():
        vigia.cancel()
        conexion.close()

    try:
        conexion.request("GET", ruta, headers={
            "User-Agent": "AgenteCV/1.0", "Accept": "text/html,text/plain",
            "Accept-Encoding": "identity", "Connection": "close",
        })
        enchufe.append(conexion.sock)
        respuesta = conexion.getresponse()
    except BaseException:
        cerrar()
        raise
    cabeceras = {k.lower(): v for k, v in respuesta.getheaders()}
    return respuesta.status, cabeceras, respuesta.read1, cerrar


class _Texto(HTMLParser):
    IGNORAR = {"script", "style", "noscript", "template", "svg", "head", "iframe", "object"}
    BLOQUES = {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "section", "article", "ul", "ol"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self.titulo: list[str] = []
        self.ocultos = 0
        self.en_titulo = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.en_titulo = True
        elif tag == "body":
            self.ocultos = 0
        elif tag in self.IGNORAR:
            self.ocultos += 1
        elif tag in self.BLOQUES:
            self.partes.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self.en_titulo = False
        elif tag in self.IGNORAR:
            self.ocultos = max(0, self.ocultos - 1)
        elif tag in self.BLOQUES:
            self.partes.append("\n")

    def handle_data(self, data):
        if self.en_titulo:
            self.titulo.append(data)
        elif not self.ocultos:
            self.partes.append(data)


def _limpiar(texto: str) -> str:
    lineas = (re.sub(r"[ \t\xa0]+", " ", linea).strip() for linea in texto.splitlines())
    return "\n".join(linea for linea in lineas if linea)


def extraer(cuerpo: str, tipo: str) -> tuple[str, str]:
    """Devuelve (título, texto visible)."""
    if tipo == "text/plain":
        return "", _limpiar(cuerpo)
    lector = _Texto()
    lector.feed(cuerpo)
    lector.close()
    return " ".join("".join(lector.titulo).split()), _limpiar("".join(lector.partes))


def leer_oferta(url: str, *, resolver=resolver_dns, transporte=abrir) -> tuple[str, str]:
    """Descarga una oferta pública y devuelve (título, texto)."""
    limite = time.monotonic() + TIEMPO_TOTAL
    for _ in range(MAX_REDIRECCIONES + 1):
        esquema, host, puerto, ruta = validar_url(url)
        try:
            direcciones = resolver(host, puerto)
            if not direcciones or not all(es_publica(d) for d in direcciones):
                raise EnlaceNoLegible("destino")
            estado, cabeceras, leer, cerrar = transporte(
                direcciones[0], esquema, host, puerto, ruta, limite
            )
            try:
                if estado in (301, 302, 303, 307, 308):
                    destino = cabeceras.get("location")
                    if not destino:
                        raise EnlaceNoLegible("redireccion")
                    url = urljoin(url, destino)
                    continue
                if estado != 200:
                    raise EnlaceNoLegible("estado")
                tipo, _, parametros = cabeceras.get("content-type", "").partition(";")
                tipo = tipo.strip().lower()
                if tipo not in TIPOS:
                    raise EnlaceNoLegible("tipo")
                if cabeceras.get("content-encoding", "identity").lower() != "identity":
                    raise EnlaceNoLegible("codificacion")
                datos = bytearray()
                while bloque := leer(65536):
                    datos += bloque
                    if len(datos) > MAX_BYTES or time.monotonic() > limite:
                        raise EnlaceNoLegible("limite")
            finally:
                cerrar()
        except EnlaceNoLegible:
            raise
        except (OSError, http.client.HTTPException, ValueError):
            raise EnlaceNoLegible("conexion") from None
        if time.monotonic() > limite:
            raise EnlaceNoLegible("limite")
        juego = re.search(r"charset=\"?([\w-]+)", parametros, re.I)
        try:
            cuerpo = datos.decode(juego.group(1) if juego else "utf-8", errors="replace")
        except LookupError:
            cuerpo = datos.decode("utf-8", errors="replace")
        titulo, texto = extraer(cuerpo, tipo)
        if len(texto) < MIN_TEXTO:
            raise EnlaceNoLegible("sin_texto")
        return titulo, texto[:MAX_TEXTO]
    raise EnlaceNoLegible("redirecciones")
