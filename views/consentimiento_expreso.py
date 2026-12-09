import pandas as pd
import streamlit as st

import privacidad
import seguridad as seg
from core import page_header

seg.requiere("consentimiento_expreso")
u = seg.usuario()
page_header("Consentimiento expreso", "Consulta el documento y registra tu decisión sobre el tratamiento de datos de salud", "✅")

c = seg.consentimiento_vigente(u["id"])
if c:
    st.success(f"Consentimiento vigente · versión {c['version']} · aceptado el {pd.Timestamp(c['fecha']):%d/%m/%Y %H:%M}")
else:
    st.warning("No hay consentimiento vigente.")

privacidad.consentimiento_texto()
privacidad.enlace_aviso_completo("lnk_consent_page")
privacidad._docx_boton("Vida_Plena_Consentimiento_Expreso_v1.2.docx", "⬇️ Descargar el formato (Word)", "dl_consent")

st.markdown("#### Tu decisión")
AUTORIZO = "Autorizo expresamente el tratamiento de los datos de salud necesarios para los servicios de cuidado habilitados"
NO_AUTORIZO = "No autorizo el tratamiento indicado"
with st.form("consent_expreso"):
    decision = st.radio("Selecciona una opción", [AUTORIZO, NO_AUTORIZO], index=None)
    decl = st.checkbox("Declaro que se me ha puesto a disposición el aviso integral y conozco los datos, finalidades, "
                       "destinatarios y mecanismos para ejercer mis derechos. *")
    f1, f2 = st.columns(2)
    titular = f1.text_input("Nombre de la persona titular *")
    repre = f2.text_input("Representante legal, si procede")
    doc = f1.text_input("Documento que acredita representación", disabled=False)
    f2.text_input("Fecha", value=f"{pd.Timestamp.now():%d/%m/%Y}", disabled=True)
    st.caption(f"Versión del aviso: {seg.VERSION_AVISO}. Tu sesión autenticada y esta confirmación quedan registradas en la bitácora.")
    ok = st.form_submit_button("Registrar mi decisión", type="primary")

if ok:
    if decision is None:
        st.warning("Selecciona si autorizas o no autorizas.")
    elif not decl:
        st.warning("Marca la declaración de que conoces el aviso integral.")
    elif len(titular.strip()) < 5:
        st.warning("Escribe el nombre completo de la persona titular.")
    elif decision == AUTORIZO:
        prev = bool(c["finalidad_secundaria"]) if c else False
        seg.registrar_consentimiento(u["id"], True, prev, True)
        seg.auditar("CONSENTIMIENTO_EXPRESO", "consentimientos", u["id"],
                    f"version={seg.VERSION_AVISO}; titular={titular.strip()[:60]}; representante={repre.strip()[:60]}; "
                    f"documento={doc.strip()[:40]}")
        st.success("Tu consentimiento quedó registrado. Puedes revocarlo en cualquier momento desde Mis derechos.")
        st.rerun()
    else:
        st.session_state["_confirmar_no"] = True

if st.session_state.get("_confirmar_no"):
    st.error("Si no autorizas el tratamiento, se revocará tu consentimiento y se cerrará tu sesión: no se tratarán "
             "tus datos de salud y no podrás usar el sistema hasta autorizar de nuevo.")
    b1, b2 = st.columns(2)
    if b1.button("Confirmar: no autorizo y cerrar sesión", type="primary"):
        seg.auditar("CONSENTIMIENTO_RECHAZADO", "consentimientos", u["id"], f"version={seg.VERSION_AVISO}")
        seg.revocar_consentimiento(u["id"])
        st.session_state.pop("_confirmar_no", None)
        seg.cerrar_sesion(motivo="LOGOUT")
        st.rerun()
    if b2.button("Cancelar"):
        st.session_state.pop("_confirmar_no", None)
        st.rerun()
