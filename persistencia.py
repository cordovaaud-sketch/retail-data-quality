"""SQLite para el catálogo. Ejecuta py persistencia.py --help."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import validacion as anterior

DEMO = Path(__file__).with_name("catalogo_demo.sqlite3")
REAL = Path(__file__).with_name("catalogo_local.sqlite3")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS productos (
    sku TEXT PRIMARY KEY NOT NULL,
    nombre TEXT NOT NULL,
    marca TEXT NOT NULL,
    categoria TEXT NOT NULL,
    subcategoria TEXT NOT NULL,
    variante TEXT NOT NULL,
    contenido NUMERIC NOT NULL CHECK(contenido > 0),
    unidad TEXT NOT NULL,
    granel INTEGER NOT NULL CHECK(granel IN (0,1)),
    fuente TEXT NOT NULL,
    ean TEXT UNIQUE,
    CHECK(granel = 1 OR ean IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS pendientes (
    id INTEGER PRIMARY KEY,
    fuente TEXT NOT NULL,
    nombre TEXT NOT NULL,
    ean TEXT,
    motivo TEXT NOT NULL,
    sku_candidato TEXT REFERENCES productos(sku),
    fila_json TEXT NOT NULL,
    creado TEXT DEFAULT CURRENT_TIMESTAMP
);
"""
RESUMEN = """SELECT (SELECT COUNT(*) FROM productos) AS maestros,
                    (SELECT COUNT(*) FROM pendientes) AS pendientes"""
REVISION = """SELECT r.id, r.fuente, r.motivo, p.sku, p.variante
FROM pendientes AS r
LEFT JOIN productos AS p ON p.sku = r.sku_candidato
ORDER BY r.id"""


def ejemplos():
    datos = anterior.nuevo()
    for fila in anterior.ejemplos():
        anterior.registrar(datos, fila)
    return datos


def guardar(db, datos):
    for p in datos["productos"]:
        if p["ean"] and anterior.estado_ean(p["ean"]) != "CONTROL OK":
            raise ValueError("EAN incorrecto en producto maestro " + p["sku"])
        # NULL permite varios productos sin EAN. TEXT conserva los ceros iniciales.
        db.execute("""INSERT INTO productos
            (sku,nombre,marca,categoria,subcategoria,variante,contenido,
             unidad,granel,fuente,ean) VALUES
            (:sku,:nombre,:marca,:categoria,:subcategoria,:variante,:contenido,
             :unidad,:granel,:fuente,:ean)""", dict(p, ean=p["ean"] or None))
    for caso in datos["pendientes"]:
        fila = caso["fila"]
        # La versión 0.6 incluye el SKU sugerido al final del motivo.
        motivo, separador, codigo = caso["motivo"].partition(" | ")
        candidato = codigo if separador and codigo.startswith("SKU-") else None
        db.execute("""INSERT INTO pendientes
            (fuente,nombre,ean,motivo,sku_candidato,fila_json)
            VALUES (?,?,?,?,?,?)""",
            (fila["fuente"], fila["nombre"], fila["ean"] or None,
             motivo if candidato else caso["motivo"], candidato,
             json.dumps(fila, ensure_ascii=False)))


def importar(ruta, datos):
    """Carga inicial en una sola transacción. No sobrescribe bases con registros."""
    with closing(sqlite3.connect(ruta)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(ESQUEMA)
        with db:
            db.execute("BEGIN IMMEDIATE")
            if any(db.execute(RESUMEN).fetchone()):
                return False
            guardar(db, datos)
            return True


def consultar(ruta, sql):
    if not ruta.is_file():
        raise ValueError("Primero ejecuta --demo o --importar según la base elegida.")
    with closing(sqlite3.connect(ruta.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only = ON")
        if sql.strip().split(maxsplit=1)[0:1] == [] or sql.split()[0].upper() not in ("SELECT", "WITH"):
            raise ValueError("Escribe una consulta SELECT o WITH.")
        cursor = db.execute(sql)
        return [c[0] for c in cursor.description], cursor.fetchmany(101)


def mostrar(ruta, sql):
    columnas, filas = consultar(ruta, sql)
    print(" | ".join(columnas))
    for fila in filas[:100]:
        print(" | ".join("-" if x is None else str(x) for x in fila))
    if len(filas) > 100:
        print("Se muestran las primeras 100 filas.")


class PruebasSQL(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "prueba con espacios.sqlite3"
        self.assertTrue(importar(self.ruta, ejemplos()))

    def test_persistencia(self):
        self.assertEqual(consultar(self.ruta, RESUMEN)[1], [(3, 2)])

    def test_repetir(self):
        self.assertFalse(importar(self.ruta, ejemplos()))
        self.test_persistencia()

    def test_filtro(self):
        sql = "SELECT nombre FROM productos WHERE ean IS NULL"
        self.assertEqual(consultar(self.ruta, sql)[1], [("Tomate",)])

    def test_relacion(self):
        filas = consultar(self.ruta, REVISION)[1]
        self.assertEqual([f[3] for f in filas], ["SKU-00001", None])

    def test_transaccion(self):
        datos = ejemplos()
        datos["productos"].append(datos["productos"][0])
        otra = self.ruta.with_name("otra.sqlite3")
        with self.assertRaises(sqlite3.IntegrityError):
            importar(otra, datos)
        self.assertEqual(consultar(otra, RESUMEN)[1], [(0, 0)])

    def test_solo_lectura(self):
        with self.assertRaises(ValueError):
            consultar(self.ruta, "DELETE FROM productos")
        self.test_persistencia()

    def test_agrupacion(self):
        sql = "SELECT categoria, COUNT(*) FROM productos GROUP BY categoria ORDER BY categoria"
        self.assertEqual(consultar(self.ruta, sql)[1], [("Bebidas", 2), ("Frescos", 1)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--demo", action="store_true", help="Guardar los 5 ejemplos de la v0.6")
    grupo.add_argument("--importar", action="store_true", help="Copiar una sola vez el JSON local de v0.6")
    grupo.add_argument("--pruebas", action="store_true", help="Probar con bases temporales")
    grupo.add_argument("--sql", help="Consulta de lectura sobre la demo o con --local")
    parser.add_argument("--local", action="store_true", help="Consultar la base importada")
    args = parser.parse_args()
    if args.pruebas:
        unittest.main(argv=["persistencia"], verbosity=2)
    if args.local and args.demo:
        parser.error("La demo y la base local están separadas.")
    ruta = REAL if args.local or args.importar else DEMO
    if args.demo or args.importar:
        datos = ejemplos() if args.demo else json.loads(anterior.RUTA.read_text(encoding="utf-8"))
        print("Carga completada." if importar(ruta, datos) else "Base con datos. Se conservó sin cambios.")
    print("Base:", ruta.name)
    if args.sql is not None:
        mostrar(ruta, args.sql)
    else:
        mostrar(ruta, RESUMEN)
        mostrar(ruta, REVISION)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sqlite3.Error, KeyError, TypeError) as error:
        raise SystemExit(f"No se pudo completar la operación: {error}")
