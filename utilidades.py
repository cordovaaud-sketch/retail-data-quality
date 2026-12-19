"""Utilidades comunes del catálogo."""
import json
import os


def guardar_json_seguro(ruta, datos):
    ruta_temporal = ruta + '.tmp'

    with open(ruta_temporal, 'w', encoding='utf-8') as archivo:
        json.dump(datos, archivo, ensure_ascii=False, indent=4)
        archivo.flush()
        os.fsync(archivo.fileno())

    os.replace(ruta_temporal, ruta)

def clave_nombre(nombre):
    return ' '.join(nombre.split()).casefold()


