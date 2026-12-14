FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /work

COPY api/requirements.txt /tmp/api-requirements.txt
COPY tests/requirements.txt /tmp/tests-requirements.txt
RUN pip install --no-cache-dir -r /tmp/api-requirements.txt -r /tmp/tests-requirements.txt

CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
