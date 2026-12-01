# The gramlot-synth server: `kajenn serve` on port 8790. The sample sets come from the `samples:` storage
# mount (GRAMLOT_SYNTH_SAMPLES_* for an S3 bucket); the chat needs ANTHROPIC_API_KEY.
FROM python:3.13-slim AS build
WORKDIR /build
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip wheel --no-deps --wheel-dir /wheels .

FROM python:3.13-slim
RUN --mount=type=bind,from=build,source=/wheels,target=/wheels \
    pip install --no-cache-dir /wheels/*.whl && pip check \
    && useradd --uid 10001 --create-home synth
USER synth
WORKDIR /home/synth
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8790
ENTRYPOINT ["gramlot-synth"]
CMD ["--host", "0.0.0.0"]
