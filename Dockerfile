FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY nhse/ ./nhse/
COPY examples/ ./examples/
COPY main.py ./main.py

RUN useradd --create-home --uid 10001 appuser
USER 10001:10001

ENTRYPOINT ["python", "main.py"]
CMD ["--config", "examples/scenario.json"]
