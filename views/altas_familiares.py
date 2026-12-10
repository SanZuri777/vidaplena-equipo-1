"""Formularios de altas familiares dentro de Solicitudes."""
import streamlit as st
from sqlalchemy.exc import IntegrityError

import seguridad as seg
from core import load, tabla


def mostrar_altas():
    u = seg.usuario()
    if u["rol"] not in ("familiar", "coordinacion"):
        return
    altas = load("altas_familiares").sort_values("id", ascending=False)
    alcaldias = load("alcaldias").sort_values("nombre").set_index("id").nombre
    if u["rol"] == "familiar":
        altas = altas[altas.usuario_id == u["id"]]
        st.caption("Coordinación revisará el alta. Cuando la apruebe, podrás elegir a la persona en Adulto mayor activo.")
        with st.form("alta_familiar"):
            nombre = st.text_input("Nombre completo de la persona adulta mayor", max_chars=120)
            alc = st.selectbox("Alcaldía de la persona", alcaldias.index.tolist(), format_func=alcaldias.get)
            if st.form_submit_button("Registrar y enviar a coordinación", type="primary"):
                try:
                    folio = seg.solicitar_alta_familiar(nombre, int(alc))
                except ValueError as error:
                    st.warning(str(error))
                except IntegrityError:
                    st.warning("Ya hay un alta pendiente para esta persona y alcaldía.")
                else:
                    st.session_state["alta_familiar_mensaje"] = f"Alta #{folio} enviada a coordinación."
                    st.rerun()
        if mensaje := st.session_state.pop("alta_familiar_mensaje", None):
            st.success(mensaje)
    else:
        usuarios = load("usuarios").set_index("id").nombre
        altas = altas.assign(Familiar=altas.usuario_id.map(usuarios))

    if altas.empty:
        st.info("No hay solicitudes de alta.")
        return
    resumen = altas.assign(Alcaldía=altas.alcaldia_id.map(alcaldias))
    resumen = resumen.rename(columns={"id": "Folio", "nombre": "Persona adulta mayor", "estatus": "Estado"})
    columnas = ["Folio", "Persona adulta mayor", "Alcaldía", "Estado"]
    tabla(resumen[columnas + (["Familiar"] if u["rol"] == "coordinacion" else [])])
    if u["rol"] != "coordinacion":
        return

    if mensaje := st.session_state.pop("alta_familiar_mensaje", None):
        st.success(mensaje)
    pendientes = altas[altas.estatus == "Pendiente"]
    if pendientes.empty:
        return
    opciones = {int(r.id): f"#{r.id} · {r.nombre} · {r.Familiar}" for r in pendientes.itertuples()}
    folio = st.selectbox("Alta pendiente", list(opciones), format_func=opciones.get)
    alta = pendientes[pendientes.id == folio].iloc[0]
    personas = load("adultos")
    coincidencias = personas[
        personas.alcaldia_id.eq(alta.alcaldia_id)
        & personas.nombre.str.split().str.join(" ").str.casefold().eq(alta.nombre_normalizado)
    ]
    fichas = {int(r.id): f"{r.nombre} · {r.edad} años · ficha #{r.id}" for r in coincidencias.itertuples()}
    if not fichas:
        st.info("Registra primero la ficha y el consentimiento en Registrar personas. Después regresa a aprobar el alta.")
        if st.button("Ir a registrar la ficha"):
            st.session_state["nombre_registro_adulto"] = alta.nombre
            st.session_state["alcaldia_registro_adulto"] = alcaldias.get(alta.alcaldia_id)
            st.switch_page("views/registro.py")
    with st.form(f"revisar_alta_{folio}"):
        if fichas:
            ficha = st.selectbox("Ficha de la persona", list(fichas), index=None, format_func=fichas.get)
            autorizado = st.checkbox("Verifiqué que el familiar está autorizado para consultar esta ficha.")
            aprobar = st.form_submit_button("Aprobar y vincular", type="primary")
        else:
            ficha, autorizado, aprobar = None, False, False
        rechazar = st.form_submit_button("Rechazar alta")
        if aprobar or rechazar:
            if aprobar and (ficha is None or not autorizado):
                st.warning("Selecciona la ficha y confirma la autorización del familiar.")
            else:
                try:
                    revisada = seg.revisar_alta_familiar(folio, ficha if aprobar else None)
                except ValueError as error:
                    st.warning(str(error))
                except IntegrityError:
                    st.warning("La ficha ya está vinculada a esta cuenta familiar.")
                else:
                    st.session_state["alta_familiar_mensaje"] = (
                        f"Alta #{folio} {'aprobada' if aprobar else 'rechazada'}."
                        if revisada else "Esta alta ya fue revisada.")
                    st.rerun()
