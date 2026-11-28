# =====================================================================
# VALUBET - VERSIÓN COMENTADA PARA APRENDER
# =====================================================================
# Este archivo hace exactamente lo mismo que app.py, pero con
# comentarios que explican cada parte. Los comentarios empiezan con #
# y Python los ignora: son solo notas para ti.
#
# CÓMO LEER EL CÓDIGO:
#   - "import" trae herramientas (librerías) que ya alguien programó.
#   - "def nombre(...):" crea una FUNCIÓN: un bloque de código con
#     nombre que puedes llamar cuando quieras.
#   - "if / elif / else" son condiciones (si pasa tal cosa, haz esto).
#   - "for" repite algo para cada elemento de una lista.
#   - La sangría (los espacios a la izquierda) es OBLIGATORIA en Python:
#     indica qué líneas pertenecen a qué bloque.
# =====================================================================


# ---------------------------------------------------------------------
# 1. IMPORTACIONES (las herramientas que usa el programa)
# ---------------------------------------------------------------------

import sqlite3  # Librería para manejar bases de datos SQLite (archivos .db)
from datetime import date  # Para obtener la fecha de hoy

import numpy as np  # NumPy: matemáticas con listas/matrices. "as np" = apodo corto
import pandas as pd  # Pandas: tablas de datos (DataFrames). Apodo "pd"
import streamlit as st  # Streamlit: crea la página web. Apodo "st"
from scipy.stats import nbinom, poisson  # Dos distribuciones estadísticas:
# poisson -> para goles; nbinom (binomial negativa) -> para córneres

# Funciones que TÚ creaste en el archivo api_client.py
from api_client import (
    obtener_equipos_liga,  # Devuelve la lista de equipos de una liga
    obtener_ligas_disponibles,  # Devuelve las ligas que ofrece la API
    obtener_partidos_competencia,  # Devuelve los partidos de una competición
    obtener_promedios_api,  # Devuelve goles a favor/en contra de un equipo
)

# Funciones que TÚ creaste en el archivo database.py
from database import (
    init_db,  # Crea la base de datos manual si no existe
    insertar_partido,  # Guarda un partido en la base de datos
    obtener_equipos_registrados,  # Lista los equipos guardados
    obtener_promedios_equipo,  # Calcula promedios de un equipo guardado
)


# ---------------------------------------------------------------------
# 2. CONFIGURACIÓN DE LA PÁGINA
# ---------------------------------------------------------------------

# Define título de la pestaña del navegador, ícono y ancho del contenido.
# IMPORTANTE: debe ser el primer comando de Streamlit del programa.
st.set_page_config(
    page_title="Analizador de Partidos - porcentuales",  # Texto de la pestaña
    page_icon=" ",  # Emoji de la pestaña
    layout="centered",  # "centered" = contenido en el centro (vs "wide")
)

init_db()  # Llama la función que prepara la base de datos manual

st.title("Analizador de Partidos - porcentuales")  # Título grande de la página
st.write(  # st.write muestra texto normal en la página
    "Probabilidades calculadas por el modelo estadístico a partir de los "
    "datos de la API (sin depender de cuotas de casas de apuestas)."
)


# ---------------------------------------------------------------------
# 3. MENÚ LATERAL Y PARÁMETROS
# ---------------------------------------------------------------------

# st.sidebar = barra lateral. selectbox = lista desplegable.
# Lo que el usuario elija queda guardado en la variable "menu".
menu = st.sidebar.selectbox(
    "Menú de Navegación",  # Etiqueta que se ve sobre la lista
    [  # Las opciones disponibles
        "Analizar Partido",
        "Ver Partidos API",
        "Registrar Partido Manual",
        "Historial de Apuestas",
    ],
)

# st.sidebar.markdown permite escribir texto con formato. "###" = subtítulo
st.sidebar.markdown("### ⚙️ Parámetros del modelo")

# slider = barra deslizante. Los argumentos son:
# (etiqueta, valor mínimo, valor máximo, valor inicial, tamaño del paso)
# El número que deje el usuario se guarda en VENTAJA_LOCAL.
# (Las variables en MAYÚSCULA son una costumbre para decir "esto es un ajuste")
VENTAJA_LOCAL = st.sidebar.slider(
    "Ventaja de local (solo modo API)", 1.00, 1.30, 1.10, 0.01
)  # 1.10 = el local marca un 10% más de goles por jugar en casa

DISPERSION_CORNERS = st.sidebar.slider(
    "Dispersión córneres (1 = Poisson)",
    1.05,  # mínimo
    2.00,  # máximo
    1.30,  # valor inicial
    0.05,  # paso
)  # Mientras más alto, más "impredecible" es el número de córneres

# Diccionario: guarda pares "clave": valor.
# Aquí: nombre bonito de la liga -> código que entiende la API.
LIGAS_BASE = {
    "La Liga (España)": "PD",
    "Premier League (Inglaterra)": "PL",
    "Serie A (Italia)": "SA",
    "Bundesliga (Alemania)": "BL1",
    "Ligue 1 (Francia)": "FL1",
    "Champions League": "CL",
}

# "A or B": si A tiene contenido, usa A; si A viene vacío/None, usa B.
# Es decir: pide las ligas a la API y, si falla, usa LIGAS_BASE.
LIGAS_API = obtener_ligas_disponibles() or LIGAS_BASE

# Lista de ligas para el modo manual (las que no vienen de la API)
LISTA_LIGAS_MANUAL = [
    "Liga BetPlay (Colombia)",
    "Otra / Personalizada",
]


# ---------------------------------------------------------------------
# 4. FUNCIONES QUE CONSULTAN LA API
# ---------------------------------------------------------------------
# Son "envoltorios": solo llaman a las funciones de api_client.py.
# "return" = devuelve el resultado a quien llamó la función.

def equipos_liga(codigo):  # "codigo" es el código de liga, ej. "PL"
    return obtener_equipos_liga(codigo)


def promedios_api(equipo, codigo):  # Estadísticas de un equipo en una liga
    return obtener_promedios_api(equipo, codigo)


def partidos_liga(codigo):  # Partidos de una competición
    return obtener_partidos_competencia(codigo)


# ---------------------------------------------------------------------
# 5. HISTORIAL DE APUESTAS (base de datos SQLite)
# ---------------------------------------------------------------------

DB_HISTORIAL = "historial_apuestas.db"  # Nombre del archivo de la base de datos


def _conn():  # El "_" al inicio indica "función de uso interno"
    # Abre (o crea) el archivo de base de datos y devuelve la conexión
    con = sqlite3.connect(DB_HISTORIAL)

    # Ejecuta SQL: crea la tabla "apuestas" SOLO si todavía no existe.
    # Las comillas triples """ permiten escribir texto en varias líneas.
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS apuestas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- número único, sube solo
            fecha TEXT,                            -- fecha de la apuesta
            partido TEXT,                          -- ej. "Millonarios vs Santa Fe"
            mercado TEXT,                          -- ej. "Over 2.5 Goles"
            cuota REAL,                            -- número con decimales
            monto REAL,                            -- dinero apostado
            resultado TEXT DEFAULT 'pendiente'     -- por defecto: pendiente
        )
        """
    )

    return con  # Entrega la conexión lista para usarse


def guardar_apuesta(partido, mercado, cuota, monto):
    # "with" abre la conexión y la cierra/guarda sola al terminar el bloque
    with _conn() as con:
        con.execute(
            """
            INSERT INTO apuestas
            (fecha, partido, mercado, cuota, monto)
            VALUES (?, ?, ?, ?, ?)
            """,
            # Cada "?" se rellena con un valor de esta tupla, en orden.
            # Usar "?" evita errores y ataques de inyección SQL.
            (
                str(date.today()),  # Fecha de hoy convertida a texto
                partido,
                mercado,
                cuota,
                monto,
            ),
        )


def listar_apuestas():
    with _conn() as con:
        # Ejecuta un SELECT y devuelve el resultado como tabla de pandas.
        # ORDER BY id DESC = las más recientes primero.
        return pd.read_sql_query(
            "SELECT * FROM apuestas ORDER BY id DESC",
            con,
        )


def actualizar_resultado(id_apuesta, resultado):
    with _conn() as con:
        # Cambia el campo "resultado" SOLO de la apuesta con ese id
        con.execute(
            "UPDATE apuestas SET resultado = ? WHERE id = ?",
            (resultado, id_apuesta),
        )


# ---------------------------------------------------------------------
# 6. MODELOS ESTADÍSTICOS (el "cerebro" del programa)
# ---------------------------------------------------------------------

def combinar(goles_favor, goles_contra_rival):
    """Mezcla el ataque de un equipo con la defensa del rival."""
    # Si no hay dato defensivo del rival, usa solo los goles a favor
    if goles_contra_rival is None:
        return float(goles_favor)  # float() lo convierte a número decimal

    # Si hay ambos, saca el promedio: (ataque + defensa rival) / 2
    return (float(goles_favor) + float(goles_contra_rival)) / 2


def estimar_corners_sin_datos(goles_favor, base=4.7):
    """
    Estimación provisional de córneres.
    No reemplaza las estadísticas reales de córneres.
    """
    # "base=4.7" es un valor por defecto: si no pasas "base", vale 4.7
    try:  # Intenta convertir a número...
        ataque = float(goles_favor)
    except (TypeError, ValueError):  # ...y si falla (None, texto), usa 1.3
        ataque = 1.3

    # np.isfinite revisa que no sea infinito ni NaN (no-número)
    # Si el valor es inválido o <= 0, se reemplaza por 1.3 (promedio típico)
    if not np.isfinite(ataque) or ataque <= 0:
        ataque = 1.3

    # Compara el ataque del equipo con el promedio típico (1.3 goles)
    factor_ataque = ataque / 1.3
    # Limita el factor entre 0.85 y 1.10 para que no se dispare:
    # max() sube el valor al mínimo 0.85, min() lo baja al máximo 1.10
    factor_ataque = min(1.10, max(0.85, factor_ataque))

    return base * factor_ataque  # Córneres estimados del equipo


def calcular_goles(lam_l, lam_v, rho=-0.05, max_goles=10):
    """Distribución de marcadores con corrección Dixon-Coles."""
    # lam_l y lam_v = goles esperados del local y del visitante (lambda)
    # rho = pequeño ajuste para marcadores bajos (0-0, 1-0, 0-1, 1-1)
    # max_goles = el modelo considera hasta 10 goles por equipo

    g = np.arange(max_goles + 1)  # Array [0, 1, 2, ..., 10]

    # poisson.pmf(g, lam) = probabilidad de que el equipo marque 0,1,2...10
    # np.outer multiplica todas las combinaciones -> matriz 11x11
    # m[i][j] = probabilidad de que el marcador sea i-j (local-visitante)
    m = np.outer(
        poisson.pmf(g, lam_l),
        poisson.pmf(g, lam_v),
    )

    # Corrección Dixon-Coles: Poisson puro subestima/sobreestima algunos
    # marcadores bajos, así que se ajustan estos cuatro. "*=" multiplica
    # la celda por el factor y guarda el resultado en la misma celda.
    m[0, 0] *= 1 - lam_l * lam_v * rho  # marcador 0-0
    m[0, 1] *= 1 + lam_l * rho  # marcador 0-1
    m[1, 0] *= 1 + lam_v * rho  # marcador 1-0
    m[1, 1] *= 1 - rho  # marcador 1-1

    m /= m.sum()  # Normaliza: divide entre el total para que sumen 100%

    # np.add.outer crea otra matriz 11x11 donde cada celda = i + j
    # Es decir, el TOTAL de goles de ese marcador
    total = np.add.outer(g, g)

    # m[total > 2] selecciona las celdas con más de 2 goles; .sum() las suma
    over15 = m[total > 1].sum()  # Probabilidad de 2+ goles
    over25 = m[total > 2].sum()  # Probabilidad de 3+ goles
    over35 = m[total > 3].sum()  # Probabilidad de 4+ goles

    # Ambos marcan = 1 - P(local en 0) - P(visitante en 0) + P(0-0)
    # Se suma P(0-0) porque se restó dos veces.
    # m[0, :] = toda la fila 0 (local no marca); m[:, 0] = columna 0
    btts = (
        1
        - m[0, :].sum()
        - m[:, 0].sum()
        + m[0, 0]
    )

    # Devuelve un diccionario con todos los resultados (multiplicados por
    # 100 para tenerlos en porcentaje)
    return {
        # np.tril(m, -1) = parte de abajo de la diagonal = local mete más goles
        "local": np.tril(m, -1).sum() * 100,
        # np.trace(m) = suma de la diagonal = mismo marcador = empate
        "empate": np.trace(m) * 100,
        # np.triu(m, 1) = parte de arriba de la diagonal = gana el visitante
        "visitante": np.triu(m, 1).sum() * 100,
        "over15": over15 * 100,
        "under15": (1 - over15) * 100,  # Lo contrario de Over
        "over25": over25 * 100,
        "under25": (1 - over25) * 100,
        "over35": over35 * 100,
        "under35": (1 - over35) * 100,
        "btts_si": btts * 100,
        "btts_no": (1 - btts) * 100,
        "matriz": m,  # Se guarda la matriz completa para sacar marcadores
    }


def marcadores_probables(matriz, n=5):
    """Devuelve los n marcadores exactos más probables."""
    # matriz.ravel() aplana la matriz 11x11 en una lista de 121 números
    # np.argsort ordena de menor a mayor y devuelve las POSICIONES
    # [::-1] invierte el orden (de mayor a menor)
    # np.unravel_index convierte esas posiciones planas a (fila, columna)
    # np.dstack las junta en pares y [0][:n] se queda con los primeros n
    idx = np.dstack(np.unravel_index(np.argsort(matriz.ravel())[::-1], matriz.shape))[0][:n]

    # Lista por comprensión: arma una lista de tuplas (goles_local,
    # goles_visitante, probabilidad%) para cada par (i, j)
    return [
        (int(i), int(j), float(matriz[i, j] * 100))
        for i, j in idx
    ]


def calcular_corners(lam_l, lam_v, linea, dispersion):
    """
    Calcula probabilidades de Over y Under córneres
    mediante una distribución binomial negativa.
    """
    # Convierte todo a número decimal por seguridad
    media = float(lam_l) + float(lam_v)  # Córneres totales esperados
    linea = float(linea)  # Ej. 9.5
    dispersion = float(dispersion)

    # raise = lanza un error a propósito cuando los datos no sirven
    if not np.isfinite(media) or media < 0:
        raise ValueError("La media de córneres no es válida.")

    if not np.isfinite(linea):
        raise ValueError("La línea de córneres no es válida.")

    # La binomial negativa necesita dispersión mayor a 1; si no, se corrige
    if not np.isfinite(dispersion) or dispersion <= 1:
        dispersion = 1.000001

    # Si no se esperan córneres, no hay nada que calcular
    if media == 0:
        return {
            "media": 0.0,
            "over": 0.0,
            "under": 100.0,
        }

    # Se convierte (media, dispersión) en los parámetros n y p que pide
    # la fórmula de la binomial negativa en SciPy
    p = 1.0 / dispersion
    n = media * p / (1.0 - p)

    # Over 9.5 significa 10 o más córneres.
    # Under 9.5 significa 9 o menos córneres.
    # np.floor(9.5) = 9 (redondea hacia abajo); int() lo vuelve entero
    limite = int(np.floor(linea))

    # nbinom.sf(limite, ...) = probabilidad de superar "limite"
    # (sf = "survival function"). Se multiplica por 100 para porcentaje.
    prob_over = float(nbinom.sf(limite, n, p) * 100)
    # Asegura que quede entre 0 y 100
    prob_over = min(100.0, max(0.0, prob_over))

    prob_under = 100.0 - prob_over  # Lo que no es Over es Under

    return {
        "media": media,
        "over": prob_over,
        "under": prob_under,
    }


# ---------------------------------------------------------------------
# 7. INTERPRETACIÓN DE PROBABILIDADES
# ---------------------------------------------------------------------

def cuota_justa(prob_pct):
    """Cuota teórica sin margen: 100 / probabilidad."""
    # Evita dividir entre cero
    if prob_pct <= 0:
        return None  # None = "no hay valor"

    # Ej: 50% -> 100/50 = 2.00. round(x, 2) deja 2 decimales
    return round(100.0 / prob_pct, 2)


def lectura(prob_pct):
    """Convierte un porcentaje en una etiqueta fácil de leer."""
    if prob_pct >= 60:
        return "🟢 Probable"

    if prob_pct >= 40:
        return "🟡 Parejo"

    return "🔴 Poco probable"  # Si no cumplió ninguna de las anteriores


# ---------------------------------------------------------------------
# 8. PANTALLA: ANALIZAR PARTIDO
# ---------------------------------------------------------------------
# Todo lo que sigue solo se ejecuta si en el menú se eligió esta opción.
# "==" compara si dos valores son iguales (un solo "=" asigna).

if menu == "Analizar Partido":

    st.header("🔍 Análisis Estadístico del Partido")  # Encabezado de sección

    # radio = botones de opción (solo se puede elegir uno)
    origen_datos = st.radio(
        "Fuente de datos:",
        [
            "Automático desde API (Ligas Europeas)",
            "Base de Datos Manual (BetPlay / Otras)",
        ],
    )

    # "API" in origen_datos -> True si la palabra "API" está dentro del texto.
    # Así modo_api es True (modo API) o False (modo manual).
    modo_api = "API" in origen_datos

    if modo_api:  # --- MODO API ---
        # Lista desplegable con los nombres de las ligas.
        # list(diccionario.keys()) saca solo los nombres (las claves).
        liga_nombre = st.selectbox(
            "Selecciona la Liga en la API",
            list(LIGAS_API.keys()),
        )

        # Busca en el diccionario el código de la liga elegida
        codigo_liga = LIGAS_API[liga_nombre]
        # Pide los equipos; si no llega nada, pone un texto de aviso
        lista_equipos = equipos_liga(codigo_liga) or [
            "Sin equipos disponibles"
        ]

    else:  # --- MODO MANUAL ---
        liga_nombre = st.selectbox(
            "Selecciona la Liga",
            LISTA_LIGAS_MANUAL,
        )

        codigo_liga = None  # En modo manual no se usa código de API
        lista_equipos = []  # Lista vacía

    # Expresión condicional: "A if condición else B"
    # En modo API no hace falta la BD manual (lista vacía);
    # en modo manual se piden los equipos guardados.
    equipos_bd = (
        []
        if modo_api
        else obtener_equipos_registrados()
    )

    # Crea dos columnas lado a lado
    col_a, col_b = st.columns(2)

    with col_a:  # Todo lo de este bloque va en la columna izquierda
        if modo_api:
            local = st.selectbox(
                "Equipo Local",
                lista_equipos,
                index=0,  # Empieza seleccionando el primer equipo
            )
        elif equipos_bd:  # "elif" = "si no, pero si..." (hay equipos guardados)
            local = st.selectbox(
                "Equipo Local",
                equipos_bd,
                index=0,
            )
        else:  # No hay equipos guardados: el usuario escribe el nombre
            local = st.text_input("Equipo Local")

    with col_b:  # Columna derecha (visitante)
        if modo_api:
            visitante = st.selectbox(
                "Equipo Visitante",
                lista_equipos,
                # Empieza en el 2º equipo (index 1) para no repetir el local;
                # si solo hay uno, usa el 0
                index=1 if len(lista_equipos) > 1 else 0,
            )
        elif equipos_bd:
            visitante = st.selectbox(
                "Equipo Visitante",
                equipos_bd,
                index=1 if len(equipos_bd) > 1 else 0,
            )
        else:
            visitante = st.text_input("Equipo Visitante")

    # Campo numérico para la línea de córneres (la casa solo la define,
    # aquí solo elegimos qué línea analizar; no son cuotas)
    linea_c = st.number_input(
        "Línea de córneres a analizar",
        min_value=0.5,  # No deja escribir menos de 0.5
        value=9.5,  # Valor inicial
        step=1.0,  # Sube/baja de 1 en 1
    )

    # st.button devuelve True SOLO cuando el usuario hace clic.
    # Todo lo de adentro se ejecuta únicamente después de ese clic.
    if st.button("Ejecutar Análisis Estadístico", type="primary"):

        # --- VALIDACIONES: si algo está mal, avisa y detiene el programa ---

        # "not local" es True si el campo está vacío
        if not local or not visitante:
            st.error("Debes seleccionar o escribir ambos equipos.")
            st.stop()  # Detiene la ejecución aquí

        if local == visitante:  # Mismo equipo en ambos lados
            st.error(
                "⚠️ El equipo local y visitante no pueden ser el mismo."
            )
            st.stop()

        # Si la API no cargó equipos, la lista solo tiene el texto de aviso
        if modo_api and lista_equipos == ["Sin equipos disponibles"]:
            st.error("No se pudieron cargar los equipos de la API.")
            st.stop()

        # -------------------------------------------------
        # OBTENER ESTADÍSTICAS
        # -------------------------------------------------

        if modo_api:  # --- Datos desde la API ---

            sl = promedios_api(local, codigo_liga)  # Stats del local
            sv = promedios_api(visitante, codigo_liga)  # Stats del visitante

            # Si alguno llegó vacío, no se puede seguir
            if not sl or not sv:
                st.error(
                    "No se pudieron obtener las estadísticas de ambos "
                    "equipos. Revisa api_client.py y la API key."
                )
                st.stop()

            # .get("clave") busca un valor en el diccionario y devuelve
            # None si no existe (en vez de dar error)
            gf_l = sl.get("goles_favor")  # goles a favor del local
            gf_v = sv.get("goles_favor")  # goles a favor del visitante
            gc_l = sl.get("goles_contra")  # goles en contra del local
            gc_v = sv.get("goles_contra")  # goles en contra del visitante

            # Sin goles a favor no se puede calcular nada
            if gf_l is None or gf_v is None:
                st.error(
                    "La API no devolvió goles a favor suficientes "
                    "para calcular el análisis."
                )
                st.stop()

            # Goles esperados (lambda):
            # Local: ataque propio + defensa del visitante, x ventaja de local
            lam_goles_loc = combinar(gf_l, gc_v) * VENTAJA_LOCAL
            # Visitante: ataque propio + defensa del local, / ventaja de local
            lam_goles_vis = combinar(gf_v, gc_l) / VENTAJA_LOCAL

            # Estimaciones provisionales de córneres.
            lam_corn_loc = estimar_corners_sin_datos(gf_l)
            lam_corn_vis = estimar_corners_sin_datos(gf_v)

            # f"..." es un f-string: lo que va entre {llaves} se reemplaza
            # por el valor de esa variable
            st.success(
                f"🤖 Datos cargados vía API. "
                f"Partidos analizados: {local}: "
                f"{sl.get('partidos_analizados', 'N/D')}; "
                f"{visitante}: "
                f"{sv.get('partidos_analizados', 'N/D')}."
            )

        else:  # --- Datos desde tu base de datos manual ---

            sl = obtener_promedios_equipo(local)
            sv = obtener_promedios_equipo(visitante)

            if not sl or not sv:
                st.error(
                    "No hay estadísticas suficientes en la base de datos "
                    "para uno de los equipos."
                )
                st.stop()

            # Goles en contra del local jugando de local, y del visitante
            # jugando de visitante
            gc_l = sl.get("goles_contra_local")
            gc_v = sv.get("goles_contra_visitante")

            # sl["clave"] (con corchetes) da ERROR si la clave no existe,
            # a diferencia de .get(). Aquí se asume que siempre existe.
            lam_goles_loc = combinar(
                sl["goles_favor_local"],
                gc_v,
            )

            lam_goles_vis = combinar(
                sv["goles_favor_visitante"],
                gc_l,
            )

            # En modo manual se usan los córneres registrados.
            lam_corn_loc = sl["corners_favor_local"]
            lam_corn_vis = sv["corners_favor_visitante"]

            st.info("📂 Datos cargados desde tu base de datos manual.")

            # Cuántos partidos hay guardados (0 si no existe el dato)
            n_loc = sl.get("partidos_local", 0)
            n_vis = sv.get("partidos_visitante", 0)

            # Con menos de 5 partidos los promedios no son confiables
            if n_loc < 5 or n_vis < 5:
                st.warning(
                    f"⚠️ Pocos datos: {local} tiene {n_loc} partidos "
                    f"de local y {visitante} tiene {n_vis} de visitante. "
                    "Los promedios pueden ser poco confiables."
                )

        # Si faltó algún dato defensivo, st.caption muestra letra pequeña
        if gc_l is None or gc_v is None:
            st.caption(
                "⚠️ Faltan datos defensivos de goles. El modelo "
                "usa el ataque disponible cuando sea necesario."
            )

        # Seguridad: los valores nunca pueden ser 0 ni negativos
        # (Poisson con 0 goles esperados daría problemas)
        lam_goles_loc = max(float(lam_goles_loc), 0.05)
        lam_goles_vis = max(float(lam_goles_vis), 0.05)
        lam_corn_loc = max(float(lam_corn_loc), 0.0)
        lam_corn_vis = max(float(lam_corn_vis), 0.0)

        # -------------------------------------------------
        # EJECUTAR MODELOS
        # -------------------------------------------------

        # Llama las funciones del bloque 6 y guarda los resultados
        goles = calcular_goles(
            lam_goles_loc,
            lam_goles_vis,
        )

        corn = calcular_corners(
            lam_corn_loc,
            lam_corn_vis,
            linea_c,
            DISPERSION_CORNERS,
        )

        st.markdown("---")  # "---" dibuja una línea horizontal
        st.subheader(f"📊 Reporte: {local} vs {visitante}")

        col_s1, col_s2 = st.columns(2)

        # st.info muestra un cuadro azul. "\n\n" = salto de línea.
        # "**texto**" = negrita. ":.2f" = mostrar con 2 decimales.
        col_s1.info(
            f"**{local}**\n\n"
            f"- Goles esperados: {lam_goles_loc:.2f}\n"
            f"- Córneres estimados: {lam_corn_loc:.2f}"
        )

        col_s2.info(
            f"**{visitante}**\n\n"
            f"- Goles esperados: {lam_goles_vis:.2f}\n"
            f"- Córneres estimados: {lam_corn_vis:.2f}"
        )

        # -------------------------------------------------
        # RESULTADO 1X2
        # -------------------------------------------------

        st.markdown("### 🏁 Resultado del partido")

        g1, g2, g3 = st.columns(3)  # Tres columnas

        # st.metric muestra un número grande con su título.
        # ":.1f" = un decimal. Los datos salen del diccionario "goles".
        g1.metric(f"Gana {local}", f"{goles['local']:.1f}%")
        g2.metric("Empate", f"{goles['empate']:.1f}%")
        g3.metric(f"Gana {visitante}", f"{goles['visitante']:.1f}%")

        # -------------------------------------------------
        # TABLA DE MERCADOS (solo probabilidades del modelo)
        # -------------------------------------------------

        # Lista de tuplas (nombre del mercado, probabilidad %)
        mercados = [
            (f"Gana {local}", goles["local"]),
            ("Empate", goles["empate"]),
            (f"Gana {visitante}", goles["visitante"]),
            ("Over 1.5 Goles", goles["over15"]),
            ("Under 1.5 Goles", goles["under15"]),
            ("Over 2.5 Goles", goles["over25"]),
            ("Under 2.5 Goles", goles["under25"]),
            ("Over 3.5 Goles", goles["over35"]),
            ("Under 3.5 Goles", goles["under35"]),
            ("Ambos Marcan: Sí", goles["btts_si"]),
            ("Ambos Marcan: No", goles["btts_no"]),
            (f"Over {linea_c} Córneres", corn["over"]),
            (f"Under {linea_c} Córneres", corn["under"]),
        ]

        filas = []  # Lista vacía donde se irán guardando las filas de la tabla

        # "for" recorre la lista: en cada vuelta, "nombre" y "prob"
        # toman los valores de una tupla (desempaquetado)
        for nombre, prob in mercados:
            # .append() agrega un elemento al final de la lista.
            # Cada fila es un diccionario: columna -> valor.
            filas.append({
                "Mercado": nombre,
                "Probabilidad %": round(prob, 1),  # Redondea a 1 decimal
                "Cuota justa": cuota_justa(prob),  # Función del bloque 7
                "Lectura": lectura(prob),  # Etiqueta 🟢🟡🔴
            })

        st.markdown("### 🎯 Probabilidad por mercado")

        # pd.DataFrame(filas) convierte la lista de diccionarios en tabla.
        # hide_index=True oculta los números de fila (0,1,2...).
        # use_container_width=True hace que ocupe todo el ancho.
        st.dataframe(
            pd.DataFrame(filas),
            hide_index=True,
            use_container_width=True,
        )

        st.caption(
            "«Cuota justa» es la cuota teórica sin margen "
            "(100 / probabilidad). No viene de ninguna casa de apuestas: "
            "es solo una referencia del modelo."
        )

        # -------------------------------------------------
        # MARCADORES MÁS PROBABLES
        # -------------------------------------------------

        st.markdown("### 🔢 Marcadores más probables")

        # Pide los 5 marcadores más probables a partir de la matriz
        top = marcadores_probables(goles["matriz"], n=5)

        # Dentro de los corchetes hay una "comprensión de listas":
        # crea un diccionario por cada (gl, gv, p) de la lista "top".
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Marcador": f"{gl} - {gv}",
                        "Probabilidad %": round(p, 1),
                    }
                    for gl, gv, p in top
                ]
            ),
            hide_index=True,
            use_container_width=True,
        )

        k1, k2 = st.columns(2)

        k1.metric("Media de córneres", f"{corn['media']:.1f}")
        k2.metric(
            "Goles totales esperados",
            f"{lam_goles_loc + lam_goles_vis:.2f}",  # Suma de ambos equipos
        )

        # En modo API los córneres son una aproximación, se avisa
        if modo_api:
            st.warning(
                "Las probabilidades de córneres en modo API son "
                "provisionales (se estiman a partir de los goles, no de "
                "córneres reales)."
            )

        st.caption(
            "Los resultados son estimaciones estadísticas, no garantías."
        )


# ---------------------------------------------------------------------
# 9. PANTALLA: VER PARTIDOS API
# ---------------------------------------------------------------------

elif menu == "Ver Partidos API":  # "elif": solo si NO fue la opción anterior

    st.header("🌐 Próximos Partidos (API)")

    liga_api_elegida = st.selectbox(
        "Selecciona la Competición",
        list(LIGAS_API.keys()),
    )

    codigo = LIGAS_API[liga_api_elegida]  # Código de la liga elegida

    if st.button("Cargar Partidos"):  # Solo al hacer clic

        partidos = partidos_liga(codigo)  # Lista de partidos desde la API

        if partidos:  # Si la lista tiene algo
            st.success(f"Partidos encontrados: {len(partidos)}")  # len = cantidad

            # partidos[:12] = solo los primeros 12 (slicing)
            for partido in partidos[:12]:
                # La API devuelve diccionarios dentro de diccionarios.
                # .get("homeTeam", {}) busca el equipo local (o {} si no hay)
                # y luego .get("name", ...) saca su nombre.
                local_api = partido.get(
                    "homeTeam", {}
                ).get("name", "Local desconocido")

                visitante_api = partido.get(
                    "awayTeam", {}
                ).get("name", "Visitante desconocido")

                estado = partido.get(
                    "status", "Estado desconocido"
                )

                # st.text muestra texto plano
                st.text(
                    f"⚽ {local_api} vs {visitante_api} | [{estado}]"
                )

        else:  # La lista llegó vacía
            st.warning(
                "No se encontraron partidos. Revisa la API key, "
                "la competición o el límite de peticiones."
            )


# ---------------------------------------------------------------------
# 10. PANTALLA: REGISTRAR PARTIDO MANUAL
# ---------------------------------------------------------------------

elif menu == "Registrar Partido Manual":

    st.header("📝 Registrar Partido en BD Local")

    # st.form agrupa campos y NO recarga la página hasta que se pulse
    # el botón del formulario (más cómodo para llenar muchos datos)
    with st.form("form_registro"):

        liga = st.selectbox(
            "Liga",
            LISTA_LIGAS_MANUAL,
        )

        local = st.text_input("Equipo Local")  # Cuadro de texto
        visitante = st.text_input("Equipo Visitante")

        # number_input: campo numérico. min_value=0 evita negativos.
        g_loc = st.number_input(
            "Goles Local",
            min_value=0,
            value=1,
        )

        c_loc = st.number_input(
            "Córneres Local",
            min_value=0,
            value=5,
        )

        g_vis = st.number_input(
            "Goles Visitante",
            min_value=0,
            value=1,
        )

        c_vis = st.number_input(
            "Córneres Visitante",
            min_value=0,
            value=4,
        )

        enviar_partido = st.form_submit_button("Guardar")  # Botón del form

        if enviar_partido:  # Si lo presionaron

            # .strip() quita espacios al inicio y final.
            # Si queda vacío, "not ..." es True -> error.
            if not local.strip() or not visitante.strip():
                st.error("Escribe ambos equipos.")

            elif local.strip() == visitante.strip():
                st.error("Los equipos deben ser diferentes.")

            else:  # Todo bien: guarda en la base de datos
                insertar_partido(
                    liga,
                    local.strip(),
                    visitante.strip(),
                    g_loc,
                    g_vis,
                    c_loc,
                    c_vis,
                )

                st.success(
                    "Partido guardado en tu base de datos manual."
                )


# ---------------------------------------------------------------------
# 11. PANTALLA: HISTORIAL DE APUESTAS
# ---------------------------------------------------------------------

elif menu == "Historial de Apuestas":

    st.header("📒 Historial de Apuestas")

    # Formulario para registrar una apuesta nueva
    with st.form("form_apuesta"):

        partido = st.text_input(
            "Partido (ej. Millonarios vs Santa Fe)"
        )

        mercado = st.text_input(
            "Mercado (ej. Over 2.5 Goles)"
        )

        cuota = st.number_input(
            "Cuota",
            min_value=1.01,  # Una cuota no puede ser menor a 1.01
            value=2.00,
            step=0.01,
        )

        monto = st.number_input(
            "Monto apostado ($)",
            min_value=0,
            value=5000,
            step=1000,
        )

        guardar = st.form_submit_button("Registrar apuesta")

        if guardar:

            if not partido.strip() or not mercado.strip():
                st.error("Escribe el partido y el mercado.")

            elif monto <= 0:
                st.error("El monto debe ser mayor que cero.")

            else:
                guardar_apuesta(  # Función del bloque 5
                    partido.strip(),
                    mercado.strip(),
                    cuota,
                    monto,
                )

                st.success("Apuesta registrada correctamente.")

    st.markdown("---")
    st.subheader("📋 Apuestas registradas")

    apuestas = listar_apuestas()  # Trae todas las apuestas como tabla

    if apuestas.empty:  # .empty es True si la tabla no tiene filas
        st.info("Todavía no tienes apuestas registradas.")

    else:
        st.dataframe(
            apuestas,
            hide_index=True,
            use_container_width=True,
        )

        st.subheader("Actualizar resultado")

        # Diccionario creado con comprensión:
        # clave = texto visible "#3 - Partido - Mercado"
        # valor = el id real de esa apuesta en la base de datos
        # apuestas.iterrows() recorre la tabla fila por fila
        # (el "_" es el número de fila, que aquí no se usa)
        opciones = {
            f"#{fila['id']} - {fila['partido']} - {fila['mercado']}":
            int(fila["id"])
            for _, fila in apuestas.iterrows()
        }

        # Lista desplegable con los textos (las claves del diccionario)
        seleccion = st.selectbox(
            "Selecciona una apuesta",
            list(opciones.keys()),
        )

        resultado = st.selectbox(
            "Resultado",
            [
                "pendiente",
                "ganada",
                "perdida",
                "anulada",
            ],
        )

        if st.button("Actualizar resultado"):
            # opciones[seleccion] traduce el texto elegido a su id real
            actualizar_resultado(
                opciones[seleccion],
                resultado,
            )

            st.success("Resultado actualizado.")
            st.rerun()  # Recarga la página para ver el cambio en la tabla
