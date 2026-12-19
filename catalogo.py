"""Catálogo maestro v0.5. Requiere utilidades.py en la misma carpeta.
py catalogo.py --demo      Ejemplo en memoria
py catalogo.py --pruebas   Pruebas automáticas
py catalogo.py             Catálogo local independiente del inventario
"""
import argparse
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
import unittest
from utilidades import clave_nombre, guardar_json_seguro

RUTA = Path(__file__).with_name("catalogo.json")
# Categoría -> subcategoría -> unidades de contenido admitidas
JERARQUIA = {
    "Bebidas": {"Gaseosas": ("ml", "l"), "Jugos": ("ml", "l")},
    "Frescos": {"Verduras": ("g", "kg"), "Frutas": ("g", "kg")},
    "Panadería": {"Panes": ("g", "kg", "un")},
    "Despensa": {"Abarrotes": ("g", "kg", "un")},
}


def limpiar(texto):
    return " ".join(texto.split())


def medida(valor, unidad):
    """Usar gramos y mililitros para poder comparar formatos equivalentes."""
    try:
        numero = Decimal(valor.strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError("Contenido inválido.") from None
    if not numero.is_finite() or not 0 < numero <= 10**9:
        raise ValueError("Contenido fuera de rango.")
    if unidad in ("kg", "l"):
        numero *= 1000
        unidad = {"kg": "g", "l": "ml"}[unidad]
    if unidad == "un" and numero != int(numero):
        raise ValueError("Las unidades deben ser enteras.")
    if numero.as_tuple().exponent < -6:
        raise ValueError("Demasiados decimales.")
    return format(numero.normalize(), "f"), unidad


def ficha(nombre, marca, categoria, subcategoria, variante, contenido, unidad,
          granel, fuente, ean=""):
    nombre, marca, variante, fuente, ean = map(
        limpiar, (nombre, marca, variante, fuente, ean))
    unidad = clave_nombre(unidad)
    if not nombre or not fuente:
        raise ValueError("Se requieren nombre y fuente.")
    if unidad not in JERARQUIA.get(categoria, {}).get(subcategoria, ()):
        raise ValueError("Revisa la categoría, subcategoría y unidad.")
    if granel and unidad not in ("kg", "g"):
        raise ValueError("En esta versión el granel se vende por peso.")
    if not granel and not marca:
        raise ValueError("Indica la marca o escribe 'Sin marca'.")
    if granel:
        # Se compara el producto por kg, sin importar el peso de cada venta.
        cantidad, unidad = "1", "kg"
    else:
        cantidad, unidad = medida(contenido, unidad)
    return dict(nombre=nombre, marca=marca, categoria=categoria,
                subcategoria=subcategoria, variante=variante, contenido=cantidad,
                unidad=unidad, granel=granel, fuente=fuente, ean=ean)


def identidad(p):
    campos = ("nombre", "marca", "categoria", "subcategoria",
              "variante", "contenido", "unidad")
    return tuple(clave_nombre(p[c]) for c in campos) + (p["granel"],)


def agregar(catalogo, producto):
    """No fusionar automáticamente fichas que puedan ser distintas."""
    for anterior in catalogo:
        mismo_ean = producto["ean"] and producto["ean"] == anterior["ean"]
        if mismo_ean or identidad(anterior) == identidad(producto):
            return "REVISAR", anterior["sku"]
    # El catálogo solo admite altas. El SKU se conserva al guardar y recargar.
    siguiente = max((int(p["sku"][4:]) for p in catalogo), default=0) + 1
    sku = f"SKU-{siguiente:05d}"
    catalogo.append(dict(producto, sku=sku))
    return "ALTA", sku


def mostrar(catalogo):
    for p in catalogo:
        etiqueta = " ".join(filter(None, (p["marca"], p["nombre"], p["variante"])))
        formato = "a granel por kg" if p["granel"] else f"{p['contenido']} {p['unidad']}"
        print(f"{p['sku']} | {etiqueta} | {formato} | "
              f"{p['categoria']} > {p['subcategoria']} | {p['fuente']} | "
              f"EAN sin validar: {p['ean'] or '-'}")
    print(f"Productos maestros: {len(catalogo)}")


def ejemplos():
    # Datos ficticios. El nombre base se guarda separado de marca y variante.
    return [
        ficha("Cola", "Sur", "Bebidas", "Gaseosas", "Original", "1,5", "l", False, "Tienda A"),
        ficha(" COLA ", "sur", "Bebidas", "Gaseosas", "original", "1500", "ml", False, "Tienda B"),
        ficha("Cola", "Sur", "Bebidas", "Gaseosas", "Zero", "1500", "ml", False, "Tienda B"),
        ficha("Cola", "Sur", "Bebidas", "Gaseosas", "Original", "2", "l", False, "Tienda A"),
        ficha("Tomate", "", "Frescos", "Verduras", "Limachino", "", "kg", True, "Feria"),
    ]


def demo():
    catalogo = []
    for i, p in enumerate(ejemplos(), 1):
        estado, sku = agregar(catalogo, p)
        print(f"Fila {i} ({p['fuente']}): {estado} {sku}")
    mostrar(catalogo)
    print("Demostración en memoria. No se guardaron archivos.")


def elegir(opciones):
    opciones = list(opciones)
    for n, opcion in enumerate(opciones, 1):
        print(n, opcion)
    n = int(input("Selecciona un número: "))
    if not 1 <= n <= len(opciones):
        raise ValueError("Opción fuera de rango.")
    return opciones[n - 1]


def capturar():
    categoria = elegir(JERARQUIA)
    sub = elegir(JERARQUIA[categoria])
    unidades = JERARQUIA[categoria][sub]
    granel = "kg" in unidades and elegir(["Envasado o unidad", "Granel"]) == "Granel"
    nombre = input("Nombre base sin marca ni tamaño: ")
    marca = input("Marca (opcional a granel): ")
    variante = input("Variante o variedad (opcional): ")
    unidad = "kg" if granel else elegir(unidades)
    cantidad = "" if granel else input(f"Contenido en {unidad}: ")
    fuente = input("Fuente o tienda: ")
    ean = input("EAN opcional, aún sin validación: ")
    return ficha(nombre, marca, categoria, sub, variante, cantidad, unidad, granel, fuente, ean)


def menu():
    catalogo = json.loads(RUTA.read_text(encoding="utf-8")) if RUTA.exists() else []
    while True:
        print("\n1. Ver catálogo   2. Agregar   3. Demo aislada   0. Salir")
        opcion = input("Opción: ").strip()
        if opcion == "0":
            return
        if opcion == "1":
            mostrar(catalogo)
        elif opcion == "2":
            try:
                producto = capturar()
            except ValueError as error:
                print(error)
                continue
            estado, sku = agregar(catalogo, producto)
            if estado == "ALTA":
                guardar_json_seguro(str(RUTA), catalogo)
                print("Producto guardado con código", sku)
            else:
                print("Posible duplicado o conflicto con", sku, "Revisar. No se guardó la fila.")
        elif opcion == "3":
            demo()


class PruebasCatalogo(unittest.TestCase):
    def test_equivalencia(self):
        a, b = ejemplos()[:2]
        self.assertEqual(identidad(a), identidad(b))
        self.assertEqual(a["contenido"], "1500")

    def test_variantes(self):
        catalogo = []
        estados = [agregar(catalogo, p)[0] for p in ejemplos()]
        self.assertEqual(estados, ["ALTA", "REVISAR", "ALTA", "ALTA", "ALTA"])
        self.assertEqual(len({p["sku"] for p in catalogo}), 4)

    def test_granel(self):
        p = ejemplos()[-1]
        self.assertEqual((p["contenido"], p["unidad"], p["ean"]), ("1", "kg", ""))

    def test_ean_compartido(self):
        catalogo = []
        for p in ejemplos()[::2]:
            agregar(catalogo, dict(p, ean="0012345678905"))
        self.assertEqual(len(catalogo), 1)
        self.assertEqual(catalogo[0]["ean"][0], "0")

    def test_unidad_incompatible(self):
        with self.assertRaises(ValueError):
            ficha(**dict(ejemplos()[0], unidad="kg"))

    def test_sin_fuente(self):
        with self.assertRaises(ValueError):
            ficha(**dict(ejemplos()[0], fuente="  "))

    def test_contenido(self):
        self.assertEqual(medida("0,5", "kg"), ("500", "g"))
        for valor in ["0", "-1", "texto", "NaN", "1.5"]:
            with self.assertRaises(ValueError):
                medida(valor, "un")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modos = parser.add_mutually_exclusive_group()
    modos.add_argument("--pruebas", action="store_true")
    modos.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.pruebas:
        unittest.main(argv=["catalogo"], verbosity=2)
    elif args.demo:
        demo()
    else:
        menu()
