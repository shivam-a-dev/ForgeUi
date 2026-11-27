.PHONY: dev dev-api dev-web install build-web clean reset-data

# Start both backend and frontend servers concurrently
dev:
	@npx concurrently -n "api,web" -c "blue.bold,magenta.bold" \
		"cd apps/api && uv run uvicorn main:app --reload --reload-exclude '.venv' --port 8000" \
		"npm run dev --prefix apps/web"

# Start only Python FastAPI backend
dev-api:
	cd apps/api && uv run uvicorn main:app --reload --reload-exclude '.venv' --port 8000

# Start only Next.js frontend
dev-web:
	npm run dev --prefix apps/web

# Install all dependencies (Python UV + Node NPM)
install:
	cd apps/api && uv sync
	npm install
	npm install --prefix apps/web

# Build frontend
build-web:
	npm run build --prefix apps/web

# Clean temporary build and cache artifacts
clean:
	rm -rf apps/api/__pycache__ apps/api/output apps/web/.next

# Reset Supabase tables, storage, checkpoints and local artifacts to start fresh
reset-data:
	cd apps/api && uv run python scripts/reset_data.py