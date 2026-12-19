"""Panel de calidad para los ensayos generados por procesamiento."""
from contextlib import closing
from difflib import SequenceMatcher
from pathlib import Path
import sqlite3
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Almacén · Calidad de datos", page_icon="▦", layout="wide")
try:
    import revision as revision
except ModuleNotFoundError as error:
    st.error(f"Falta el módulo {error.name}. Reúne los archivos del proyecto en la misma carpeta.")
    st.stop()

ROOT = Path(__file__).resolve().parent
st.markdown("""<style>
.block-container{padding-top:3.6rem;max-width:1280px}
[data-testid="stMetric"]{border:1px solid #83999d55;border-radius:14px;padding:14px 18px}
[data-testid="stMetricValue"]{font-size:1.85rem;font-weight:650}
.marca{font-size:12px;color:#138476;font-weight:750;letter-spacing:.16em;margin-bottom:.5rem}
</style>""", unsafe_allow_html=True)
st.sidebar.markdown('<div class="marca">ALMACÉN &nbsp; / &nbsp; 1.0</div>', unsafe_allow_html=True)
vista = st.sidebar.radio("Sección", ["Resumen","Revisión","Catálogo","Historial"])
st.sidebar.divider()
carpetas = sorted([p.parent for p in ROOT.glob("ensayo_v08_*/catalogo.sqlite3")],
                   key=lambda p:(p/"catalogo.sqlite3").stat().st_mtime, reverse=True)
if st.sidebar.button("Generar otro ensayo" if carpetas else "Crear demostración"):
    with st.spinner("Procesando 1.000 registros ficticios…"):
        creada = revision.anterior.ejecutar(ROOT).parent
        st.session_state["ensayo"] = creada.name
    st.rerun()
if not carpetas:
    st.title("Calidad del catálogo")
    st.info("Pulsa Crear demostración en la barra lateral para generar un ensayo local con 1.000 registros.")
    st.stop()
nombre = st.sidebar.selectbox("Ensayo activo", [p.name for p in carpetas], key="ensayo")
st.sidebar.caption("Datos simulados · SQLite local")
st.sidebar.caption("Las decisiones se guardan en la copia de revisión del ensayo seleccionado.")
try:
    ruta = revision.preparar(ROOT/nombre)
    with closing(sqlite3.connect(ruta.as_uri()+"?mode=ro", uri=True)) as db:
        def leer(q):
            return pd.read_sql_query(q,db)
        productos = leer("SELECT * FROM productos ORDER BY sku")
        casos = leer("""SELECT p.fila_id, p.fuente,p.motivo,p.sku_candidato,
            o.nombre,o.marca,o.variante,o.contenido,o.unidad,o.ean
            FROM por_revisar p JOIN originales o USING(fila_id) ORDER BY prioridad,id""")
        log = leer("""SELECT h.fila_id,o.fuente,o.nombre,h.decision,h.sku,h.evidencia,h.fecha_utc
                    FROM historial h JOIN originales o USING(fila_id) ORDER BY h.fecha_utc DESC""")
        total = db.execute("SELECT COUNT(*) FROM originales").fetchone()[0]
except (ValueError, OSError, sqlite3.Error, pd.errors.DatabaseError) as exc:
    st.error(f"No se pudo abrir este ensayo. {exc}")
    st.stop()


def tabla(df, archivo):
    st.dataframe(df, hide_index=True, width="stretch")
    st.download_button("Descargar CSV", df.to_csv(index=False,sep=";").encode("utf-8-sig"),
                       archivo+".csv","text/csv")


def sugerencias(fila):
    # Solo para orientar la inspección. La similitud no autoriza una vinculación.
    def texto(p):
        return " ".join(str(p[c]) for c in ["nombre","marca","variante"]).casefold().strip()
    objetivo = texto(fila)
    muestra = productos.copy()
    muestra["Similitud del texto (%)"] = [round(100*SequenceMatcher(None, objetivo, texto(p)).ratio(),1)
                                         for p in muestra.to_dict("records")]
    return muestra.nlargest(3,"Similitud del texto (%)").drop(columns=["granel","fuente"])


st.markdown('<div class="marca">CONTROL DE CALIDAD &nbsp; / &nbsp; DATOS SIMULADOS</div>',unsafe_allow_html=True)
st.title({"Resumen":"Calidad del catálogo","Revisión":"Revisión de registros",
          "Catálogo":"Catálogo maestro","Historial":"Historial de decisiones"}[vista])
if "aviso" in st.session_state:
    st.success(st.session_state.pop("aviso"))

if vista == "Resumen":
    for col, titulo, valor in zip(st.columns(4),["Filas de origen","Productos maestros","Por revisar","Resueltos"],
                                 [total,len(productos),len(casos),len(log)]):
        col.metric(titulo,f"{valor:,}".replace(",","."))
    st.write("")
    avance = len(log)/max(1,len(log)+len(casos))
    st.progress(avance, text=f"Revisión manual · {len(log)} de {len(log)+len(casos)} casos resueltos")
    a,b=st.columns(2)
    with a:
        st.subheader("Pendientes por motivo")
        if casos.empty:
            st.success("Todos los casos están resueltos.")
        for motivo,n in casos.motivo.value_counts().items():
            st.progress(float(n/len(casos)),text=f"{motivo} · {n} casos")
    with b:
        st.subheader("Productos por categoría")
        conteo=productos.groupby("categoria").size().rename("Productos")
        st.bar_chart(conteo, color="#138476", height=218)
    st.subheader("Próximos casos")
    st.caption("Se prioriza el granel, luego los registros sin EAN y los posibles duplicados. Abre Revisión para decidir.")
    st.dataframe(casos.head(8),hide_index=True,width="stretch")
elif vista == "Catálogo":
    a,b=st.columns(2)
    cat=a.selectbox("Categoría",["Todas"]+sorted(productos.categoria.unique()))
    busqueda=b.text_input("Buscar SKU, nombre, marca, variante o EAN").strip()
    df=productos if cat=="Todas" else productos[productos.categoria==cat]
    if busqueda:
        campos=["sku","nombre","marca","variante","ean"]
        df=df[df[campos].fillna("").agg(" ".join,axis=1).str.contains(busqueda,case=False,regex=False)]
    st.caption(f"{len(df)} productos encontrados")
    tabla(df,"catalogo")
elif vista=="Historial":
    st.caption("Horas en UTC. Cada resolución conserva el número de fila de origen.")
    if log.empty:
        st.info("Todavía no hay decisiones guardadas.")
    else:
        tabla(log,"decisiones")
elif casos.empty:
    st.success("No quedan pendientes en este ensayo.")
else:
    a,b=st.columns([2,3])
    motivo=a.selectbox("Motivo",["Todos"]+sorted(casos.motivo.unique()))
    lista=casos if motivo=="Todos" else casos[casos.motivo==motivo]
    opciones={int(p.fila_id):f"{p.fila_id} · {p.fuente} · {p.marca} {p.nombre}" for p in lista.itertuples()}
    fila=b.selectbox("Fila de origen",list(opciones),format_func=opciones.get)
    p=lista[lista.fila_id==fila].iloc[0]
    candidato=productos[productos.sku==p.sku_candidato]
    st.subheader(p.motivo)
    campos=["nombre","marca","variante","contenido","unidad","ean"]
    datos={"Atributo":["Nombre","Marca","Variante","Contenido","Unidad","EAN"],
           "Registro original":[str(p[c] or "—") for c in campos]}
    if len(candidato):
        datos[p.sku_candidato]=[str(candidato.iloc[0][c] or "—") for c in campos]
    st.table(pd.DataFrame(datos).set_index("Atributo"))
    with st.expander("Ver tres coincidencias aproximadas"):
        st.caption("Se comparan nombre, marca y variante. Comprueba el contenido y el EAN por separado.")
        st.dataframe(sugerencias(p), hide_index=True,width="stretch")
    valido=bool(len(candidato) and p.motivo=="Posible duplicado" and p.ean and p.ean==candidato.iloc[0].ean)
    if not valido:
        st.info("Falta un candidato con EAN coincidente. Puedes dejar el caso pendiente o descartarlo con evidencia.")
    clave=f"{nombre}_{fila}"
    with st.form(clave):
        opciones_accion=["Elegir decisión"]+(["Vincular"] if valido else [])+["Descartar"]
        accion=st.selectbox("Decisión",opciones_accion,key="decision_"+clave)
        nota=st.text_input("Evidencia o motivo",key="nota_"+clave)
        st.caption("La decisión queda registrada en este ensayo. No hay opción de deshacer desde el panel.")
        if st.form_submit_button("Guardar decisión",type="primary"):
            if accion=="Elegir decisión" or not nota.strip():
                st.warning("Escoge una decisión y escribe la evidencia.")
            else:
                try:
                    revision.resolver(ruta,int(fila),accion.upper(),nota)
                except (ValueError,sqlite3.Error) as error:
                    st.error(str(error))
                else:
                    st.session_state.aviso=f"Fila {fila} · Decisión guardada en Historial."
                    st.rerun()
