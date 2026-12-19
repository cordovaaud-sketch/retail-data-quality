"""Revisión manual de un ensayo v0.8. Ejecuta py revision.py --help."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
import persistencia as sql
import procesamiento as anterior

CARPETA = Path(__file__).resolve().parent
NOMBRE = "revision_v09.sqlite3"
HISTORIAL = """SELECT fila_id, decision, sku, evidencia, fecha_utc FROM historial ORDER BY fecha_utc, fila_id"""
LISTA = """SELECT id, fila_id, fuente, nombre, motivo, sku_candidato FROM por_revisar
ORDER BY prioridad, id LIMIT 10"""


def preparar(carpeta):
    origen = carpeta / "catalogo.sqlite3"
    destino = carpeta / NOMBRE
    if destino.exists():
        return destino
    if not origen.is_file():
        raise ValueError("No se encontró el ensayo v0.8.")
    with tempfile.TemporaryDirectory(dir=carpeta) as tmp:
        copia = Path(tmp) / NOMBRE
        with closing(sqlite3.connect(origen.as_uri()+"?mode=ro", uri=True)) as fuente, closing(sqlite3.connect(copia)) as db:
            fuente.backup(db)
            # v0.8 guarda pendientes en el orden de entrada. Verificamos cada par.
            ids = db.execute("SELECT id, fuente, nombre, motivo, sku_candidato FROM pendientes ORDER BY id").fetchall()
            filas = db.execute("SELECT fila_id, fuente, nombre, detalle FROM auditoria WHERE estado='REVISAR' ORDER BY fila_id").fetchall()
            pares = []
            for (i, tienda, nombre, motivo, sku), (fila, fuente_fila, nombre_fila, detalle) in zip(ids, filas, strict=True):
                esperado = 'REVISAR | ' + motivo + (' | ' + sku if sku else '')
                if (tienda, nombre, esperado) != (fuente_fila, nombre_fila, detalle):
                    raise ValueError("La auditoría no coincide con los pendientes.")
                pares.append((fila, i))
            db.execute("ALTER TABLE pendientes ADD COLUMN fila_id INTEGER")
            db.executemany("UPDATE pendientes SET fila_id=? WHERE id=?", pares)
            db.executescript("""
            CREATE UNIQUE INDEX origen_unico ON pendientes(fila_id);
            CREATE TABLE historial(
                fila_id INTEGER PRIMARY KEY REFERENCES pendientes(fila_id),
                decision TEXT NOT NULL CHECK(decision IN ('VINCULAR','DESCARTAR')),
                sku TEXT REFERENCES productos(sku),
                evidencia TEXT NOT NULL,
                fecha_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE VIEW por_revisar AS
            SELECT p.*, CASE WHEN a.granel=1 THEN 1 WHEN p.ean IS NULL THEN 2
                WHEN p.sku_candidato IS NOT NULL THEN 3 ELSE 4 END AS prioridad
            FROM pendientes p JOIN auditoria a USING(fila_id)
            WHERE NOT EXISTS (SELECT 1 FROM historial h WHERE h.fila_id=p.fila_id);
            """)
            db.commit()
        copia.rename(destino)
    return destino


def comparar(ruta, fila):
    sql.mostrar(ruta, f"""SELECT o.fila_id, o.fuente, o.nombre, o.marca, o.variante,
        o.contenido, o.unidad, o.ean, a.detalle FROM originales o
        JOIN auditoria a USING(fila_id) WHERE o.fila_id={int(fila)}""")
    sql.mostrar(ruta, f"""SELECT m.sku, m.nombre, m.marca, m.variante, m.contenido, m.unidad, m.ean
        FROM pendientes p JOIN productos m ON m.sku=p.sku_candidato WHERE p.fila_id={int(fila)}""")


def resolver(ruta, fila, accion, nota):
    if not nota.strip():
        raise ValueError("Incluye el motivo de tu decisión con --nota.")
    with closing(sqlite3.connect(ruta)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        caso = db.execute("""SELECT p.sku_candidato, p.motivo, p.ean, m.ean
                     FROM por_revisar p LEFT JOIN productos m ON m.sku=p.sku_candidato
                     WHERE p.fila_id=?""", (fila,)).fetchone()
        if not caso:
            raise ValueError("Fila inexistente o ya resuelta.")
        sku, motivo, ean, ean_maestro = caso
        if accion == "VINCULAR":
            if motivo != "Posible duplicado" or not sku or not ean or ean != ean_maestro:
                raise ValueError("Se requiere un duplicado con SKU candidato y EAN coincidente.")
        else:
            sku = None
        db.execute("INSERT INTO historial(fila_id,decision,sku,evidencia) VALUES(?,?,?,?)",
                   (fila, accion, sku, nota.strip()))


class Pruebas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.origen = anterior.ejecutar(Path(cls.tmp.name))

    def setUp(self):
        carpeta = Path(tempfile.mkdtemp(dir=self.tmp.name))
        (carpeta / "catalogo.sqlite3").write_bytes(self.origen.read_bytes())
        self.ruta = preparar(carpeta)

    def test_cola(self):
        self.assertEqual(len(sql.consultar(self.ruta, LISTA)[1]), 10)
        self.assertEqual(sql.consultar(self.ruta, LISTA)[1][0][4], "SIN EAN")

    def test_vincular(self):
        resolver(self.ruta, 801, "VINCULAR", "Coincide EAN")
        self.assertEqual(sql.consultar(preparar(self.ruta.parent), HISTORIAL)[1][0][2], "SKU-00001")
        self.assertEqual(sql.consultar(self.ruta, "SELECT COUNT(*) FROM por_revisar")[1], [(199,)])
        self.assertEqual(sql.consultar(self.ruta.parent/"catalogo.sqlite3", sql.RESUMEN)[1], [(800,200)])
        with self.assertRaises(ValueError):
            resolver(self.ruta, 801, "VINCULAR", "Repetido")

    def test_ean_incorrecto(self):
        with self.assertRaises(ValueError):
            resolver(self.ruta, 901, "VINCULAR", "Error")

    def test_nota(self):
        with self.assertRaises(ValueError):
            resolver(self.ruta, 801, "DESCARTAR", "  ")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ensayo", help="Nombre de carpeta ensayo_v08_...")
    parser.add_argument("--nota", default="")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--pruebas", action="store_true")
    grupo.add_argument("--ver", type=int, metavar="FILA")
    grupo.add_argument("--vincular", type=int, metavar="FILA")
    grupo.add_argument("--descartar", type=int, metavar="FILA")
    grupo.add_argument("--historial", action="store_true")
    grupo.add_argument("--sql", help="Consulta de lectura")
    args = parser.parse_args()
    if args.pruebas:
        unittest.main(argv=["revision"], verbosity=2)
    ensayos = [p.parent for p in CARPETA.glob("ensayo_v08_*/catalogo.sqlite3")]
    if args.ensayo:
        ensayos = [p for p in ensayos if p.name == args.ensayo]
    if len(ensayos) != 1:
        raise ValueError("Especifica la carpeta con --ensayo. Disponibles: " + ", ".join(p.name for p in ensayos))
    ruta = preparar(ensayos[0])
    print("Ensayo:", ruta.parent.name)
    if args.ver is not None:
        comparar(ruta, args.ver)
    elif args.sql:
        sql.mostrar(ruta, args.sql)
    elif args.historial:
        sql.mostrar(ruta, HISTORIAL)
    else:
        if args.vincular is not None:
            resolver(ruta, args.vincular, "VINCULAR", args.nota)
        elif args.descartar is not None:
            resolver(ruta, args.descartar, "DESCARTAR", args.nota)
        sql.mostrar(ruta, "SELECT COUNT(*) AS pendientes FROM por_revisar")
        sql.mostrar(ruta, LISTA)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error) as error:
        raise SystemExit(str(error))
