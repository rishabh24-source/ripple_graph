.PHONY: install test cov lint fmt run-backend run-frontend

install:
	python -m pip install -r backend/requirements-dev.txt
	cd frontend && npm ci

test:
	cd backend && python -m pytest -q

cov:
	cd backend && python -m pytest -q --cov

lint:
	cd backend && python -m ruff check app tests
	cd frontend && npm run lint

fmt:
	cd backend && python -m ruff format app tests
	cd frontend && npm run lint -- --fix

run-backend:
	cd backend && python -m uvicorn app.main:app --reload

run-frontend:
	cd frontend && npm run dev

