import seguridad as _seg
_seg.requiere("observatorio")
import pandas as pd
import plotly.express as px
import streamlit as st

import poblacion
from core import (BLUE, ESTATUS_ACTIVOS, TEAL, TODA, enlaces_rapidos, foco_alcaldia, horas_respuesta,
                  kpi_row, load, page_header, style_fig, tabla, with_alcaldia)

page_header("Observatorio de Datos", "Estadísticas e indicadores para identificar necesidades y mejorar los programas", "🔎")
ad = with_alcaldia(load("adultos"))
cu = with_alcaldia(load("cuidadores"))
so = load("solicitudes")

todas = sorted(ad.alcaldia.unique())
_foco = foco_alcaldia()
sel = st.multiselect("Filtrar por alcaldía", todas, default=[_foco] if _foco in todas else todas)
if len(sel) == 1:
    st.session_state["alc_foco"] = sel[0]
elif len(sel) == len(todas):
    st.session_state["alc_foco"] = TODA
ad = ad[ad.alcaldia.isin(sel)]
cu = cu[cu.alcaldia.isin(sel)]
so = so[so.adulto_id.isin(ad.id)]
if ad.empty:
    st.warning("Selecciona al menos una alcaldía.")
    st.stop()

respuesta = horas_respuesta(so).mean()
kpi_row([("Adultos registrados", f"{len(ad):,}", f"Edad promedio {ad.edad.mean():.0f} años", "blue"),
         ("Cuidadores disponibles", int(cu.disponible.sum()), f"de {len(cu)} registrados", "teal"),
         ("Solicitudes activas", int(so.estatus.isin(ESTATUS_ACTIVOS).sum()), f"{len(so)} en total", "amber"),
         ("Tiempo de respuesta", f"{respuesta:.1f} h" if pd.notna(respuesta) else "—",
          "Promedio de la solicitud a la asignación", "green")])
st.write("")


def mostrar_grafica(contenedor, titulo, figura, altura=340):
    contenedor.markdown(f"#### {titulo}")
    style_fig(figura, altura).update_layout(margin=dict(t=12))
    contenedor.plotly_chart(figura, use_container_width=True)


c1, c2 = st.columns([1.3, 1])
g = ad.groupby("alcaldia").size().reset_index(name="Adultos").sort_values("Adultos")
mostrar_grafica(c1, "Adultos mayores por alcaldía",
                px.bar(g, x="Adultos", y="alcaldia", orientation="h",
                       color_discrete_sequence=[BLUE]).update_yaxes(title=""), 420)
c2.markdown("#### Condición de salud principal")
condiciones = style_fig(px.pie(ad, names="condicion", hole=.55), 420)
condiciones.update_layout(legend=dict(x=.5, xanchor="center", y=-.06, yanchor="top"),
                          margin=dict(t=12, b=135))
c2.plotly_chart(condiciones, use_container_width=True)

c3, c4 = st.columns(2)
mostrar_grafica(c3, "Distribución por edad",
                px.histogram(ad, x="edad", nbins=14, color_discrete_sequence=[TEAL])
                .update_layout(xaxis_title="Edad (años)", yaxis_title="Adultos", bargap=.05))
dep = ad.groupby(["nivel_dependencia"]).size().reset_index(name="n")
mostrar_grafica(c4, "Nivel de dependencia",
                px.bar(dep, x="nivel_dependencia", y="n", category_orders={"nivel_dependencia": ["Baja", "Media", "Alta"]},
                       color_discrete_sequence=[BLUE]).update_layout(xaxis_title="", yaxis_title="Adultos"))

# Brecha demanda / oferta
oferta = cu[cu.disponible].groupby("alcaldia").size().rename("disp")
brecha = ad.groupby("alcaldia").size().rename("adultos").to_frame().join(oferta).fillna(0)
sin_oferta = brecha.index[brecha.disp.eq(0)].tolist()
brecha = brecha[brecha.disp.gt(0)].reset_index()
brecha["Adultos por cuidador disponible"] = brecha.adultos / brecha.disp
brecha = brecha.sort_values("Adultos por cuidador disponible", ascending=False)
c5, c6 = st.columns(2)
if not brecha.empty:
    brecha_fig = px.bar(brecha, x="Adultos por cuidador disponible", y="alcaldia", orientation="h",
                       color_discrete_sequence=[BLUE])
    brecha_fig.update_layout(xaxis_title="Adultos por cuidador", yaxis_title="")
    brecha_fig.update_yaxes(autorange="reversed")
    mostrar_grafica(c5, "Brecha entre demanda y oferta de cuidado", brecha_fig, 420)
else:
    c5.markdown("#### Brecha entre demanda y oferta de cuidado")
if sin_oferta:
    c5.caption(f"Sin cuidadores disponibles: {', '.join(sin_oferta)}.")
tipo = so.groupby("tipo_servicio").size().reset_index(name="n").sort_values("n")
mostrar_grafica(c6, "Solicitudes por tipo de servicio",
                px.bar(tipo, x="n", y="tipo_servicio", orientation="h", color_discrete_sequence=[TEAL])
                .update_layout(xaxis_title="Solicitudes", yaxis_title=""), 420)

mes = so.set_index("fecha_solicitud").resample("MS").size().reset_index(name="Solicitudes")
mostrar_grafica(st, "Tendencia mensual de solicitudes",
                px.line(mes, x="fecha_solicitud", y="Solicitudes", markers=True).update_layout(xaxis_title=""))

st.markdown("#### Contexto demográfico: población de 60+ en la CDMX")
ref = poblacion.con_cobertura(with_alcaldia(load("adultos")).groupby("alcaldia").size())
ref_sel = ref[ref.alcaldia.isin(sel)]
k1, k2, k3 = st.columns(3)
k1.metric("60+ estimados (alcaldías elegidas)", f"{int(ref_sel.pob60_est.sum()):,}")
k2.metric("Registrados en VidaPlena", f"{int(ref_sel.registrados.sum()):,}")
k3.metric("Muestra piloto por 10,000 personas 60+", f"{ref_sel.registrados.sum() / ref_sel.pob60_est.sum() * 10000:.1f}")
d1, d2 = st.columns(2)
mostrar_grafica(d1, "Población 60+ estimada por alcaldía",
                px.bar(ref_sel.sort_values("pob60_est"), x="pob60_est", y="alcaldia", orientation="h",
                       color_discrete_sequence=[BLUE]).update_layout(xaxis_title="Personas (aprox.)", yaxis_title=""), 420)
mostrar_grafica(d2, "Proporción de 65+ (Censo 2020, INEGI)",
                px.bar(ref_sel.sort_values("pct65_2020"), x="pct65_2020", y="alcaldia", orientation="h",
                       color_discrete_sequence=[TEAL]).update_layout(xaxis_title="% de la población", yaxis_title=""), 420)
t = ref_sel.sort_values("pob60_est", ascending=False)[
    ["alcaldia", "pob60_est", "rank_numero", "pob_total_2020", "pct65_2020", "rank_proporcion", "registrados", "por_10mil"]]
t.columns = ["Alcaldía", "60+ estimados", "Lugar por número", "Población total 2020", "% 65+ (2020)",
             "Lugar por proporción", "Registrados en VidaPlena", "Registrados por 10,000 60+"]
tabla(t)
st.caption(f"Fuente: {poblacion.FUENTE} Población total y % de 65+: INEGI, Panorama sociodemográfico de Ciudad de México 2020. "
           f"Total CDMX (60+ estimado): {poblacion.TOTAL_60:,}.")
enlaces_rapidos([("mapa_interactivo", "views/mapa_interactivo.py", "Ver en el mapa", "🗺️"),
                 ("cuidadores", "views/cuidadores.py", "Cuidadores", "👥"),
                 ("solicitudes", "views/solicitudes.py", "Solicitudes", "📝"),
                 ("dashboard", "views/dashboard.py", "Panel ejecutivo", "📊")])

top = g.iloc[-1]
st.markdown("#### Hallazgos")
hallazgos = [f"**{top.alcaldia}** concentra la mayor población registrada ({int(top.Adultos)} adultos mayores)."]
if not brecha.empty:
    peor = brecha.iloc[0]
    hallazgos.append(f"**{peor.alcaldia}** tiene la mayor razón entre las alcaldías con oferta: "
                     f"{peor['Adultos por cuidador disponible']:.1f} adultos por cuidador disponible.")
hallazgos.append(f"El {(ad.nivel_dependencia == 'Alta').mean():.0%} de los adultos mayores tiene dependencia alta.")
st.info("\n\n".join(f"• {hallazgo}" for hallazgo in hallazgos))
