.PHONY: test install build clean

install:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt
	.venv/bin/pip install -r requirements-dev.txt
	cd app/web && npm install

build:
	cd app/web && npm run build

test:
	.venv/bin/python -m pytest tests/ -v
	cd app/web && npm run test

clean:
	rm -rf .venv app/web/node_modules app/web/dist
