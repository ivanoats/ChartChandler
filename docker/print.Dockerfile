# QGIS print maps on Linux. Build from the repository root:
#   docker build -f docker/print.Dockerfile -t chart-chandler-print .
# The image combines the Apache-2.0 factory, the GPL-3.0-only adapter and QGIS. Do not publish it.
#
# qgis/qgis:4.4.1-trixie, amd64 only. The adapter checks the PROJ database inside it, so a new
# digest needs a new baseline in adapters/qgis/qgis_renderer/__init__.py.
FROM qgis/qgis@sha256:2166224b691684a54593e79f1cb50cb7d2e957c68ba35fd0b3bcf534789bd7c3

COPY docker/print-requirements.txt /tmp/requirements.txt
RUN python3 -m pip install --break-system-packages --no-cache-dir --no-deps --require-hashes \
      --only-binary :all: -r /tmp/requirements.txt

# The adapter reads these six files where Debian's fonts-liberation package puts them.
COPY assets/fonts/liberation /usr/share/fonts/truetype/liberation

ENV UV_PROJECT_ENVIRONMENT=/opt/factory UV_PYTHON=/usr/bin/python3 UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy PYTHONDONTWRITEBYTECODE=1 \
    CHART_CHANDLER_RENDERER=/work/adapters/qgis/chart-render
WORKDIR /work
COPY . .
# PYTHONPATH belongs to QGIS. The launcher sets it again for the renderer alone.
ENV PYTHONPATH=
RUN uv sync --frozen --no-cache --project services/factory --group gis-check \
    && mkdir -p runs && chmod 1777 runs
ENV PATH=/opt/factory/bin:/usr/local/bin:/usr/bin:/bin
CMD ["chart-chandler", "--help"]
