FROM python:3.12-slim
WORKDIR /tests
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: --require-hashes -r requirements.txt
COPY agent_assurance_lab/ agent_assurance_lab/
COPY test.sh verify.py ./
RUN chmod 755 test.sh && mkdir -p /app /logs/verifier && chown 10001:10001 /app /logs/verifier
USER 10001:10001
