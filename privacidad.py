"""Texto del Aviso de Privacidad Integral y pantalla de consentimiento.

AVISO: es una PLANTILLA para un proyecto académico con datos sintéticos. Antes de operar con personas reales
debe revisarlo un profesional del derecho y completarse (responsable, domicilio, contacto, transferencias).
"""
import streamlit as st

import aviso_textos as AV
import seguridad as seg
from seguridad import VERSION_AVISO

RESPONSABLE = "VidaPlena CDMX"
DOMICILIO = "UNRC Santo Tomás"
CONTACTO = "privacidad@vidaplena.com.mx"

DATOS = {
    "Identificación y contacto": "nombre, edad, sexo, teléfono, alcaldía y ubicación aproximada del domicilio.",
    "Datos personales sensibles (salud)": "condición de salud, nivel de dependencia, presión arterial, glucosa, "
                                           "estado de ánimo, actividad física y agenda de medicamentos.",
    "Datos de cuidadores": "nombre, teléfono, especialidad, experiencia, calificación, tarifa y disponibilidad.",
    "Datos de uso de la cuenta": "usuario, rol, fechas de acceso y bitácora de acciones realizadas.",
}
FINALIDADES_PRIMARIAS = [
    "Registrar a la persona adulta mayor y administrar su programa de cuidados.",
    "Recibir, asignar y dar seguimiento a solicitudes de cuidado (matching con cuidadores).",
    "Monitorear signos vitales y generar alertas para su familia o cuidador.",
    "Garantizar la seguridad del sistema, la integridad de la información y atender derechos ARCO.",
]
FINALIDADES_SECUNDARIAS = [
    "Elaborar estadísticas y análisis agregados y anonimizados para el Observatorio de Datos y mejora del servicio.",
]
DERECHOS = ["Acceso", "Rectificación", "Cancelación", "Oposición"]
MEDIDAS = [
    "Confidencialidad: acceso con usuario y contraseña, permisos por rol, mínimo privilegio y cifrado de teléfonos.",
    "Integridad: validaciones, restricciones en la base de datos y bitácora con encadenamiento criptográfico.",
    "Disponibilidad: reintentos de conexión, monitoreo del estado del sistema y respaldos periódicos.",
]


def _render(bloques, saltar_titulo=True):
    """Dibuja los bloques (t=título, h=encabezado, p=párrafo) en un solo elemento de Streamlit."""
    partes = []
    for k, t in bloques:
        if k == "t":
            if not saltar_titulo:
                partes.append(f"## {t}")
        elif k == "h":
            partes.append(f"##### {t}")
        else:
            partes.append(t)
    st.markdown("\n\n".join(partes))


def _docx_boton(archivo, etiqueta, key):
    import os
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", archivo)
    if os.path.exists(ruta):
        with open(ruta, "rb") as f:
            st.download_button(etiqueta, f.read(), file_name=archivo, key=key,
                               mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@st.dialog("Aviso de privacidad integral", width="large")
def _dialogo_integral():
    st.caption(f"Versión {VERSION_AVISO}")
    aviso_integral(con_titulo=False)
    _docx_boton("Vida_Plena_Aviso_Integral_v1.2.docx", "⬇️ Descargar aviso integral (Word)", "dl_integral_dlg")


def enlace_aviso_completo(key: str):
    """Hipervínculo (botón con aspecto de enlace) que abre el aviso integral sin salir de la pantalla ni perder la sesión."""
    st.markdown(f"""<style>.st-key-{key} button {{padding:0 !important; min-height:0 !important; color:#1F4FA3 !important;
        text-decoration:underline !important; font-weight:500 !important; background:transparent !important;}}
        .st-key-{key} button:hover {{color:#0B2A6B !important;}}</style>""", unsafe_allow_html=True)
    if st.button("Para más detalles consulta el aviso de privacidad completo aquí", key=key, type="tertiary"):
        _dialogo_integral()


def aviso_simplificado(key: str = "av"):
    """Aviso breve v1.2 (texto del portal) con enlace al aviso integral."""
    st.markdown(f"**Aviso de privacidad** · versión `{VERSION_AVISO}`")
    _render(AV.BREVE)
    enlace_aviso_completo(f"lnk_{key}")


def aviso_integral(con_titulo=True):
    if con_titulo:
        st.markdown(f"## Aviso de privacidad integral\n*Versión {VERSION_AVISO}*")
    _render(AV.INTEGRAL)


def consentimiento_texto():
    """Texto del consentimiento expreso (solo lectura): sin las líneas de firma, que se capturan en formulario."""
    for k, t in AV.CONSENTIMIENTO:
        if k == "t":
            continue
        if k == "h":
            st.markdown(f"##### {t}")
        elif "____" in t:
            if t.startswith(("Nombre o razón social", "Domicilio y contacto", "Versión y enlace")):
                st.markdown(f"- {t.split(':')[0]}: *pendiente de definir*")
        elif t.startswith("[  ]"):
            st.markdown(f"- {t[4:].strip()}")
        else:
            st.markdown(t)


def pantalla_consentimiento(u: dict):
    """Compuerta: el usuario no accede a datos mientras no acepte la versión vigente del aviso."""
    st.markdown("## Antes de continuar: tu privacidad")
    aviso_simplificado("gate")
    with st.expander("Leer el consentimiento expreso para datos sensibles"):
        consentimiento_texto()
    with st.form("consent"):
        c1 = st.checkbox("He leído el aviso de privacidad y **consiento expresamente** el tratamiento de mis datos "
                         "personales sensibles (salud) para las finalidades necesarias del servicio. *(Obligatorio)*")
        c2 = st.checkbox("Acepto el uso de mis datos **anonimizados** para estadísticas y mejora del servicio. *(Opcional)*")
        c3 = st.checkbox("Me comprometo a mantener la **confidencialidad** de la información de salud a la que "
                         "tenga acceso. *(Obligatorio para familiares y cuidadores)*")
        ok = st.form_submit_button("Aceptar y continuar", type="primary")
    if ok:
        if not (c1 and c3):
            st.error("Para usar el sistema debes dar tu consentimiento y el compromiso de confidencialidad. "
                     "Si no lo aceptas, puedes cerrar sesión; no se tratarán tus datos.")
        else:
            seg.registrar_consentimiento(u["id"], True, c2, c3)
            st.rerun()
    if st.button("No acepto — cerrar sesión"):
        seg.cerrar_sesion()
        st.rerun()
