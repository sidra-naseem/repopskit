# OrderTrack (sample target app)
Specification: `docs/requirements.md` §5 and `docs/database-design.md` §A. Planted problems are applied only by `scripts/plant_problems.py`; this directory is the clean baseline. `scripts/gen_history.py` builds a separate synthetic git history under `out/`.

## Run
```
pip install -r requirements.txt
uvicorn app.main:create_app --factory
```
Database: `sqlite:///ordertrack.db` in the working directory (created on start).

## Test
```
pip install -r requirements-dev.txt
pytest -q
```
Tests are offline and deterministic (in-memory SQLite, injected clock).

`.github/workflows/ci.yml` is the clean CI baseline. It only runs on GitHub when this directory is the root of its own repository.
