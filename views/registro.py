import seguridad as _seg
_seg.requiere("registro")
import hashlib
import random
import re
from datetime import datetime

import streamlit as st

from core import (asegurar_esquema, CONDICIONES, ESPECIALIDADES, PRIORIDADES, SERVICIOS_SOL, enlaces_rapidos, insert_row,
                  kpi_row, load, page_header, tabla, with_alcaldia)

asegurar_esquema()
page_header("Registro", "Alta de adultos mayores, cuidadores y nuevas solicitudes de cuidado", "➕")

al = load("alcaldias")
adultos, cuid = load("adultos"), load("cuidadores")
kpi_row([("Personas registradas", f"{len(adultos):,}", "Personas en seguimiento", "blue"),
         ("Personas cuidadoras", f"{len(cuid):,}", f"{int(cuid.disponible.sum())} disponibles", "teal")])
st.write("")


def _tel_ok(t: str) -> bool:
    return len(re.sub(r"\D", "", t)) in (10, 12, 13)


def _ubicar(alc: str):
    z = al[al.nombre == alc].iloc[0]       # sin dirección exacta: se ubica en la alcaldía (zona aproximada)
    return (int(z.id), float(z.lat) + random.uniform(-.02, .02), float(z.lon) + random.uniform(-.02, .02))


def _duplicado(df, nombre, aid) -> bool:
    return bool(((df.nombre.str.lower().str.strip() == nombre.lower().strip()) & (df.alcaldia_id == aid)).any())


t1, t2, t3 = st.tabs(["Adulto mayor", "Cuidador", "Nueva solicitud"])

with t1:
    st.caption("Los datos de salud son datos personales sensibles: registra solo con consentimiento expreso por escrito "
               "de la persona o su representante. El teléfono se guarda cifrado.")
    with st.form("alta_adulto", clear_on_submit=True):
        c1, c2 = st.columns(2)
        nombre = c1.text_input("Nombre completo *", key="nombre_registro_adulto")
        edad = c2.number_input("Edad *", 60, 110, 70)
        generos = {"F": "Mujer", "M": "Hombre", "N": "Prefiero no decirlo"}
        sexo = c1.selectbox("Género", list(generos), format_func=generos.get)
        alc = c2.selectbox("Alcaldía *", al.nombre.sort_values().tolist(), key="alcaldia_registro_adulto")
        tel = c1.text_input("Teléfono (10 dígitos)")
        conds = c2.multiselect("Condiciones de salud (puedes elegir varias)", CONDICIONES,
                               placeholder="Selecciona una o más",
                               help="La primera que elijas se toma como principal: define el tipo de cuidador sugerido.")
        nivel = c1.selectbox("Nivel de dependencia", ["Baja", "Media", "Alta"])
        otra = c2.text_input("Otra condición de salud (opcional)", max_chars=150,
                             placeholder="Escribe aquí si no aparece en la lista")
        cons = st.checkbox("Cuento con el consentimiento expreso por escrito de la persona (o su representante) *")
        pdf = st.file_uploader("Carga el consentimiento firmado (PDF, máx. 5 MB) *", type=["pdf"],
                               help="Se guarda cifrado y solo la coordinación puede consultarlo. Queda registro en la bitácora.")
        if st.form_submit_button("Registrar adulto mayor", type="primary"):
            aid, la, lo = _ubicar(alc)
            if len(nombre.strip()) < 5:
                st.warning("Escribe el nombre completo.")
            elif tel.strip() and not _tel_ok(tel):
                st.warning("El teléfono debe tener 10 dígitos.")
            elif not conds and not otra.strip():
                st.warning("Selecciona al menos una condición de salud o escribe otra.")
            elif "Sin condición crónica" in conds and (len(conds) > 1 or otra.strip()):
                st.warning("«Sin condición crónica» no se puede combinar con otras condiciones.")
            elif not cons:
                st.warning("Es necesario confirmar el consentimiento.")
            elif pdf is None:
                st.warning("Carga el PDF del consentimiento firmado.")
            elif pdf.size > 5 * 1024 * 1024 or not pdf.getvalue().startswith(b"%PDF"):
                st.warning("El archivo debe ser un PDF válido de máximo 5 MB.")
            elif _duplicado(adultos, nombre, aid):
                st.warning("Ya existe una persona con ese nombre en esa alcaldía.")
            else:
                nuevo = insert_row("adultos", nombre=nombre.strip(), edad=int(edad), sexo=sexo, alcaldia_id=aid,
                                   telefono=_seg.cifrar(tel.strip()[:30]),
                                   condicion=(conds[0] if conds else "Otra condición"),
                                   otras_condiciones=("; ".join(conds[1:] + ([f"Otra: {otra.strip()}"] if otra.strip() else [])) or None),
                                   nivel_dependencia=nivel, lat=la, lon=lo)
                raw = pdf.getvalue()
                insert_row("consentimientos_adulto", adulto_id=int(nuevo), archivo=pdf.name[:200],
                           sha256=hashlib.sha256(raw).hexdigest(), tamano=len(raw),
                           contenido=_seg._fernet().encrypt(raw),
                           subido_por=(_seg.usuario() or {}).get("username", ""), fecha=datetime.now())
                st.session_state["_nuevo_adulto"] = (int(nuevo), nombre.strip())
                st.rerun()
    if "_nuevo_adulto" in st.session_state:
        nid, nn = st.session_state["_nuevo_adulto"]
        st.success(f"✅ {nn} fue registrado (ID {nid}). Ya aparece en mapas, observatorio y solicitudes.")

with t2:
    with st.form("alta_cuidador", clear_on_submit=True):
        n1, n2 = st.columns(2)
        nombre_c = n1.text_input("Nombre completo *")
        tel_c = n2.text_input("Teléfono (10 dígitos)")
        alc_c = n1.selectbox("Alcaldía *", al.nombre.sort_values().tolist(), key="alc_c")
        especialidades = n2.multiselect("Especialidades", ESPECIALIDADES, placeholder="Selecciona una o más")
        otra_esp = n2.text_input("Otra especialidad (opcional)", max_chars=150)
        exp = n1.number_input("Años de experiencia", 0, 50, 3)
        tar = n2.number_input("Tarifa por hora (MXN)", 50, 500, 120, 10)
        if st.form_submit_button("Registrar cuidador", type="primary"):
            aid, la, lo = _ubicar(alc_c)
            if len(nombre_c.strip()) < 5:
                st.warning("Escribe el nombre completo.")
            elif tel_c.strip() and not _tel_ok(tel_c):
                st.warning("El teléfono debe tener 10 dígitos.")
            elif not especialidades and not otra_esp.strip():
                st.warning("Selecciona al menos una especialidad o escribe otra.")
            elif ";" in otra_esp:
                st.warning("Escribe una sola especialidad adicional, sin punto y coma.")
            elif _duplicado(cuid, nombre_c, aid):
                st.warning("Ya existe un cuidador con ese nombre en esa alcaldía.")
            else:
                if otra_esp.strip() and otra_esp.strip().casefold() not in {esp.casefold() for esp in especialidades}:
                    especialidades.append(otra_esp.strip())
                insert_row("cuidadores", nombre=nombre_c.strip(), alcaldia_id=aid, especialidad="; ".join(especialidades),
                           experiencia_anios=int(exp), calificacion=4.0, tarifa_hora=float(tar), disponible=True,
                           telefono=_seg.cifrar(tel_c.strip()[:30]), lat=la, lon=lo)
                st.success("Cuidador registrado y disponible en Match Inteligente.")
                st.rerun()

with t3:
    ad_ = with_alcaldia(adultos).sort_values("nombre")
    if ad_.empty:
        st.info("Primero registra un adulto mayor.")
    else:
        etiqueta = {int(r.id): f"{r.nombre} · {r.alcaldia}" for r in ad_.itertuples()}
        with st.form("alta_solicitud", clear_on_submit=True):
            s1, s2 = st.columns(2)
            ids = list(etiqueta)
            pre = st.session_state.get("_nuevo_adulto", (None,))[0]
            persona = s1.selectbox("Adulto mayor", ids, index=ids.index(pre) if pre in ids else 0,
                                   format_func=lambda i: etiqueta[i])
            serv = s2.selectbox("Servicio requerido", SERVICIOS_SOL)
            prio = s1.selectbox("Prioridad", PRIORIDADES, index=1)
            notas = s2.text_input("Notas")
            if st.form_submit_button("Crear solicitud", type="primary"):
                insert_row("solicitudes", adulto_id=int(persona), cuidador_id=None, fecha_solicitud=datetime.now(),
                           fecha_asignacion=None, tipo_servicio=serv, prioridad=prio, estatus="Pendiente",
                           notas=notas.strip()[:200])
                st.success("Solicitud creada en estado Pendiente. Asígnala desde Match Inteligente o Solicitudes.")

if _seg.rol() == "coordinacion":
    with st.expander("📎 Consentimientos archivados (solo coordinación)"):
        import pandas as pd
        from sqlalchemy import select as _sel
        from core import get_engine, metadata
        _t = metadata.tables["consentimientos_adulto"]
        cons_df = pd.read_sql(_sel(_t.c.id, _t.c.adulto_id, _t.c.archivo, _t.c.sha256, _t.c.tamano,
                                   _t.c.subido_por, _t.c.fecha), get_engine())
        if cons_df.empty:
            st.caption("Aún no hay consentimientos cargados.")
        else:
            nombres = adultos.set_index("id").nombre.to_dict()
            cons_df = cons_df.sort_values("id", ascending=False)
            sel = st.selectbox("Consentimiento", cons_df.id.tolist(),
                               format_func=lambda i: f"{nombres.get(int(cons_df.set_index('id').loc[i, 'adulto_id']), '?')} · {cons_df.set_index('id').loc[i, 'archivo']}")
            fila = cons_df.set_index("id").loc[sel]
            st.caption(f"Subido por {fila.subido_por} el {str(fila.fecha)[:16]} · {int(fila.tamano) // 1024} KB · SHA-256 {fila.sha256[:16]}…")
            if st.button("Preparar descarga"):
                with get_engine().connect() as cn:
                    blob = cn.execute(_sel(_t.c.contenido).where(_t.c.id == int(sel))).scalar()
                st.session_state["_pdf_cons"] = (fila.archivo, _seg._fernet().decrypt(bytes(blob)))
                _seg.auditar("VER_CONSENTIMIENTO", "consentimientos_adulto", int(sel), "Descarga de PDF")
            if "_pdf_cons" in st.session_state:
                nm, data = st.session_state["_pdf_cons"]
                st.download_button("⬇️ Descargar PDF", data, file_name=nm, mime="application/pdf")

st.markdown("#### Últimos adultos mayores registrados")
rec = with_alcaldia(adultos).sort_values("id", ascending=False).head(8)[["id", "nombre", "edad", "alcaldia", "condicion", "nivel_dependencia"]]
rec.columns = ["ID", "Nombre", "Edad", "Alcaldía", "Condición", "Dependencia"]
tabla(rec)
enlaces_rapidos([("matching", "views/matching.py", "Match Inteligente", "🤝"),
                 ("solicitudes", "views/solicitudes.py", "Solicitudes", "📝"),
                 ("cuidadores", "views/cuidadores.py", "Cuidadores", "👥"),
                 ("mapa_interactivo", "views/mapa_interactivo.py", "Mapa Interactivo", "🗺️")])
