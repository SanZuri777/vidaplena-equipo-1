"""Pruebas automáticas CID. Ejecutar: python tests/test_seguridad.py  (usa SQLite temporal, no toca PostgreSQL)."""
import json, os, sys, tempfile, time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
os.chdir(RAIZ); sys.path.insert(0, str(RAIZ))
tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/t.db"
os.environ["PBKDF2_ITER"] = "2000"
from cryptography.fernet import Fernet
os.environ["FIELD_ENCRYPTION_KEY"] = Fernet.generate_key().decode()

import seed
seed.main(reset=True)
cred = {l.split()[0]: l.split()[1] for l in Path("credenciales_demo.txt").read_text().splitlines()[1:] if l.strip()}
os.remove("credenciales_demo.txt")

from streamlit.testing.v1 import AppTest
from sqlalchemy import text
import core
ok_n = 0
def check(nombre, cond):
    global ok_n
    print(("PASA  " if cond else "FALLA ") + nombre)
    if not cond: sys.exit(1)
    ok_n += 1

def nueva():
    at = AppTest.from_file("app.py", default_timeout=60); at.run(); return at
def login(at, u, p):
    at.text_input[0].set_value(u); at.text_input[1].set_value(p); [b for b in at.button if b.label == "Entrar"][0].click(); at.run(); return at
def aceptar(at, opcional=False):
    at.checkbox[0].check(); at.checkbox[2].check()
    if opcional: at.checkbox[1].check()
    [b for b in at.button if b.label == "Aceptar y continuar"][0].click(); at.run(); at.run(); return at
def sin_error(at): return not at.exception

# --- Confidencialidad
at = nueva(); check("1 Sin sesión se muestra login (no datos)", len(at.text_input) == 2 and not at.sidebar.button)
at = login(nueva(), "coordinacion", "mala"); check("2 Contraseña incorrecta rechazada", any("incorrectos" in e.value for e in at.error))
for _ in range(5): at = login(nueva(), "familiar1", "mala")
at = login(nueva(), "familiar1", cred["familiar1"]); check("3 Bloqueo tras 5 intentos (aun con clave correcta)", any("bloqueada" in e.value for e in at.error))
at = login(nueva(), "coordinacion", cred["coordinacion"])
check("4 Sin consentimiento no se accede a datos (compuerta)", any("tu privacidad" in m.value for m in at.markdown) and not at.sidebar.button)
at.checkbox[0].check(); [b for b in at.button if b.label == "Aceptar y continuar"][0].click(); at.run()
check("5 Consentimiento incompleto rechazado", any("consentimiento" in e.value for e in at.error))
at = aceptar(at); check("6 Tras aceptar entra y no hay errores", sin_error(at) and any("Cerrar sesión" == b.label for b in at.sidebar.button))
eng = core.get_engine()
with eng.connect() as c:
    tel = c.execute(text("SELECT telefono FROM adultos LIMIT 1")).scalar()
    n_cons = c.execute(text("SELECT COUNT(*) FROM consentimientos")).scalar()
check("7 Teléfono almacenado cifrado", tel.startswith("enc:") and len(tel) > 40)
check("8 Consentimiento versionado en BD", n_cons == 1)

# coordinación ve todo
paginas = {"dashboard", "observatorio", "matching", "cuidadores", "auditoria", "estado_sistema", "gestion_arco", "mapa_interactivo"}
for p in sorted(paginas):
    a2 = at; a2.switch_page(f"views/{p}.py"); a2.run()
    check(f"9 Coordinación abre {p} sin error", sin_error(a2))
    if p == "dashboard":
        grafica = json.loads(a2.get("plotly_chart")[1].proto.spec)
        check("9a El título del gráfico circular queda fuera del área de la leyenda",
              any(m.value == "#### Solicitudes por estatus" for m in a2.markdown)
              and grafica["layout"]["title"]["text"] == "" and grafica["layout"]["legend"]["y"] < 0)
    if p == "observatorio":
        graficas = [json.loads(g.proto.spec) for g in a2.get("plotly_chart")]
        check("9b Las gráficas del Observatorio usan solo el encabezado visible",
              bool(graficas) and all(g["layout"]["title"]["text"] == "" for g in graficas))

# familiar: mínimo privilegio
at = login(nueva(), "familiar2", cred["familiar2"]); at = aceptar(at)
check("10 Familiar entra", sin_error(at))
opts = at.sidebar.selectbox[0].options if at.sidebar.selectbox else []
check("11 Familiar solo ve a su adulto mayor", len(opts) == 1)
uf = at.session_state["usuario"]
for p in ("dashboard", "auditoria", "cuidadores", "gestion_arco", "observatorio", "estado_sistema"):
    # defensa en profundidad: aunque alguien abra la vista directamente, la propia vista la bloquea
    v = AppTest.from_file(f"views/{p}.py", default_timeout=60)
    v.session_state["usuario"] = uf; v.session_state["ultima_actividad"] = time.time(); v.run()
    check(f"12 Familiar NO accede a {p} (RBAC en la vista)", any("permiso" in e.value for e in v.error))
v = AppTest.from_file("views/dashboard.py"); v.run()
check("12b Sin sesión la vista tampoco muestra datos", any("permiso" in e.value for e in v.error))
at = login(nueva(), "familiar2", cred["familiar2"]); at = aceptar(at) if at.checkbox else at
at.switch_page("views/solicitudes.py"); at.run()
check("13 Familiar abre solicitudes sin error", sin_error(at))
at.switch_page("views/salud.py"); at.run()
check("14 Familiar ve salud propia sin tabla de alertas globales", sin_error(at) and not any("Alertas del sistema" in m.value for m in at.markdown))
at.switch_page("views/matching.py"); at.run()
elegir = [b for b in at.button if b.label == "Solicitar a este cuidador"]
check("14a Familiar compara cuidadores sin opción de asignar", sin_error(at) and bool(elegir)
      and not any(b.label == "Asignar este cuidador" for b in at.button))
elegir[0].click().run()
next(b for b in at.button if b.label == "Enviar solicitud").click().run()
with eng.connect() as c:
    preferencia = c.execute(text(
        "SELECT id, adulto_id, cuidador_preferido_id, cuidador_id, fecha_asignacion, estatus "
        "FROM solicitudes WHERE cuidador_preferido_id IS NOT NULL"
    )).mappings().one()
check("14b La elección familiar crea solo una preferencia pendiente",
      preferencia["adulto_id"] == uf["adulto_id"] and preferencia["cuidador_preferido_id"]
      and preferencia["estatus"] == "Pendiente" and preferencia["cuidador_id"] is None
      and preferencia["fecha_asignacion"] is None)
otro_intento = login(nueva(), "familiar2", cred["familiar2"])
otro_intento.switch_page("views/matching.py"); otro_intento.run()
otro_intento.button(key=f"asig_{preferencia['cuidador_preferido_id']}").click().run()
next(b for b in otro_intento.button if b.label == "Enviar solicitud").click().run()
check("14c Reintentar el envío no duplica la solicitud",
      any("Ya hay una solicitud pendiente" in w.value for w in otro_intento.warning))

coord = login(nueva(), "coordinacion", cred["coordinacion"])
coord.switch_page("views/solicitudes.py"); coord.run()
next(w for w in coord.selectbox if w.label == "Solicitud").set_value(preferencia["id"]).run()
check("14d Coordinación ve y puede confirmar el cuidador solicitado",
      sin_error(coord) and any("Cuidador solicitado por la familia" in c.value for c in coord.caption)
      and coord.selectbox(key=f"cuidador_sol_{preferencia['id']}").value == preferencia["cuidador_preferido_id"])
coord.selectbox(key=f"estatus_sol_{preferencia['id']}").set_value("Asignada")
next(b for b in coord.button if b.label == "Guardar cambios").click().run()
with eng.connect() as c:
    asignacion = c.execute(text("SELECT cuidador_id, fecha_asignacion, estatus FROM solicitudes WHERE id = :id"),
                           {"id": preferencia["id"]}).one()
check("14e Solo la confirmación de coordinación registra la asignación",
      asignacion.cuidador_id == preferencia["cuidador_preferido_id"] and asignacion.fecha_asignacion
      and asignacion.estatus == "Asignada")

with eng.connect() as c:
    persona = c.execute(text("SELECT id, nombre, alcaldia_id FROM adultos WHERE id = 3")).one()
familia = login(nueva(), "familiar2", cred["familiar2"])
familia.switch_page("views/solicitudes.py"); familia.run()
next(w for w in familia.text_input if w.label == "Nombre completo de la persona adulta mayor").set_value(persona.nombre)
next(w for w in familia.selectbox if w.label == "Alcaldía de la persona").set_value(persona.alcaldia_id)
next(b for b in familia.button if b.label == "Registrar y enviar a coordinación").click().run()
with eng.connect() as c:
    alta = c.execute(text("SELECT id, estatus, adulto_id FROM altas_familiares")).one()
check("14f La familia envía el alta sin acceso anticipado a la ficha",
      alta.estatus == "Pendiente" and alta.adulto_id is None
      and persona.nombre not in familia.sidebar.selectbox[0].options)

revision = login(nueva(), "coordinacion", cred["coordinacion"])
revision.switch_page("views/solicitudes.py"); revision.run()
check("14g Coordinación recibe el alta familiar",
      any(w.label == "Alta pendiente" for w in revision.selectbox))
next(w for w in revision.selectbox if w.label == "Ficha de la persona").set_value(persona.id)
next(w for w in revision.checkbox if w.label.startswith("Verifiqué")).check()
next(b for b in revision.button if b.label == "Aprobar y vincular").click().run()
with eng.connect() as c:
    alta = c.execute(text("SELECT estatus, adulto_id FROM altas_familiares WHERE id=:id"), {"id": alta.id}).one()
check("14h La aprobación vincula la ficha elegida", alta.estatus == "Aprobada" and alta.adulto_id == persona.id)
familia = login(nueva(), "familiar2", cred["familiar2"])
check("14i La familia conserva el primer vínculo y puede seleccionar la nueva persona",
      len(familia.sidebar.selectbox[0].options) == 2 and persona.nombre in familia.sidebar.selectbox[0].options)

# cuidador: solo asignados
at = login(nueva(), "cuidador1", cred["cuidador1"]); at = aceptar(at)
check("15 Cuidador entra", sin_error(at))
v = AppTest.from_file("views/matching.py", default_timeout=60)
v.session_state["usuario"] = at.session_state["usuario"]; v.session_state["ultima_actividad"] = time.time(); v.run()
check("15a Cuidador no accede a Match Inteligente", any("permiso" in e.value for e in v.error))
with eng.connect() as c:
    esperados = c.execute(text("SELECT COUNT(DISTINCT adulto_id) FROM solicitudes WHERE cuidador_id=(SELECT cuidador_id FROM usuarios WHERE username='cuidador1') AND estatus IN ('Asignada','En curso')")).scalar()
check("16 Cuidador solo ve adultos con caso activo asignado", len(at.sidebar.selectbox[0].options) == esperados)

# --- ARCO + consentimiento revocable
at = login(nueva(), "familiar2", cred["familiar2"])
at.switch_page("views/mis_derechos.py"); at.run()
check("17 Mis derechos sin error", sin_error(at))
import seguridad as seg
folio = seg.crear_arco(2 if False else int(eng.connect().execute(text("SELECT id FROM usuarios WHERE username='familiar2'")).scalar()), "Acceso", "Quiero una copia de mis datos")
with eng.connect() as c:
    fl = c.execute(text("SELECT fecha, fecha_limite FROM solicitudes_arco")).first()
check("18 ARCO crea folio y fecha límite", folio.startswith("ARCO-") and str(fl[1]) > str(fl[0])[:10])

# --- Integridad
ok, n, bad = seg.verificar_cadena()
check(f"19 Bitácora encadenada íntegra ({n} registros)", ok and n > 20)
with eng.begin() as c:
    c.execute(text("UPDATE bitacora SET usuario='intruso' WHERE id=5"))
ok, n, bad = seg.verificar_cadena()
check("20 Alteración de un registro detectada", (not ok) and bad == 5)
with eng.begin() as c:
    c.execute(text("UPDATE bitacora SET usuario=(SELECT usuario FROM bitacora WHERE id=4) WHERE id=5"))  # (el original no es recuperable: solo probamos detección)
with eng.begin() as c:
    c.execute(text("DELETE FROM bitacora WHERE id=7"))
ok, n, bad = seg.verificar_cadena()
check("21 Borrado de un registro detectado", not ok)
for sql, nombre in [("INSERT INTO signos_vitales(adulto_id,fecha,sistolica,diastolica,glucosa) VALUES (1,'2026-01-01',999,80,90)", "presión imposible"),
                    ("INSERT INTO solicitudes(adulto_id,fecha_solicitud,estatus,prioridad) VALUES (1,'2026-01-01','Inventado','Alta')", "estatus inválido"),
                    ("UPDATE adultos SET edad=5 WHERE id=1", "edad fuera de rango")]:
    try:
        with eng.begin() as c: c.execute(text(sql))
        rechazado = False
    except Exception:
        rechazado = True
    check(f"22 BD rechaza dato inválido: {nombre}", rechazado)

# --- cifrado / contraseñas / timeout
check("23 Cifrado ida y vuelta", seg.descifrar(seg.cifrar("55 1234 5678")) == "55 1234 5678")
h = seg.hash_password("Abcdef1234"); check("24 Hash PBKDF2 con sal (dos hashes distintos)", h != seg.hash_password("Abcdef1234") and seg.verificar_password("Abcdef1234", h) and not seg.verificar_password("x", h))
check("25 Política de contraseñas", seg.politica_password("corta") and seg.politica_password("abcdefghijkl") and not seg.politica_password("Abcdefghi1"))
at = login(nueva(), "coordinacion", cred["coordinacion"]); at = aceptar(at) if at.checkbox else at
at.session_state["ultima_actividad"] = time.time() - 3600; at.run()
check("26 Sesión expira por inactividad", len(at.text_input) == 2)
with eng.connect() as c:
    check("27 Contraseñas no están en claro", all("$" in r[0] and cred_pw not in r[0] for r in c.execute(text("SELECT password_hash FROM usuarios")) for cred_pw in cred.values()))
# --- cuentas del equipo y saludo
for usr, pw, esperado in [("Dulce Diaz", "Dulce123", "Bienvenida Dulce"), ("Natalia Cruz", "Nat123", "Bienvenida Natalia"), ("Luis Trejo", "Trejo123", "Bienvenido Luis")]:
    at = login(nueva(), usr, pw); at = aceptar(at) if at.checkbox else at
    check(f"28 {usr}: entra y la pantalla principal dice '{esperado}'", sin_error(at) and any(esperado in m.value for m in at.markdown))
print(f"\nTODAS LAS PRUEBAS PASARON ({ok_n})")
