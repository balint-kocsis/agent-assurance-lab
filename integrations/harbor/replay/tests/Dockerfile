FROM python:3.12-slim
WORKDIR /tests
ENV LITELLM_LOCAL_MODEL_COST_MAP=True HF_HUB_OFFLINE=1
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: --require-hashes -r requirements.txt
COPY *.whl ./
RUN python -m pip install --disable-pip-version-check --no-index --no-deps ./*.whl && python -m pip check
COPY verify.py test.sh ./
RUN chmod 755 test.sh && mkdir -p /app /logs/verifier && chown 10001:10001 /app /logs/verifier
USER 10001:10001
