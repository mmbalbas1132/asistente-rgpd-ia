"""Tests de los turnos entre usuarios (cola.py): sin APIs ni modelos."""
import threading
import time

import pytest
from langchain_core.documents import Document

from asistente_rgpd_ia import cola, retrieval
from asistente_rgpd_ia.cola import TurnoConPrioridad, turno_documento


def esperar(condicion):
    limite = time.monotonic() + 5
    while not condicion():
        assert time.monotonic() < limite, "no se cumplió a tiempo"
        time.sleep(0.005)


def orden_de_paso(turno, llegadas):
    """Ocupa el turno, pone a esperar las llegadas (nombre, prioritario) y devuelve en qué orden pasan."""
    pasan, hilos = [], []

    def usuario(nombre, prioritario):
        with turno.turno(prioritario):
            pasan.append(nombre)

    with turno.turno():
        for i, (nombre, prioritario) in enumerate(llegadas, 1):
            hilos.append(threading.Thread(target=usuario, args=(nombre, prioritario), daemon=True))
            hilos[-1].start()
            esperar(lambda n=i: sum(len(c) for c in turno._colas.values()) == n)
        assert pasan == []  # nadie pasa mientras está ocupado
    for hilo in hilos:
        hilo.join(5)
    return pasan


def test_las_preguntas_pasan_delante_y_por_orden_de_llegada():
    llegadas = [("d1", False), ("d2", False), ("p1", True), ("p2", True)]
    assert orden_de_paso(TurnoConPrioridad(), llegadas) == ["p1", "p2", "d1", "d2"]


def test_una_racha_de_preguntas_no_deja_parado_el_documento():
    llegadas = [("d1", False)] + [(f"p{i}", True) for i in range(1, 5)]
    assert orden_de_paso(TurnoConPrioridad(max_seguidos=2), llegadas) == ["p1", "p2", "d1", "p3", "p4"]


def test_un_error_libera_el_turno():
    turno = TurnoConPrioridad()
    with pytest.raises(ValueError), turno.turno():
        raise ValueError
    assert orden_de_paso(turno, [("p1", True)]) == ["p1"]


def test_el_reranker_pide_turno_con_su_prioridad(monkeypatch):
    class TurnoEspia(TurnoConPrioridad):
        pedidos = []

        def turno(self, prioritario=True):
            self.pedidos.append(prioritario)
            return super().turno(prioritario)

    class Modelo:
        def predict(self, pares, **kwargs):
            return [1.0] * len(pares)

    monkeypatch.setattr(retrieval, "TURNO_RERANKER", TurnoEspia())
    for prioritario in (True, False):
        reranker = retrieval.RerankerCrossEncoder(modelo=Modelo(), prioritario=prioritario)
        reranker.compress_documents([Document(page_content="a")], "q")
    assert TurnoEspia.pedidos == [True, False]


def test_los_documentos_ceden_el_paso(monkeypatch):
    from langchain_core.runnables import RunnableLambda

    from asistente_rgpd_ia.audit.graph import crear_grafo

    pedidos = []
    monkeypatch.setattr(retrieval, "crear_retriever", lambda **kw: pedidos.append(kw))
    crear_grafo(revisor=RunnableLambda(str), comprobador=RunnableLambda(str), checklist=[])
    assert pedidos == [{"prioritario": False}]


def test_un_documento_a_la_vez_con_aviso():
    avisado, dentro = threading.Event(), threading.Event()

    def otro_usuario():
        with turno_documento(avisado.set, cada=0.01):
            dentro.set()

    hilo = threading.Thread(target=otro_usuario, daemon=True)
    with turno_documento(lambda: None):
        hilo.start()
        assert avisado.wait(5)
        assert not dentro.is_set()
    assert dentro.wait(5)
    hilo.join(5)
    assert not cola.CERROJO_DOCUMENTO.locked()


def test_si_se_corta_la_espera_no_se_queda_el_turno():
    class UsuarioSeVa(BaseException):  # como las excepciones de control de Streamlit
        pass

    def irse():
        raise UsuarioSeVa

    with turno_documento(lambda: None), pytest.raises(UsuarioSeVa), turno_documento(irse, cada=0.01):
        pass
    assert not cola.CERROJO_DOCUMENTO.locked()
