"""Núcleo compartido de VidaPlena CDMX: base de datos, reglas de negocio y estilos."""
import os
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

import folium
import numpy as np
import pandas as pd
import streamlit as st
from sqlalchemy import (Boolean, CheckConstraint, Column, Date, DateTime, Float,
                        ForeignKey, Index, Integer, LargeBinary, MetaData, String, Table, Text,
                        create_engine, insert, select, update)
from sqlalchemy.exc import OperationalError

BASE_DIR = Path(__file__).parent
BANNER = BASE_DIR / "assets" / "logo.png"


class ConfigError(RuntimeError):
    """Falta configuración obligatoria (credenciales de base de datos)."""


def _cargar_env():
    """Lee .env (si existe) sin sobrescribir variables ya definidas. Las credenciales no viven en el código."""
    f = BASE_DIR / ".env"
    if f.exists():
        for linea in f.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_cargar_env()


def _cargar_secrets():
    """Streamlit Cloud: copia los Secrets de nivel superior a variables de entorno."""
    try:
        for k, v in st.secrets.items():
            if isinstance(v, (str, int, float)):
                os.environ[str(k)] = str(v)
    except Exception:
        pass


_cargar_secrets()


def db_url() -> str:
    url = os.getenv("DATABASE_URL")
    if url:
        url = url.strip()
        # Neon/Render entregan "postgresql://..."; SQLAlchemy 2.1+ lo asocia a otro driver (psycopg 3).
        # Se fuerza psycopg2, que es el que instalamos.
        for prefijo in ("postgres://", "postgresql://"):
            if url.startswith(prefijo):
                url = "postgresql+psycopg2://" + url[len(prefijo):]
        return url
    if os.getenv("DB_PASSWORD"):
        return "postgresql+psycopg2://{u}:{p}@{h}:{pt}/{n}".format(
            u=os.getenv("DB_USER", "admin"), p=quote_plus(os.environ["DB_PASSWORD"]),
            h=os.getenv("DB_HOST", "127.0.0.1"), pt=os.getenv("DB_PORT", "5433"), n=os.getenv("DB_NAME", "vidaplena"))
    raise ConfigError("No hay credenciales de base de datos. Copia .env.example a .env y completa DB_PASSWORD.")


# ------------------------------------------------------------------
# Paleta institucional
# ------------------------------------------------------------------
NAVY, BLUE, TEAL, SKY = "#0B2E6B", "#1F4FA3", "#2BA6A0", "#8FC1E3"
AMBER, RED, GREEN, VIOLET = "#F2A93B", "#D64545", "#2E9E6B", "#7A6FD0"
PALETA = [BLUE, TEAL, SKY, AMBER, VIOLET, RED, GREEN, NAVY]
TONOS = {"blue": BLUE, "teal": TEAL, "amber": AMBER, "red": RED, "green": GREEN}

# ------------------------------------------------------------------
# Catálogos
# ------------------------------------------------------------------
CONDICIONES = ["Hipertensión", "Diabetes", "Movilidad reducida",
               "Demencia / Alzheimer", "Sin condición crónica"]
ESPECIALIDADES = ["Geriatría", "Enfermería", "Fisioterapia",
                  "Cuidado de demencia", "Acompañamiento"]
COND_ESP = {"Hipertensión": "Enfermería", "Diabetes": "Enfermería",
            "Movilidad reducida": "Fisioterapia",
            "Demencia / Alzheimer": "Cuidado de demencia",
            "Sin condición crónica": "Acompañamiento"}
SERVICIOS_SOL = ["Acompañamiento", "Enfermería a domicilio", "Fisioterapia",
                 "Cuidado de demencia", "Apoyo en actividades diarias"]
PRIORIDADES = ["Baja", "Media", "Alta"]
ESTATUS = ["Pendiente", "Asignada", "En curso", "Completada", "Cancelada"]
ESTATUS_ACTIVOS = ["Pendiente", "Asignada", "En curso"]
TIPOS_SERVICIO = ["Centro de salud", "Farmacia", "Programa social", "Centro de día"]
TIPO_COLOR = {"Centro de salud": "red", "Farmacia": "green",
              "Programa social": "orange", "Centro de día": "purple"}
TIPO_ICONO = {"Centro de salud": "plus-sign", "Farmacia": "tint",
              "Programa social": "star", "Centro de día": "heart"}
PLANTILLA_AGENDA = [("08:00", "Tomar medicamentos", "Medicamento"),
                    ("10:00", "Caminata ligera", "Actividad física"),
                    ("12:00", "Hidratación", "Bienestar"),
                    ("14:00", "Comida saludable", "Alimentación"),
                    ("18:00", "Llamada con familiar", "Social")]

# ------------------------------------------------------------------
# Esquema de base de datos (PostgreSQL o SQLite)
# ------------------------------------------------------------------
metadata = MetaData()
Table("alcaldias", metadata,
      Column("id", Integer, primary_key=True),
      Column("nombre", String(60), nullable=False),
      Column("lat", Float), Column("lon", Float))
Table("adultos", metadata,
      Column("id", Integer, primary_key=True),
      Column("nombre", String(120), nullable=False),
      Column("edad", Integer), Column("sexo", String(1)),
      Column("alcaldia_id", Integer, ForeignKey("alcaldias.id")),
      Column("telefono", String(255)), Column("condicion", String(40)),
      Column("otras_condiciones", String(300)),
      Column("nivel_dependencia", String(10)),
      Column("lat", Float), Column("lon", Float),
      CheckConstraint("edad BETWEEN 60 AND 110", name="ck_adultos_edad"))
Table("consentimientos_adulto", metadata,
      Column("id", Integer, primary_key=True),
      Column("adulto_id", Integer, ForeignKey("adultos.id"), nullable=False, index=True),
      Column("archivo", String(200)), Column("sha256", String(64)), Column("tamano", Integer),
      Column("contenido", LargeBinary), Column("subido_por", String(60)), Column("fecha", DateTime))
Table("cuidadores", metadata,
      Column("id", Integer, primary_key=True),
      Column("nombre", String(120), nullable=False),
      Column("alcaldia_id", Integer, ForeignKey("alcaldias.id")),
      Column("especialidad", Text),
      Column("experiencia_anios", Integer),
      Column("calificacion", Float),
      Column("tarifa_hora", Float),
      Column("disponible", Boolean, default=True),
      Column("telefono", String(255)),
      Column("lat", Float), Column("lon", Float),
      CheckConstraint("calificacion BETWEEN 1 AND 5", name="ck_cuidadores_calif"))
Table("servicios", metadata,
      Column("id", Integer, primary_key=True),
      Column("nombre", String(150), nullable=False),
      Column("tipo", String(30)),
      Column("alcaldia_id", Integer, ForeignKey("alcaldias.id")),
      Column("direccion", String(200)), Column("telefono", String(40)),
      Column("lat", Float), Column("lon", Float))
Table("solicitudes", metadata,
      Column("id", Integer, primary_key=True),
      Column("adulto_id", Integer, ForeignKey("adultos.id"), nullable=False),
      Column("cuidador_id", Integer, ForeignKey("cuidadores.id")),
      Column("cuidador_preferido_id", Integer, ForeignKey("cuidadores.id")),
      Column("fecha_solicitud", DateTime), Column("fecha_asignacion", DateTime),
      Column("tipo_servicio", String(40)), Column("prioridad", String(10)),
      Column("estatus", String(15)), Column("notas", String(250)),
      CheckConstraint("estatus IN ('Pendiente','Asignada','En curso','Completada','Cancelada')", name="ck_sol_estatus"),
      CheckConstraint("prioridad IN ('Baja','Media','Alta')", name="ck_sol_prioridad"),
      Index("ix_sol_adulto", "adulto_id"), Index("ix_sol_cuidador", "cuidador_id"), Index("ix_sol_estatus", "estatus"))
solicitudes = metadata.tables["solicitudes"]
preferencia_pendiente = solicitudes.c.estatus == "Pendiente"
Index("ux_solicitud_preferencia_pendiente", solicitudes.c.adulto_id, solicitudes.c.cuidador_preferido_id,
      unique=True, postgresql_where=preferencia_pendiente, sqlite_where=preferencia_pendiente)
Table("signos_vitales", metadata,
      Column("id", Integer, primary_key=True),
      Column("adulto_id", Integer, ForeignKey("adultos.id"), nullable=False),
      Column("fecha", DateTime),
      Column("sistolica", Integer), Column("diastolica", Integer),
      Column("glucosa", Integer), Column("estado_animo", String(10)),
      Column("actividad_min", Integer),
      CheckConstraint("sistolica BETWEEN 60 AND 250 AND diastolica BETWEEN 40 AND 150 AND glucosa BETWEEN 30 AND 500", name="ck_vitales_rango"),
      Index("ix_vit_adulto_fecha", "adulto_id", "fecha"))
Table("actividades", metadata,
      Column("id", Integer, primary_key=True),
      Column("adulto_id", Integer, ForeignKey("adultos.id"), nullable=False),
      Column("fecha", Date), Column("hora", String(5)),
      Column("actividad", String(120)), Column("tipo", String(30)),
      Column("completada", Boolean, default=False),
      Index("ix_act_adulto_fecha", "adulto_id", "fecha"))
# ---------------- Seguridad y privacidad ----------------
Table("usuarios", metadata,
      Column("id", Integer, primary_key=True),
      Column("username", String(60), nullable=False, unique=True),
      Column("nombre", String(120), nullable=False),
      Column("password_hash", String(255), nullable=False),
      Column("rol", String(15), nullable=False),
      Column("adulto_id", Integer, ForeignKey("adultos.id")),
      Column("cuidador_id", Integer, ForeignKey("cuidadores.id")),
      Column("activo", Boolean, default=True),
      Column("intentos_fallidos", Integer, default=0),
      Column("bloqueado_hasta", DateTime), Column("ultimo_acceso", DateTime), Column("creado", DateTime),
      CheckConstraint("rol IN ('coordinacion','familiar','cuidador')", name="ck_usuarios_rol"))
Table("altas_familiares", metadata,
      Column("id", Integer, primary_key=True),
      Column("usuario_id", Integer, ForeignKey("usuarios.id"), nullable=False),
      Column("nombre", String(120), nullable=False),
      Column("nombre_normalizado", String(240), nullable=False),
      Column("alcaldia_id", Integer, ForeignKey("alcaldias.id"), nullable=False),
      Column("adulto_id", Integer, ForeignKey("adultos.id")),
      Column("estatus", String(12), nullable=False),
      Column("fecha", DateTime, nullable=False),
      Column("revisado_en", DateTime),
      CheckConstraint("(estatus = 'Aprobada' AND adulto_id IS NOT NULL) OR "
                      "(estatus IN ('Pendiente', 'Rechazada') AND adulto_id IS NULL)", name="ck_alta_familiar"),
      Index("ux_alta_familiar_vinculo", "usuario_id", "adulto_id", unique=True))
altas_familiares = metadata.tables["altas_familiares"]
alta_pendiente = altas_familiares.c.estatus == "Pendiente"
Index("ux_alta_familiar_pendiente", altas_familiares.c.usuario_id, altas_familiares.c.nombre_normalizado,
      altas_familiares.c.alcaldia_id, unique=True, postgresql_where=alta_pendiente, sqlite_where=alta_pendiente)
Table("consentimientos", metadata,
      Column("id", Integer, primary_key=True),
      Column("usuario_id", Integer, ForeignKey("usuarios.id"), nullable=False),
      Column("version", String(10), nullable=False), Column("fecha", DateTime, nullable=False),
      Column("dato_sensible", Boolean, nullable=False), Column("finalidad_secundaria", Boolean, default=False),
      Column("confidencialidad", Boolean, default=False), Column("revocado_en", DateTime),
      Index("ix_consent_usuario", "usuario_id"))
Table("solicitudes_arco", metadata,
      Column("id", Integer, primary_key=True),
      Column("folio", String(24)), Column("usuario_id", Integer, ForeignKey("usuarios.id"), nullable=False),
      Column("tipo", String(20), nullable=False), Column("descripcion", String(500)),
      Column("estatus", String(15), nullable=False), Column("fecha", DateTime, nullable=False),
      Column("fecha_limite", Date), Column("fecha_respuesta", DateTime), Column("respuesta", String(500)),
      CheckConstraint("estatus IN ('Recibida','En revisión','Atendida','Rechazada')", name="ck_arco_estatus"))
Table("bitacora", metadata,
      Column("id", Integer, primary_key=True),
      Column("fecha", DateTime, nullable=False), Column("usuario", String(60)), Column("rol", String(15)),
      Column("accion", String(40), nullable=False), Column("entidad", String(40)), Column("entidad_id", String(30)),
      Column("detalle", String(300)), Column("hash_prev", String(64), nullable=False),
      Column("hash_actual", String(64), nullable=False),
      Index("ix_bitacora_fecha", "fecha"))

DATE_COLS = {"solicitudes": ["fecha_solicitud", "fecha_asignacion"],
             "signos_vitales": ["fecha"], "actividades": ["fecha"],
             "bitacora": ["fecha"], "consentimientos": ["fecha", "revocado_en"],
             "solicitudes_arco": ["fecha", "fecha_respuesta", "fecha_limite"],
             "usuarios": ["bloqueado_hasta", "ultimo_acceso", "creado"]}
SIN_AUDITORIA = {"bitacora"}
VALORES_REGISTRABLES = {"estatus", "completada", "disponible", "prioridad"}  # únicos valores que se copian a la bitácora


def _asegurar_columnas(eng):
    """Migración ligera: crea la tabla de consentimientos y agrega columnas nuevas (create_all no altera tablas existentes)."""
    import traceback
    from sqlalchemy import inspect, text
    try:
        metadata.tables["consentimientos_adulto"].create(eng, checkfirst=True)
    except Exception:
        traceback.print_exc()
    try:
        insp = inspect(eng)
        if "adultos" in insp.get_table_names():
            cols = {col["name"] for col in insp.get_columns("adultos")}
            if "otras_condiciones" not in cols:
                with eng.begin() as conn:
                    conn.execute(text("ALTER TABLE adultos ADD COLUMN otras_condiciones VARCHAR(300)"))
        if eng.dialect.name == "postgresql" and insp.has_table("cuidadores"):
            columnas = {col["name"]: col["type"] for col in insp.get_columns("cuidadores")}
            if getattr(columnas["especialidad"], "length", None) is not None:
                with eng.begin() as conn:
                    conn.execute(text("ALTER TABLE cuidadores ALTER COLUMN especialidad TYPE TEXT"))
    except Exception:
        traceback.print_exc()


def _asegurar_preferencias(eng):
    from sqlalchemy import inspect, text

    insp = inspect(eng)
    if not insp.has_table("solicitudes"):
        return
    columnas = {col["name"] for col in insp.get_columns("solicitudes")}
    indices = {indice["name"] for indice in insp.get_indexes("solicitudes")}
    if "cuidador_preferido_id" in columnas and "ux_solicitud_preferencia_pendiente" in indices:
        return
    with eng.begin() as conn:
        if "cuidador_preferido_id" not in columnas:
            condicional = " IF NOT EXISTS" if eng.dialect.name == "postgresql" else ""
            conn.execute(text(f"ALTER TABLE solicitudes ADD COLUMN{condicional} "
                              "cuidador_preferido_id INTEGER REFERENCES cuidadores(id)"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ux_solicitud_preferencia_pendiente "
                          "ON solicitudes (adulto_id, cuidador_preferido_id) WHERE estatus = 'Pendiente'"))


@st.cache_resource(show_spinner=False)
def asegurar_esquema_solicitudes():
    # Ejecutar aun cuando Streamlit conserve el motor de la versión anterior.
    _asegurar_preferencias(get_engine())


@st.cache_resource(show_spinner=False)
def asegurar_esquema_altas_familiares():
    with get_engine().begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.exec_driver_sql("SELECT pg_advisory_xact_lock(71232481)")
        altas_familiares.create(conn, checkfirst=True)


def asegurar_esquema():
    """Se puede llamar desde cualquier página: repite la migración una vez por sesión del servidor."""
    if not st.session_state.get("_esquema_ok"):
        _asegurar_columnas(get_engine())
        st.session_state["_esquema_ok"] = True


def condiciones_texto(a) -> str:
    """Condición principal + otras condiciones registradas (si las hay)."""
    otras = getattr(a, "otras_condiciones", None)
    return f"{a.condicion} · {otras.strip()}" if isinstance(otras, str) and otras.strip() else str(a.condicion)


@st.cache_resource
def get_engine():
    url = db_url()
    args = {}
    if url.startswith("postgresql"):
        args = {"connect_timeout": 5}
        if os.getenv("DB_SSLMODE"):
            args["sslmode"] = os.environ["DB_SSLMODE"]      # en producción: require / verify-full
    eng = create_engine(url, pool_pre_ping=True, pool_recycle=1800, connect_args=args)
    _asegurar_columnas(eng)
    return eng


def con_reintentos(fn, intentos=3):
    """Disponibilidad: reintenta ante cortes breves de la base de datos."""
    for i in range(intentos):
        try:
            return fn()
        except OperationalError:
            if i == intentos - 1:
                raise
            time.sleep(0.5 * (i + 1))


@st.cache_data(ttl=30, show_spinner=False)
def load(name: str) -> pd.DataFrame:
    df = con_reintentos(lambda: pd.read_sql(select(metadata.tables[name]), get_engine()))
    for col in DATE_COLS.get(name, []):
        df[col] = pd.to_datetime(df[col])
    return df


def _registrar(accion, name, entidad_id, vals):
    if name in SIN_AUDITORIA:
        return
    from seguridad import auditar
    campos = ", ".join(f"{k}={v}" if k in VALORES_REGISTRABLES else k for k, v in vals.items())
    auditar(accion, name, entidad_id, campos[:290])


def insert_row(name: str, **vals):
    def op():
        with get_engine().begin() as conn:
            return conn.execute(insert(metadata.tables[name]).values(**vals)).inserted_primary_key[0]
    pk = con_reintentos(op)
    st.cache_data.clear()
    _registrar("CREAR", name, pk, vals)
    return pk


def insert_many(name: str, rows: list):
    def op():
        with get_engine().begin() as conn:
            conn.execute(insert(metadata.tables[name]), rows)
    con_reintentos(op)
    st.cache_data.clear()
    _registrar("CREAR_LOTE", name, "", {"filas": len(rows)})


def update_row(name: str, row_id: int, **vals):
    t = metadata.tables[name]
    def op():
        with get_engine().begin() as conn:
            conn.execute(update(t).where(t.c.id == int(row_id)).values(**vals))
    con_reintentos(op)
    st.cache_data.clear()
    _registrar("MODIFICAR", name, row_id, vals)


# ------------------------------------------------------------------
# Consultas compuestas
# ------------------------------------------------------------------
def with_alcaldia(df: pd.DataFrame) -> pd.DataFrame:
    al = load("alcaldias")[["id", "nombre"]].rename(
        columns={"id": "alcaldia_id", "nombre": "alcaldia"})
    return df.merge(al, on="alcaldia_id", how="left")


def solicitudes_full() -> pd.DataFrame:
    from seguridad import permitidos_adultos
    s = load("solicitudes")
    s = s[s.adulto_id.isin(permitidos_adultos())]
    a = with_alcaldia(load("adultos"))[
        ["id", "nombre", "alcaldia", "condicion", "lat", "lon"]].rename(
        columns={"id": "adulto_id", "nombre": "adulto",
                 "lat": "a_lat", "lon": "a_lon"})
    c = load("cuidadores")[["id", "nombre"]].rename(
        columns={"id": "cuidador_id", "nombre": "cuidador"})
    return s.merge(a, on="adulto_id", how="left").merge(c, on="cuidador_id", how="left")


def adulto_activo() -> pd.Series:
    """Adulto mayor activo, SIEMPRE validado contra los permisos del usuario (mínimo privilegio)."""
    from seguridad import permitidos_adultos
    ad = with_alcaldia(load("adultos"))
    ad = ad[ad.id.isin(permitidos_adultos())]
    if ad.empty:
        st.info("Por ahora no tiene personas asignadas.")
        st.stop()
    row = ad[ad.id == st.session_state.get("adulto_id")]
    return row.iloc[0] if len(row) else ad.iloc[0]


def haversine(lat1, lon1, lat2, lon2):
    """Distancia en km entre puntos (admite arreglos)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi, dl = p2 - p1, np.radians(lon2) - np.radians(lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


def horas_respuesta(sol: pd.DataFrame) -> pd.Series:
    d = sol.dropna(subset=["fecha_asignacion"])
    return (d.fecha_asignacion - d.fecha_solicitud).dt.total_seconds() / 3600


def ultima_lectura() -> pd.DataFrame:
    v = load("signos_vitales").sort_values("fecha")
    return v[v.sistolica.gt(v.diastolica)].groupby("adulto_id").tail(1)


def clasif_presion(s, d):
    if s >= 140 or d >= 90:
        return "Elevada", "bad"
    if s < 90 or d < 60:
        return "Baja", "warn"
    return "Normal", "ok"


def clasif_glucosa(g):
    if g > 140:
        return "Elevada", "bad"
    if g < 70:
        return "Baja", "bad"
    return "Normal", "ok"


CRITERIOS_MATCH = {
    "experiencia": ("Experiencia en cuidados similares", 0.35),
    "costo": ("Costo total aproximado", 0.25),
    "traslado": ("Tiempo de traslado", 0.20),
    "continuidad": ("Continuidad del cuidado", 0.20),
}
HORAS_MATCH = 4


def ranking_cuidadores(adulto, cuid, esp_req, solicitudes, horas=HORAS_MATCH, prioridades=None):
    """Combina calificaciones enteras de 0 a 5 con pesos base y prioridades opcionales."""
    c = cuid[cuid.disponible].copy()
    if c.empty:
        return c
    c["distancia_km"] = haversine(adulto.lat, adulto.lon, c.lat.values, c.lon.values)
    c["costo_total"] = c.tarifa_hora * horas
    c["traslado_min"] = c.distancia_km * 3  # 20 km/h en línea recta
    compatibilidad = c.especialidad.map(lambda esp: compat_especialidad(esp, esp_req)[2])
    c["s_experiencia"] = 5 * (c.experiencia_anios / 10).clip(0, 1) * compatibilidad
    c["s_costo"] = 5 * ((2000 - c.costo_total) / 1800).clip(0, 1)
    c["s_traslado"] = 5 * (1 - c.traslado_min / 60).clip(0, 1)
    previas = solicitudes[solicitudes.adulto_id == adulto.id]
    activos = previas.loc[previas.estatus.isin(["Asignada", "En curso"]), "cuidador_id"]
    concluidos = previas.loc[previas.estatus == "Completada", "cuidador_id"]
    c["s_continuidad"] = np.select([c.id.isin(activos), c.id.isin(concluidos)], [5, 3], default=0)
    pesos = {clave: peso * (prioridades[clave] if prioridades is not None else 1)
             for clave, (_, peso) in CRITERIOS_MATCH.items()}
    total_pesos = sum(pesos.values())
    if not total_pesos:
        raise ValueError("Al menos un criterio debe tener una prioridad mayor que cero.")
    aportes = []
    for criterio, peso in pesos.items():
        nota, aporte = f"s_{criterio}", f"p_{criterio}"
        c[nota] = np.floor(c[nota].fillna(0) + 0.5).astype(int)
        c[aporte] = c[nota] * peso / total_pesos
        aportes.append(aporte)
    c["score"] = c[aportes].sum(axis=1).round(2)
    return c.sort_values(["score", "distancia_km", "id"], ascending=[False, True, True])


def especialidades_cuidador(valor):
    return [esp.strip() for esp in valor.split(";") if esp.strip()] if isinstance(valor, str) else []


def compat_especialidad(esp_cuidador: str, esp_req: str):
    """(etiqueta, tono, puntos 0-1) de qué tan bien encaja la especialidad del cuidador."""
    especialidades = especialidades_cuidador(esp_cuidador)
    if esp_req.casefold() in {esp.casefold() for esp in especialidades}:
        return "Especialidad ideal", "ok", 1.0
    if "Geriatría" in especialidades:
        return "Compatible (geriatría)", "info", 0.7
    return "Especialidad distinta", "warn", 0.3


def explicar_match(adulto, cuidador, solicitudes):
    """Desglose del puntaje del Match Inteligente para un adulto y un cuidador concretos."""
    req = COND_ESP.get(adulto.condicion, "Acompañamiento")
    fila = pd.DataFrame([cuidador]).assign(disponible=True)
    r = ranking_cuidadores(adulto, fila, req, solicitudes).iloc[0]
    etiqueta, tono, _ = compat_especialidad(cuidador["especialidad"], req)
    return dict(requerida=req, etiqueta=etiqueta, tono=tono, distancia=float(r.distancia_km), score=float(r.score),
                partes={k: float(r[f"p_{k}"]) for k in CRITERIOS_MATCH})


# ------------------------------------------------------------------
# Componentes visuales
# ------------------------------------------------------------------
def inject_css():
    st.markdown(f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    html, body, [class*="css"], .stMarkdown, button, input, textarea {{ font-family:'Inter',sans-serif; }}
    /* Cargador de archivos en español */
    [data-testid="stFileUploaderDropzoneInstructions"] > div > span:first-child {{ font-size:0 !important; }}
    [data-testid="stFileUploaderDropzoneInstructions"] > div > span:first-child::after {{ content:"Arrastra y suelta el archivo aquí"; font-size:1rem; }}
    [data-testid="stFileUploaderDropzoneInstructions"] > div > span:last-child {{ font-size:0 !important; }}
    [data-testid="stFileUploaderDropzoneInstructions"] > div > span:last-child::after {{ content:"Límite 5 MB por archivo • PDF"; font-size:0.8rem; }}
    [data-testid="stFileUploaderDropzone"] button {{ font-size:0 !important; }}
    [data-testid="stFileUploaderDropzone"] button::after {{ content:"Buscar archivo"; font-size:1rem; }}
    .stApp {{ background:#F4F7FB; }}
    .block-container {{ padding-top:1.3rem; padding-bottom:3rem; max-width:1280px; }}
    [data-testid="stSidebar"] {{ background:#FFFFFF; border-right:1px solid #E3E9F3; }}
    .stAppDeployButton, footer, #MainMenu, [data-testid="stToolbarActions"], [data-testid="stAppDeployButton"],
    [data-testid="stMainMenu"], [data-testid="stDecoration"], [data-testid="stStatusWidget"],
    [class*="viewerBadge"], [class*="StyledViewerBadge"] {{ display:none !important; visibility:hidden !important; }}
    /* El botón para abrir/cerrar el menú lateral debe seguir visible */
    [data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"], [data-testid="stSidebarCollapseButton"],
    [data-testid="stToolbar"] {{ visibility:visible !important; }}
    h1,h2,h3 {{ color:{NAVY}; letter-spacing:-0.01em; }}
    .vp-header {{ background:linear-gradient(115deg,{NAVY} 0%,{BLUE} 62%,{TEAL} 135%);
        color:#fff; padding:22px 28px; border-radius:16px; margin-bottom:18px;
        box-shadow:0 6px 18px rgba(11,46,107,.18); }}
    .vp-title {{ font-size:1.6rem; font-weight:800; line-height:1.2; }}
    .vp-sub {{ opacity:.9; margin-top:4px; font-size:.98rem; }}
    .vp-kpi {{ background:#fff; border:1px solid #E3E9F3; border-top:4px solid var(--c);
        border-radius:14px; padding:14px 18px; box-shadow:0 1px 4px rgba(16,40,90,.05); height:100%; }}
    .vp-kpi .l {{ color:#5B6B86; font-size:.8rem; font-weight:600; text-transform:uppercase; letter-spacing:.04em; }}
    .vp-kpi .v {{ color:{NAVY}; font-size:1.9rem; font-weight:800; line-height:1.25; }}
    .vp-kpi .s {{ color:#5B6B86; font-size:.82rem; min-height:1.1em; }}
    .vp-card {{ background:#fff; border:1px solid #E3E9F3; border-radius:14px; padding:16px 20px;
        box-shadow:0 1px 4px rgba(16,40,90,.05); }}
    .vp-card h4 {{ margin:0 0 6px 0; color:{NAVY}; }}
    .chip {{ display:inline-block; background:#EAF1FB; color:{NAVY}; border:1px solid #D2E0F5;
        border-radius:999px; padding:4px 14px; margin:3px 6px 3px 0; font-size:.88rem; font-weight:500; }}
    .badge {{ display:inline-block; border-radius:999px; padding:2px 10px; font-size:.78rem; font-weight:700; }}
    .badge.ok {{ background:#E3F5EC; color:#1C7A4F; }}
    .badge.warn {{ background:#FFF2DC; color:#9A6310; }}
    .badge.bad {{ background:#FDE6E6; color:#A52C2C; }}
    .badge.info {{ background:#E6EFFB; color:{BLUE}; }}
    .vp-step {{ background:#fff; border:1px solid #E3E9F3; border-radius:12px; padding:12px 14px; text-align:center; }}
    .vp-step b {{ color:{BLUE}; font-size:1.3rem; }}
    .vp-step span {{ display:block; color:#33415C; font-size:.88rem; }}
    div[data-testid="stMetric"] {{ background:#fff; border:1px solid #E3E9F3; border-radius:12px; padding:10px 14px; }}
    .stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
        border-radius:10px; font-weight:600; }}
    button[kind="primary"], button[kind="primaryFormSubmit"] {{ background:{BLUE}; border-color:{BLUE}; }}
    </style>
    """, unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "", icon: str = ""):
    st.markdown(
        f"<div class='vp-header'><div class='vp-title'>{icon} {title}</div>"
        f"<div class='vp-sub'>{subtitle}</div></div>", unsafe_allow_html=True)


def kpi(label, value, sub="", tone="blue"):
    st.markdown(
        f"<div class='vp-kpi' style='--c:{TONOS[tone]}'><div class='l'>{label}</div>"
        f"<div class='v'>{value}</div><div class='s'>{sub}</div></div>",
        unsafe_allow_html=True)


def kpi_row(items):
    cols = st.columns(len(items))
    for col, it in zip(cols, items):
        with col:
            kpi(*it)


def badge(text, tone="info"):
    return f"<span class='badge {tone}'>{text}</span>"


MESES_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _fechas_es(fig):
    """Eje de fechas en español (Plotly muestra los meses en inglés y con horas fraccionarias)."""
    import pandas as _pd
    xs = []
    for tr in fig.data:
        x = getattr(tr, "x", None)
        if x is None or len(x) == 0:
            continue
        try:
            s = _pd.to_datetime(_pd.Series(x))
        except Exception:
            return
        if getattr(tr, "type", "") in ("bar", "scatter", "scattergl") and s.notna().all() and \
                not _pd.api.types.is_numeric_dtype(_pd.Series(x)):
            xs.append(s)
    if not xs:
        return
    s = _pd.concat(xs)
    dias = s.dt.normalize().drop_duplicates().sort_values()
    mensual = bool((dias.dt.day == 1).all()) and len(dias) > 1
    if len(dias) > 1:
        paso = (dias.iloc[-1] - dias.iloc[0]) / 7          # separación mínima entre etiquetas
        keep = [dias.iloc[0]]
        for d in dias.iloc[1:]:
            if d - keep[-1] >= paso:
                keep.append(d)
        dias = _pd.Series(keep)
    fmt = (lambda d: f"{MESES_ES[d.month - 1]} {d.year}") if mensual else \
          (lambda d: f"{d.day:02d} {MESES_ES[d.month - 1]}")
    kw = dict(tickmode="array", tickangle=0, tickvals=list(dias), ticktext=[fmt(d) for d in dias], hoverformat="%d/%m/%Y")
    if s.dt.normalize().nunique() == 1:
        d0 = s.dt.normalize().iloc[0]
        kw["range"] = [d0 - _pd.Timedelta(days=1), d0 + _pd.Timedelta(days=1)]
    fig.update_xaxes(**kw)


def style_fig(fig, height=340):
    _fechas_es(fig)
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=50, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#33415C"),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=1, xanchor="right", title_text=""),
        colorway=PALETA)
    if fig.layout.title.text:
        fig.update_layout(title_font=dict(size=15, color=NAVY))
    else:
        fig.update_layout(title_text="")
    fig.update_xaxes(gridcolor="#E8EDF5", automargin=True)
    fig.update_yaxes(gridcolor="#E8EDF5")
    return fig


def _a_texto(v):
    if v is None or (isinstance(v, float) and v != v):
        return ""
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def tabla(df, **kw):
    """Tabla con todo el contenido alineado a la izquierda (las columnas numéricas se muestran como texto)."""
    import pandas as _pd
    if isinstance(df, _pd.DataFrame):
        df = df.copy()
        for col in df.columns:
            s = df[col]
            if _pd.api.types.is_numeric_dtype(s) and not _pd.api.types.is_bool_dtype(s):
                df[col] = s.map(_a_texto)
    st.dataframe(df, use_container_width=True, hide_index=True, **kw)


def mapa_base(lat=19.40, lon=-99.14, zoom=11):
    return folium.Map(location=[lat, lon], zoom_start=zoom,
                      tiles="OpenStreetMap", control_scale=True)


def estrellas(x: float) -> str:
    n = int(round(x))
    return "★" * n + "☆" * (5 - n)


# ------------------------------------------------------------------
# Enlace entre páginas: alcaldía en foco compartida + accesos rápidos
# ------------------------------------------------------------------
TODA = "Toda la CDMX"


def foco_alcaldia() -> str:
    return st.session_state.get("alc_foco", TODA)


def selector_alcaldia(opciones, key, label="Alcaldía"):
    """Selectbox que recuerda la alcaldía elegida al cambiar de página del menú."""
    opciones = [TODA] + list(opciones)
    foco = foco_alcaldia()
    st.session_state[key] = foco if foco in opciones else TODA     # re-sincroniza al volver a la página

    def _guardar():
        st.session_state["alc_foco"] = st.session_state[key]
    return st.selectbox(label, opciones, key=key, on_change=_guardar)


def enlaces_rapidos(items):
    """items: [(pagina_id, ruta, etiqueta, icono)] → solo los permitidos para el rol."""
    from seguridad import PAGINAS_POR_ROL, rol
    ok = [i for i in items if i[0] in PAGINAS_POR_ROL[rol()]]
    if not ok:
        return
    st.markdown("**Ir a:**")
    for col, (_, ruta, et, ic) in zip(st.columns(len(ok)), ok):
        col.page_link(ruta, label=et, icon=ic)
