.PHONY: install test lint package deploy graph graph-fixture smoke
install: ; pip install -r requirements-dev.txt
test: ; python -m pytest
lint: ; cfn-lint infrastructure/template.yaml
package: ; ./scripts/package_lambda.sh
deploy: ; ./scripts/deploy.sh
graph: ; python -m backend.geospatial.extract_graph --out-dir data/graph          # needs internet (Overpass)
graph-fixture: ; python -m backend.geospatial.extract_graph --source osm-xml --xml data/fixtures/mini_corridor.osm --out-dir data/fixtures/graph_FIXTURE_ONLY --max-snap-m 100000
smoke: ; python scripts/smoke_live.py
