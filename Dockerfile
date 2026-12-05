# Pinned base image (exact patch tag, not a floating "slim" tag) for
# reproducible builds. See requirements.txt for every Python dependency,
# pinned exactly as resolved in a clean virtualenv.
FROM python:3.12.7-slim-bookworm

WORKDIR /app

# System deps: none beyond what python:slim already ships — deliberately
# kept minimal (no compiler toolchain needed; numpy/scipy ship manylinux wheels).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY tests/ tests/
COPY scripts/ scripts/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Default: run the test suite (unit + invariant + API tests, the "sample
# evaluation data" pass) and then the benchmark script. Exits 0 on success,
# non-zero on any test failure — `make run` surfaces that exit code directly.
CMD ["sh", "-c", "python -m pytest tests/ -q && python scripts/benchmark.py"]
