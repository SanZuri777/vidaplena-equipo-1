"""Alta de cuentas vinculadas de familiar y cuidador en la base de VidaPlena."""
import argparse
from datetime import datetime
from getpass import getpass

from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import ConfigError, db_url, metadata
from seguridad import hash_password, politica_password


def crear_perfil(engine, rol, usuario, nombre, vinculo_id, contrasena):
    usuarios = metadata.tables["usuarios"]
    tabla, campo = {
        "familiar": ("adultos", "adulto_id"),
        "cuidador": ("cuidadores", "cuidador_id"),
    }[rol]
    vinculo = metadata.tables[tabla]
    if motivo := politica_password(contrasena):
        raise ValueError(motivo)

    with engine.begin() as conn:
        if conn.scalar(select(vinculo.c.id).where(vinculo.c.id == vinculo_id)) is None:
            raise ValueError(f"No existe el ID {vinculo_id} en {tabla}.")
        if conn.scalar(select(usuarios.c.id).where(usuarios.c.username == usuario)) is not None:
            raise ValueError("El usuario ya existe.")
        conn.execute(usuarios.insert().values(
            username=usuario, nombre=nombre, password_hash=hash_password(contrasena), rol=rol,
            activo=True, intentos_fallidos=0, creado=datetime.now(), **{campo: vinculo_id},
        ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rol", choices=("familiar", "cuidador"))
    parser.add_argument("usuario")
    parser.add_argument("nombre")
    parser.add_argument("vinculo_id", type=int, help="ID del adulto para familiar o del cuidador para cuidador.")
    args = parser.parse_args()
    usuario, nombre = args.usuario.strip().lower(), args.nombre.strip()
    if not usuario or len(usuario) > 60 or not nombre or len(nombre) > 120 or args.vinculo_id < 1:
        parser.error("Escribe un usuario, un nombre y un ID de vínculo válidos.")

    contrasena = getpass("Contraseña: ")
    if contrasena != getpass("Confirma la contraseña: "):
        parser.error("Las contraseñas no coinciden.")
    try:
        engine = create_engine(db_url())
        crear_perfil(engine, args.rol, usuario, nombre, args.vinculo_id, contrasena)
    except (ConfigError, ValueError) as error:
        parser.error(str(error))
    except IntegrityError:
        parser.error("No se pudo guardar el perfil. Revisa el usuario y el ID del vínculo.")
    except SQLAlchemyError:
        parser.error("No se pudo acceder a la base de datos. Revisa la conexión y el esquema.")
    print(f"Cuenta creada: {usuario} ({args.rol}).")


if __name__ == "__main__":
    main()
