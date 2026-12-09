import seguridad as _seg
_seg.requiere("dashboard")
import io
import zipfile
from datetime import datetime, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

import poblacion
from core import (BLUE, ESTATUS_ACTIVOS, TEAL, enlaces_rapidos, horas_respuesta, kpi_row, load, metadata,
                  page_header, solicitudes_full, style_fig, tabla, ultima_lectura, with_alcaldia)

page_header("Panel ejecutivo", "Indicadores clave del programa para la toma de decisiones", "📊")
s = solicitudes_full()
ad, cu, act = load("adultos"), load("cuidadores"), load("actividades")
ahora = datetime.now()

ult30 = s[s.fecha_solicitud.between(ahora - timedelta(days=30), ahora)]
prev30 = s[(s.fecha_solicitud < ahora - timedelta(days=30)) & (s.fecha_solicitud >= ahora - timedelta(days=60))]
delta = len(ult30) - len(prev30)
atendidos = s[s.estatus.isin(["En curso", "Completada"])].adulto_id.nunique()
cobertura = f"{atendidos / len(ad):.0%}" if len(ad) else "—"
ul = ultima_lectura()
alertas = int(((ul.sistolica >= 140) | (ul.diastolica >= 90) | (ul.glucosa > 140) | (ul.glucosa < 70)).sum())
fechas = act.fecha.dt.date
cumpl = act[fechas.between((ahora - timedelta(days=6)).date(), ahora.date())].completada.mean()
resp = horas_respuesta(s)
calificacion = cu.calificacion.mean()

kpi_row([("Cobertura", cobertura, f"{atendidos} de {len(ad)} con atención iniciada o completada", "blue"),
         ("Solicitudes 30 días", len(ult30), f"{'▲' if delta >= 0 else '▼'} {abs(delta)} vs. 30 días previos", "amber"),
         ("Tiempo de respuesta", f"{resp.mean():.1f} h" if resp.notna().any() else "—",
          f"Mediana {resp.median():.1f} h" if resp.notna().any() else "Sin asignaciones con fecha", "teal"),
         ("Cumplimiento de agenda", f"{cumpl:.0%}" if pd.notna(cumpl) else "—", "Últimos 7 días", "green"),
         ("Alertas de salud", alertas, "Última lectura válida fuera de rango", "red"),
         ("Calificación de cuidadores", f"{calificacion:.1f}/5" if pd.notna(calificacion) else "—",
          f"{int(cu.disponible.sum())} disponibles", "blue")])
st.write("")

c1, c2 = st.columns([1.6, 1])
sem = s.set_index("fecha_solicitud").resample("W").size().reset_index(name="Solicitudes")
c1.markdown("#### Solicitudes por semana")
c1.plotly_chart(style_fig(px.area(sem, x="fecha_solicitud", y="Solicitudes",
                                  color_discrete_sequence=[BLUE]).update_layout(xaxis_title=""), 410), use_container_width=True)
est = s.groupby("estatus").size().reset_index(name="n")
c2.markdown("#### Solicitudes por estatus")
estados = style_fig(px.pie(est, names="estatus", values="n", hole=.55), 410)
estados.update_layout(legend=dict(x=.5, xanchor="center", y=-.08, yanchor="top"),
                      margin=dict(t=12, b=105))
c2.plotly_chart(estados, use_container_width=True)

c3, c4 = st.columns(2)
top = s.groupby("alcaldia").size().reset_index(name="Solicitudes").sort_values("Solicitudes").tail(8)
c3.plotly_chart(style_fig(px.bar(top, x="Solicitudes", y="alcaldia", orientation="h", title="Alcaldías con mayor demanda",
                                 color_discrete_sequence=[TEAL]).update_layout(yaxis_title="")), use_container_width=True)
cond = s.groupby("tipo_servicio").size().reset_index(name="n").sort_values("n")
c4.plotly_chart(style_fig(px.bar(cond, x="n", y="tipo_servicio", orientation="h", title="Servicios más solicitados",
                                 color_discrete_sequence=[BLUE]).update_layout(xaxis_title="Solicitudes", yaxis_title="")),
                use_container_width=True)

st.markdown("#### Cobertura del piloto frente a la población de 60+ por alcaldía")
cob = poblacion.con_cobertura(with_alcaldia(ad).groupby("alcaldia").size()).sort_values("por_10mil")
st.plotly_chart(style_fig(px.bar(cob, x="por_10mil", y="alcaldia", orientation="h", color_discrete_sequence=[BLUE],
                                 title="Muestra piloto: adultos registrados por cada 10,000 personas de 60+")
                          .update_layout(xaxis_title="Registrados por 10,000", yaxis_title="")), use_container_width=True)
st.caption(f"VidaPlena opera como piloto con una muestra de {len(ad):,} adultos mayores; no pretende cubrir a toda la población. Total estimado de 60+ en la CDMX: {poblacion.TOTAL_60:,}. Fuente: {poblacion.FUENTE}")

pend = int((s.estatus == "Pendiente").sum())
alta = int(((s.prioridad == "Alta") & s.estatus.isin(ESTATUS_ACTIVOS)).sum())
st.markdown("#### Resumen ejecutivo")
st.info(f"• **{atendidos} de {len(ad)}** adultos mayores registrados tienen atención en curso o completada.\n\n"
        f"• Hay **{pend}** solicitudes pendientes y **{alta}** activas con prioridad alta.\n\n"
        f"• **{alertas}** adultos mayores tienen su última lectura de salud fuera de rango y requieren seguimiento.\n\n"
        f"• En los últimos 30 días hubo **{len(ult30)}** solicitudes, frente a **{len(prev30)}** en el periodo previo.")

enlaces_rapidos([("observatorio", "views/observatorio.py", "Observatorio", "🔎"),
                 ("mapa_interactivo", "views/mapa_interactivo.py", "Mapa Interactivo", "🗺️"),
                 ("solicitudes", "views/solicitudes.py", "Solicitudes", "📝"),
                 ("salud", "views/salud.py", "Salud", "❤️")])

buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    for n in metadata.tables:
        z.writestr(f"{n}.csv", load(n).to_csv(index=False))
st.download_button("⬇️ Exportar datos para Power BI (ZIP de CSV)", buf.getvalue(), "vidaplena_datos.zip", "application/zip")
