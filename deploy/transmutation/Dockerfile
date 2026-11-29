# Control-plane image only. It does not contain Lean, SP1, Aave, Morpho, or Flashbots.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY sovereign ./sovereign

RUN pip install --no-cache-dir .

EXPOSE 12000

CMD ["python", "-m", "uvicorn", "sovereign.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "12000"]
