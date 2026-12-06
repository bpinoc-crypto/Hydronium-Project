# Hydronium v1.0 — Ingeniería Conceptual & Viabilidad BWRO

Aplicación web y motor de ingeniería independiente de marca para pre-dimensionamiento conceptual de plantas de Ósmosis Inversa de Agua Salobre (BWRO), screening hidroquímico multi-pozo con rescate geodésico PSAD56 ↔ WGS84 y estimación económica CAPEX/OPEX (AACE Clase 4).

## Características Principales
- **Catálogos JSON desacoplados (`data_catalog/`)**: 10 membranas multimarca (DuPont FilmTec, Hydranautics, Toray, Vontron), 5 normativas bilingües (DS 031-2010-SA, OMS/WHO, ECA Cat. 3, Agroexportación Sensible, Industrial) y factores económicos en 6 divisas (USD, PEN, MXN, CLP, COP, EUR).
- **Motor de Ingeniería (`hydronium_engine/`)**:
  - `chemistry.py`: Balance iónico (CBE%), saturaciones de Davies (`CaSO4`, `SrSO4`, `BaSO4`), solubilidad térmica de `SiO2`, `LSI` (ASTM D3739), presión osmótica de Van't Hoff y equilibrio ácido-base de Boro (`pKa(T)`).
  - `hydraulics_energy.py`: Solucionador automático de recuperación segura (`Y_max`), arreglo de etapas/tubos, transporte solución-difusión (TCF FilmTec), verificación estacional Invierno/Verano y SEC completo (`Pozo + Pretratamiento + RO c/ERD + Auxiliares`).
  - `etl_geo.py`: Ingesta inteligente de reportes heterogéneos (`µg/L → mg/L`, `Si → SiO2`, `NO3-N → NO3`, `<LD → 0.5×LD`) y rescate geodésico PSAD56 ↔ WGS84 con depuración de `PR < 0`.
  - `economics.py`: BOM automático de hasta 15 partidas, escalado AACE Clase 4 (regla de los seis décimos), precio de venta sugerido, OPEX y LCOW (CRF).
  - `reporting.py`: Exportación de Memoria Auditable Excel (4 hojas + gráfico) y Ficha Técnica / Propuesta Económica PDF Marca Blanca (ES/EN, logo personalizado).
- **Interfaz Streamlit (`app_streamlit.py`)**: Bilingüe ES/EN, Métrico/Imperial en vivo, 4 pestañas operativas con Plotly y edición de catálogos JSON en sesión.

## Instalación y Ejecución Local (VS Code)
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app_streamlit.py
```

## Pruebas Automatizadas
```bash
python -m unittest discover -s tests -v
# o con pytest:
pytest -v
```

## Despliegue en Streamlit Community Cloud
1. Sube la carpeta del proyecto a un repositorio de GitHub.
2. En [share.streamlit.io](https://share.streamlit.io), selecciona el repositorio y define `app_streamlit.py` como archivo principal.

## Aviso Técnico
Los resultados corresponden a ingeniería conceptual **AACE Clase 4 (-20% / +30%)** y no reemplazan la ingeniería de detalle ni pruebas piloto.
