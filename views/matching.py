import seguridad as _seg
_seg.requiere("matching")
from datetime import datetime
from html import escape

import folium
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy.exc import IntegrityError
from streamlit_folium import st_folium

from core import (BLUE, COND_ESP, CRITERIOS_MATCH, ESPECIALIDADES, HORAS_MATCH, PALETA, PRIORIDADES, SERVICIOS_SOL, TEAL,
                  adulto_activo, badge, compat_especialidad, condiciones_texto, insert_row, load, mapa_base, page_header,
                  ranking_cuidadores, style_fig, with_alcaldia)

page_header("Match Inteligente",
            "Recomendación según experiencia, costo, traslado y continuidad del cuidado", "🤝")
es_familiar = _seg.rol() == "familiar"
if es_familiar:
    st.info("Compara las opciones y solicita al cuidador que prefieras. Coordinación revisará la solicitud antes de asignarlo.")
with st.expander("ℹ️ ¿Cómo funciona el Match Inteligente?"):
    st.markdown("""
Usa las barras de **Importancia de los criterios** para ordenar las recomendaciones según tus necesidades.
Cada barra va de **0** (ignorar el criterio) a **5** (máxima importancia). Si todas tienen el mismo
valor mayor que cero, se aplican los porcentajes base. Cada candidato recibe una calificación de 0 a 5 por criterio.

- **Experiencia:** años registrados, hasta 10, ajustados por la compatibilidad de la especialidad con el cuidado requerido.
- **Costo:** se multiplica la tarifa por hora por las horas previstas. Un costo de 200 MXN o menos
  recibe 5 puntos. Un costo de 2,000 MXN o más recibe 0 puntos.
- **Traslado:** distancia en línea recta a 20 km/h. La escala va de 5 a 0 en 60 minutos. El tiempo es aproximado.
- **Continuidad:** 5 si hay una asignación activa para esta persona, 3 si ya hubo una completada y 0 si no hay antecedente.

La especialidad requerida se sugiere según la condición principal.
""")
a = adulto_activo()
cu = with_alcaldia(load("cuidadores"))

c1, c2 = st.columns([1.2, 1], gap="large")
with c1:
    st.markdown(f"<div class='vp-card'><h4>{a.nombre}</h4>{a.edad} años · {a.alcaldia}<br>"
                f"{badge(condiciones_texto(a), 'info')} {badge('Dependencia ' + a.nivel_dependencia, 'warn')}</div>",
                unsafe_allow_html=True)
    esp_def = COND_ESP.get(a.condicion, "Acompañamiento")
    esp = st.selectbox("Especialidad requerida", ESPECIALIDADES, index=ESPECIALIDADES.index(esp_def),
                       help="Se sugiere automáticamente según la condición del adulto mayor.")
    horas = st.number_input("Horas previstas de cuidado", min_value=1, max_value=168, value=HORAS_MATCH)
with c2:
    with st.expander("Importancia de los criterios", expanded=True):
        st.caption("0 = ignorar el criterio · 5 = máxima importancia")
        prioridades = {
            clave: st.slider(f"{etiqueta} · peso base {peso:.0%}", 0, 5, 3, step=1,
                             key=f"match_prioridad_{clave}")
            for clave, (etiqueta, peso) in CRITERIOS_MATCH.items()
        }

if not any(prioridades.values()):
    st.info("Sube al menos una barra para ver recomendaciones.")
    st.stop()

rk = ranking_cuidadores(a, cu, esp, load("solicitudes"), horas, prioridades=prioridades)
if rk.empty:
    st.warning("No hay cuidadores disponibles.")
    st.stop()
top = rk.head(5)

if folio := st.session_state.pop("match_folio_enviado", None):
    st.success(f"Solicitud #{folio} enviada a coordinación. Puedes verla en Solicitudes → Bandeja.")

st.markdown(f"#### {'Comparar cuidadores' if es_familiar else 'Mejores candidatos'}")
col_l, col_r = st.columns([1.3, 1], gap="large")
def confirmar_cuidador(_cr):
    cid = int(_cr.id)
    nom = _cr.nombre
    distinta = compat_especialidad(_cr.especialidad, esp)[1] == "warn"
    with st.form("confirmar"):
        verbo = "Confirmar solicitud" if es_familiar else "Confirmar asignación"
        st.markdown(f"**{verbo}:** {nom} → {a.nombre}")
        motivo = ""
        if distinta and not es_familiar:
            st.warning(f"{nom} es de {_cr.especialidad}, pero se requiere {esp}. "
                       "Indica por qué se asigna de todos modos (queda en las notas y en la bitácora).")
            motivo = st.text_input("Motivo de la asignación *", placeholder="Ej. no hay cuidador de la especialidad cerca")
        f1, f2 = st.columns(2)
        tipo = f1.selectbox("Tipo de servicio", SERVICIOS_SOL)
        prio = f2.selectbox("Prioridad", PRIORIDADES, index=1)
        nota = st.text_input("Notas (opcional)")
        ok, cancel = st.columns(2)
        if ok.form_submit_button("Enviar solicitud" if es_familiar else "Confirmar", type="primary"):
            if distinta and not es_familiar and len(motivo.strip()) < 5:
                st.error("Escribe el motivo de la asignación.")
                st.stop()
            if distinta and not es_familiar:
                nota = f"Especialidad distinta ({_cr.especialidad} vs {esp}). Motivo: {motivo.strip()}. {nota}".strip()[:200]
            ahora = datetime.now()
            if es_familiar:
                try:
                    folio = insert_row("solicitudes", adulto_id=int(a.id), cuidador_preferido_id=cid,
                               fecha_solicitud=ahora, tipo_servicio=tipo, prioridad=prio,
                               estatus="Pendiente", notas=nota.strip()[:250])
                except IntegrityError:
                    pendientes = load("solicitudes")
                    if ((pendientes.adulto_id == a.id) & (pendientes.cuidador_preferido_id == cid)
                            & pendientes.estatus.eq("Pendiente")).any():
                        st.warning("Ya hay una solicitud pendiente para este cuidador. Puedes consultarla en Solicitudes.")
                    else:
                        st.error("No se pudo enviar la solicitud. Vuelve a seleccionar un cuidador.")
                    st.stop()
                st.session_state["match_folio_enviado"] = folio
            else:
                insert_row("solicitudes", adulto_id=int(a.id), cuidador_id=cid, fecha_solicitud=ahora,
                           fecha_asignacion=ahora, tipo_servicio=tipo, prioridad=prio,
                           estatus="Asignada", notas=nota.strip()[:250])
                st.toast("Asignación registrada. Revisa la página Solicitudes.", icon="✅")
            del st.session_state["match_seleccion"]
            st.rerun()
        if cancel.form_submit_button("Cancelar"):
            del st.session_state["match_seleccion"]
            st.rerun()

adulto_id, cid = st.session_state.get("match_seleccion", (None, None))
if cid is not None and (adulto_id != int(a.id) or cid not in top.id.values):
    st.session_state.pop("match_seleccion", None)
    st.info("La selección cambió. Elige un cuidador de la lista actual.")

with col_l:
    for i, r in enumerate(top.itertuples(), 1):
        with st.container(border=True):
            h1, h2 = st.columns([3, 1])
            _et, _tn, _ = compat_especialidad(r.especialidad, esp)
            h1.markdown(f"**{i}. {r.nombre}**  \n{badge(_et, _tn)}<br>{r.alcaldia} · {escape(str(r.especialidad))} · "
                        f"{r.experiencia_anios} años<br>Est. ${r.costo_total:,.0f} MXN · {r.traslado_min:.0f} min",
                        unsafe_allow_html=True)
            h2.metric("Puntaje", f"{r.score:.2f}/5")
            st.progress(r.score / 5)
            with st.expander("Calificaciones por criterio"):
                for clave, (etiqueta, _) in CRITERIOS_MATCH.items():
                    nota = getattr(r, f"s_{clave}")
                    st.progress(nota / 5, text=f"{etiqueta}: {nota}/5")
            accion = "Solicitar a este cuidador" if es_familiar else "Asignar este cuidador"
            if st.button(accion, key=f"asig_{r.id}", type="primary" if i == 1 else "secondary"):
                st.session_state["match_seleccion"] = (int(a.id), int(r.id))
            if st.session_state.get("match_seleccion") == (int(a.id), int(r.id)):
                confirmar_cuidador(r)


with col_r:
    nombres = [n.split()[0] + " " + n.split()[-1] for n in top.nombre]
    fig = go.Figure()
    for (clave, (etiqueta, _)), color in zip(CRITERIOS_MATCH.items(), PALETA):
        fig.add_bar(y=nombres, x=top[f"p_{clave}"], name=etiqueta, orientation="h", marker_color=color)
    fig.update_layout(barmode="stack", title="Composición del puntaje",
                      xaxis=dict(range=[0, 5], dtick=1), yaxis=dict(autorange="reversed"))
    st.plotly_chart(style_fig(fig, 320), use_container_width=True)

    if not es_familiar:
        m = mapa_base(a.lat, a.lon, 12)
        folium.Marker([a.lat, a.lon], tooltip=a.nombre, icon=folium.Icon(color="darkblue", icon="home")).add_to(m)
        for i, r in enumerate(top.itertuples(), 1):
            folium.Marker([r.lat, r.lon], tooltip=f"{i}. {r.nombre}", icon=folium.Icon(color="green" if i == 1 else "blue")).add_to(m)
            folium.PolyLine([[a.lat, a.lon], [r.lat, r.lon]], color=TEAL if i == 1 else BLUE, weight=2, opacity=.6).add_to(m)
        st_folium(m, height=300, use_container_width=True, returned_objects=[])
