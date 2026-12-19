"""Práctica con Pandas y SQLite. Los datos de la demo son ficticios."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
try:
    import pandas as pd
except ImportError:
    raise SystemExit("Instala Pandas con py -m pip install pandas")

import catalogo as base
import validacion as reglas
import persistencia as sql

CARPETA = Path(__file__).resolve().parent


def simular():
    filas = []
    for i in range(800):
        cuerpo = f"02{i:010d}"
        codigo = cuerpo + reglas.digito_control(cuerpo)
        granel = i % 4 == 3
        filas.append(dict(
            nombre="Tomate" if granel else "  Cola   ",
            marca="" if granel else f"Sur {i // 4 + 1}",
            categoria=" frescos " if granel else "BEBIDAS",
            subcategoria="verduras" if granel else "GASEOSAS",
            variante=f"Variedad {i//4 + 1}" if granel else ("Zero" if i%4 == 1 else "Original"),
            contenido="" if granel else ("2" if i%4 == 2 else "1,5"),
            unidad="KG" if granel else " Litros ",
            granel="si" if granel else "no", fuente=f"Tienda {1+i%5}",
            ean="" if granel else codigo))
    for i in range(100):
        p = filas[i*4]
        filas.append(dict(p, nombre="COLA", contenido="1500", unidad="ml", fuente="Tienda 6"))
    for i in range(50):
        p = filas[i*4]
        codigo = p["ean"]
        mal = codigo[:-1] + str((int(codigo[-1])+1) % 10)
        filas.append(dict(p, ean=mal, fuente="Tienda 7"))
        filas.append(dict(p, ean="", fuente="Tienda 8"))
    return pd.DataFrame(filas)


def limpiar(bruto):
    # Mantener el original para poder explicar cada cambio.
    df = bruto.copy().fillna("").astype("string")
    for columna in df:
        df[columna] = df[columna].str.strip().str.replace(r"\s+", " ", regex=True)
    for columna in ("categoria", "subcategoria"):
        df[columna] = df[columna].str.capitalize()
    df["unidad"] = df["unidad"].str.lower().replace(
        {"litros":"l", "litro":"l", "lt":"l", "kilo":"kg", "kilos":"kg"})
    df["contenido"] = df["contenido"].str.replace(",", ".", regex=False)
    df["granel"] = df["granel"].str.lower()
    return df


def procesar(bruto):
    datos = reglas.nuevo()
    auditoria = []
    for numero, fila in enumerate(limpiar(bruto).to_dict("records"), 1):
        try:
            if fila["granel"] not in ("si", "sí", "no"):
                raise ValueError("Indicar si el producto es a granel")
            fila["granel"] = fila["granel"] != "no"
            ficha = base.ficha(**fila)
        except ValueError as error:
            motivo = str(error)
            datos["pendientes"].append(dict(fila=fila, motivo=motivo))
            resultado = "REVISAR | " + motivo
        else:
            resultado = reglas.registrar(datos, ficha)
            fila = ficha
        estado = "ALTA" if resultado.startswith("ALTA ") else "REVISAR"
        auditoria.append(dict(fila_id=numero, **fila, estado=estado, detalle=resultado))
    return datos, pd.DataFrame(auditoria)


def ejecutar(destino):
    # Una carpeta nueva en cada ejecución evita sobrescribir ensayos anteriores.
    destino = Path(tempfile.mkdtemp(prefix="ensayo_v08_", dir=destino))
    origen = destino / "original.csv"
    simular().to_csv(origen, index=False, sep=";", encoding="utf-8-sig")
    # Leer EAN como texto preserva los ceros iniciales.
    bruto = pd.read_csv(origen, dtype=str, keep_default_na=False, sep=";", encoding="utf-8-sig")
    datos, informe = procesar(bruto)
    informe.to_csv(destino / "resultado.csv", index=False, sep=";", encoding="utf-8-sig")
    ruta = destino / "catalogo.sqlite3"
    sql.importar(ruta, datos)
    with closing(sqlite3.connect(ruta)) as db:
        bruto.index += 1
        bruto.to_sql("originales", db, index_label="fila_id")
        informe.to_sql("auditoria", db, index=False)
    return ruta


class Pruebas(unittest.TestCase):
    def test_limpieza(self):
        bruto = simular()
        limpio = limpiar(bruto)
        self.assertEqual(limpio.iloc[0]["unidad"], "l")
        self.assertEqual(bruto.iloc[0]["unidad"], " Litros ")

    def test_homologacion(self):
        datos, informe = procesar(simular().iloc[[0, 800]])
        self.assertEqual(len(datos["productos"]), 1)
        self.assertEqual(informe["contenido"].tolist(), ["1500","1500"])
        self.assertIn("Posible duplicado", informe.iloc[1]["detalle"])

    def test_granel(self):
        datos, _ = procesar(simular().iloc[[3]])
        self.assertTrue(datos["productos"][0]["granel"])

    def test_rechazo(self):
        datos, _ = procesar(simular().iloc[[900,901]])
        self.assertEqual([p["motivo"] for p in datos["pendientes"]],
                         ["DIGITO INCORRECTO", "SIN EAN"])

    def test_sql(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = ejecutar(carpeta)
            self.assertEqual(sql.consultar(ruta, sql.RESUMEN)[1], [(800,200)])
            self.assertEqual(sql.consultar(ruta, "SELECT count(*) FROM originales JOIN auditoria USING(fila_id)")[1], [(1000,)])
            self.assertTrue(sql.consultar(ruta, "SELECT ean FROM productos WHERE sku='SKU-00001'")[1][0][0].startswith("0"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--pruebas", action="store_true")
    grupo.add_argument("--demo", action="store_true")
    grupo.add_argument("--sql", help="Consulta de lectura sobre el ensayo más reciente")
    args = parser.parse_args()
    if args.pruebas:
        unittest.main(argv=["procesamiento"], verbosity=2)
    elif args.demo:
        ruta = ejecutar(CARPETA)
        print("Resultados:", ruta.parent)
        sql.mostrar(ruta, sql.RESUMEN)
        sql.mostrar(ruta, "SELECT motivo, COUNT(*) AS cantidad FROM pendientes GROUP BY motivo ORDER BY cantidad DESC")
    else:
        rutas = list(CARPETA.glob("ensayo_v08_*/catalogo.sqlite3"))
        if not rutas:
            raise SystemExit("Primero ejecuta py procesamiento.py --demo")
        ruta = max(rutas, key=lambda p: p.stat().st_mtime_ns)
        try:
            sql.mostrar(ruta, args.sql)
        except (sqlite3.Error, ValueError) as error:
            raise SystemExit(f"Revisa la consulta: {error}")
