"""Catálogo 0.6. Ejecutar con py validacion.py --demo o --pruebas.
Mantener catalogo.py y utilidades.py en esta misma carpeta.
"""
import argparse
import json
from pathlib import Path
import unittest

import catalogo as base

RUTA = Path(__file__).with_name("validacion.json")


def digito_control(cuerpo):
    """GS1 módulo 10. El cuerpo excluye el dígito de control."""
    if (not isinstance(cuerpo, str) or len(cuerpo) not in (7, 12)
            or not cuerpo.isascii() or not cuerpo.isdigit()):
        raise ValueError("El cuerpo debe contener 7 o 12 dígitos.")
    suma = 0
    for posicion, cifra in enumerate(reversed(cuerpo)):
        peso = 3 if posicion % 2 == 0 else 1
        suma += int(cifra) * peso
    return str((-suma) % 10)


def estado_ean(ean):
    """El código se conserva como texto para no perder ceros iniciales."""
    if not isinstance(ean, str):
        return "FORMATO INVALIDO"
    ean = ean.strip()
    if not ean:
        return "SIN EAN"
    if len(ean) not in (8, 13) or not ean.isascii() or not ean.isdigit():
        return "FORMATO INVALIDO"
    if digito_control(ean[:-1]) != ean[-1]:
        return "DIGITO INCORRECTO"
    return "CONTROL OK"


def nuevo():
    return {"productos": [], "pendientes": []}


def registrar(datos, producto):
    """Regla del proyecto: aceptar granel sin EAN y revisar envasados sin EAN."""
    p = producto.copy()
    if isinstance(p["ean"], str):
        p["ean"] = p["ean"].strip()
    estado = estado_ean(p["ean"])
    motivo = estado
    if estado == "CONTROL OK" or (estado == "SIN EAN" and p["granel"]):
        resultado, sku = base.agregar(datos["productos"], p)
        if resultado == "ALTA":
            return f"ALTA {sku} | {estado}"
        anterior = next(x for x in datos["productos"] if x["sku"] == sku)
        if base.identidad(anterior) != base.identidad(p):
            motivo = f"EAN compartido con atributos distintos | {sku}"
        else:
            motivo = f"Posible duplicado | {sku}"
    datos["pendientes"].append({"fila": p, "motivo": motivo})
    return f"REVISAR | {motivo}"


def listar(datos):
    for p in datos["productos"]:
        print(p["sku"], p["nombre"], p["variante"], p["contenido"], p["unidad"],
              p["ean"] or "sin EAN", p["fuente"], sep=" | ")
    for caso in datos["pendientes"]:
        p = caso["fila"]
        print("REVISAR", p["fuente"], p["nombre"], p["variante"],
              p["ean"] or "-", caso["motivo"], sep=" | ")
    print(f"Productos maestros: {len(datos['productos'])} | Pendientes: {len(datos['pendientes'])}")


def ejemplos():
    a, b, c, d, tomate = base.ejemplos()
    # Códigos de prueba. Sin asociación comercial con los productos ficticios.
    return [dict(a, ean="4006381333931"), dict(b, ean="4006381333931"),
            dict(c, ean="96385074"), dict(d, ean="4006381333932"), tomate]


def demo():
    datos = nuevo()
    for i, p in enumerate(ejemplos(), 1):
        print(f"Fila {i}: {registrar(datos, p)}")
    listar(datos)
    print("Demo en memoria. No se guardaron archivos.")


def menu():
    datos = json.loads(RUTA.read_text(encoding="utf-8")) if RUTA.exists() else nuevo()
    while True:
        print("\n1. Validar EAN   2. Ver registros   3. Registrar   4. Demo   0. Salir")
        opcion = input("Opción: ").strip()
        if opcion == "0":
            return
        if opcion == "1":
            print(estado_ean(input("EAN de 8 o 13 dígitos: ")))
        elif opcion == "2":
            listar(datos)
        elif opcion == "3":
            print("El EAN se comprobará después de capturar la ficha.")
            try:
                p = base.capturar()
            except ValueError as error:
                print(error)
                continue
            mensaje = registrar(datos, p)
            base.guardar_json_seguro(str(RUTA), datos)
            print(mensaje)
        elif opcion == "4":
            demo()


class PruebasEAN(unittest.TestCase):
    def test_ean13(self):
        self.assertEqual(estado_ean("4006381333931"), "CONTROL OK")

    def test_ean8(self):
        self.assertEqual(estado_ean("96385074"), "CONTROL OK")

    def test_cero_inicial(self):
        datos = nuevo()
        registrar(datos, dict(ejemplos()[0], ean="0012345678905"))
        self.assertEqual(datos["productos"][0]["ean"], "0012345678905")

    def test_control_cero(self):
        self.assertEqual(digito_control("123456789018"), "0")

    def test_formato(self):
        for valor in ("123", "1234567X", "123 4567", 96385074, "１２３４５６７８"):
            self.assertEqual(estado_ean(valor), "FORMATO INVALIDO")

    def test_error_de_un_digito(self):
        self.assertEqual(estado_ean("4006381333932"), "DIGITO INCORRECTO")

    def test_granel_y_envasado(self):
        datos = nuevo()
        registrar(datos, ejemplos()[-1])
        registrar(datos, dict(ejemplos()[0], ean=""))
        self.assertEqual(datos["productos"][0]["nombre"], "Tomate")
        self.assertEqual(datos["pendientes"][0]["motivo"], "SIN EAN")

    def test_conflicto(self):
        datos = nuevo()
        p = ejemplos()[0]
        registrar(datos, p)
        registrar(datos, dict(p, variante="Zero"))
        self.assertIn("atributos distintos", datos["pendientes"][0]["motivo"])
        self.assertEqual(len(datos["productos"]), 1)

    def test_demo(self):
        datos = nuevo()
        for p in ejemplos():
            registrar(datos, p)
        self.assertEqual(len(datos["productos"]), 3)
        self.assertEqual(len(datos["pendientes"]), 2)
        self.assertEqual(datos["pendientes"][1]["fila"]["ean"], "4006381333932")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--demo", action="store_true")
    grupo.add_argument("--pruebas", action="store_true")
    args = parser.parse_args()
    if args.pruebas:
        unittest.main(argv=["validacion"], verbosity=2)
    elif args.demo:
        demo()
    else:
        menu()
