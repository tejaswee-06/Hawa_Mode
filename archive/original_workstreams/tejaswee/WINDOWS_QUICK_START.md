# Hawa Mode — Windows quick start

1. Extract `Hawa_Mode_Tejaswee_Workstream.zip` completely.
2. Open the extracted `Hawa_Mode_Tejaswee` folder.
3. Double-click **`RUN_HAWA_MODE.bat`**.
4. Choose **1** for first-time setup and to open `backend/geospatial/01_osm_graph.ipynb`.
5. In VS Code, select the `.venv` Python interpreter/kernel if prompted.
6. Run the notebook cells from top to bottom only after reviewing the corridor bounding box and endpoint pins.

The first setup needs internet access to install the listed Python packages. It supports Python 3.11, 3.12 or 3.13. The launcher does not automatically download OSM data, call Open-Meteo, access AWS, or deploy anything.

Launcher menu:

- **1** — Set up dependencies and open the OSM graph notebook.
- **2** — Run the local Red/Green demo using synthetic fixture data.
- **3** — Run automated tests.
- **4** — Build `build/hawa-mode-route-lambda.zip` for later deployment.
- **5** — Open the project folder in VS Code or File Explorer.
- **6** — Exit.

If VS Code does not open from the launcher, open the extracted folder manually in VS Code and open `backend/geospatial/01_osm_graph.ipynb`.
