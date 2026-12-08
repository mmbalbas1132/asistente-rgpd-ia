"""Turnos entre usuarios: quién usa el re-ranker y quién revisa un documento.

El cross-encoder ocupa toda la CPU, así que atiende las reordenaciones de una en una. Un acta o un
contrato piden muchas a la vez; si se atendieran por orden de llegada, quien hace una pregunta
esperaría a que acabase el documento entero.

- TURNO_RERANKER: las preguntas pasan delante de los documentos. Solo esperan a la reordenación en curso.
- turno_documento(): un solo documento en revisión a la vez; los demás esperan con un aviso.
"""
import threading
from collections import deque
from contextlib import contextmanager


class TurnoConPrioridad:
    """Cerrojo con dos colas: primero los prioritarios y, dentro de cada cola, por orden de llegada.

    Tras max_seguidos turnos prioritarios con alguien esperando en la otra cola, pasa uno de ella: así
    una racha de preguntas no deja parado un documento.
    """

    def __init__(self, max_seguidos=3):
        self._condicion = threading.Condition()
        self._colas = {True: deque(), False: deque()}
        self._ocupado = False
        self._seguidos = 0
        self.max_seguidos = max_seguidos

    def _siguiente(self):
        """Cola a la que le toca (True: prioritaria). Solo se llama con alguien esperando."""
        if self._colas[True] and self._colas[False]:
            return self._seguidos < self.max_seguidos
        return bool(self._colas[True])

    @contextmanager
    def turno(self, prioritario=True):
        ficha = object()
        with self._condicion:
            cola = self._colas[prioritario]
            cola.append(ficha)
            try:
                self._condicion.wait_for(
                    lambda: not self._ocupado and self._siguiente() == prioritario and cola[0] is ficha)
            except BaseException:  # interrumpido mientras esperaba: deja su sitio
                cola.remove(ficha)
                self._condicion.notify_all()
                raise
            cola.popleft()
            self._ocupado = True
            self._seguidos = self._seguidos + 1 if prioritario and self._colas[False] else 0
        try:
            yield
        finally:
            with self._condicion:
                self._ocupado = False
                self._condicion.notify_all()


TURNO_RERANKER = TurnoConPrioridad()
CERROJO_DOCUMENTO = threading.Lock()


@contextmanager
def turno_documento(al_esperar, cada=1.0):
    """Espera a que no haya otro documento en revisión y reserva el turno.

    Mientras espera llama a al_esperar() cada `cada` segundos. En la app, esa llamada pinta el aviso y
    además permite a Streamlit cortar la espera si el usuario se ha ido, en lugar de gastar en una
    revisión que ya nadie verá.
    """
    while not CERROJO_DOCUMENTO.acquire(timeout=cada):
        al_esperar()
    try:
        yield
    finally:
        CERROJO_DOCUMENTO.release()
