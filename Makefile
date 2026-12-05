IMAGE := yubi-bond-pricing

.PHONY: run build test benchmark serve clean

# One-command execution routine (brief mandate #1): builds the container and
# runs tests + sample-evaluation-data pass + benchmarks end-to-end.
run: build
	docker run --rm $(IMAGE)

build:
	docker build -t $(IMAGE) .

# Local (non-Docker) equivalents, for fast iteration during development.
test:
	python3 -m pytest tests/ -q

benchmark:
	python3 scripts/benchmark.py

serve:
	uvicorn src.api:app --reload --port 8000

clean:
	-docker rmi -f $(IMAGE)
