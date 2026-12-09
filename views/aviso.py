import streamlit as st

import privacidad
import seguridad as seg
from core import page_header

seg.requiere("aviso")
page_header("Aviso de privacidad", "Versión breve y aviso integral", "🔐")
privacidad.aviso_simplificado("pagina")
st.divider()
privacidad.aviso_integral()
privacidad._docx_boton("Vida_Plena_Aviso_Integral_v1.2.docx", "⬇️ Descargar aviso integral (Word)", "dl_integral_pag")
