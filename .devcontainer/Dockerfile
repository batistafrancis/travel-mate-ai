ARG BASE_IMAGE=travel-mate-ai-backend
FROM ${BASE_IMAGE}

USER root

ENV FLUTTER_ROOT=/opt/flutter
ENV PATH="/home/appuser/.local/bin:${FLUTTER_ROOT}/bin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl xz-utils unzip libglu1-mesa \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_3.50.4-stable.tar.xz \
    | tar -xJ -C /opt \
    && chown -R appuser:appuser /opt/flutter \
    && git config --global --add safe.directory /opt/flutter

USER appuser
RUN flutter --disable-analytics \
    && git config --global --add safe.directory /workspace \
    && git config --global user.name "Francis Batista" \
    && git config --global user.email "batistafrancis@users.noreply.github.com"
