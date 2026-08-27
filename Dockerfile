# Playwright's own image ships Chromium plus the font and library set the
# browser needs. Installing Chromium onto a slim base image is possible but
# means chasing ~40 shared-object dependencies by hand.
FROM mcr.microsoft.com/playwright/python:v1.44.0-jammy

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Fonts the stylesheet falls back to on Linux. Without these, Georgia and
# Helvetica resolve to whatever is left and the layout shifts between the
# machine that designed the report and the machine that renders it.
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-liberation fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml README.md ./
COPY reportgen ./reportgen
COPY mock_api ./mock_api
COPY scripts ./scripts
COPY tests ./tests
RUN pip install --no-cache-dir -e .

VOLUME ["/app/output"]

ENTRYPOINT ["reportgen"]
CMD ["run", "2026-Q2", "--concurrency", "4"]
