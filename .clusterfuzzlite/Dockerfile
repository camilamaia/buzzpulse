# The image ClusterFuzzLite builds the fuzz targets in: the Python builder of OSS-Fuzz
# (clang with libFuzzer, Atheris, PyInstaller), pinned to a digest that Dependabot keeps
# current, like the uv image's (a stage of its own, so Dependabot sees it). The package
# needs Python 3.12 or newer and the image ships 3.11, so a 3.12 of its own (uv downloads
# a prebuilt one and checks its sha256) becomes the python3, the pip3 and the pyinstaller
# of build.sh and compile_python_fuzzer, with the fuzzing engine and the bundler installed
# from requirements.txt by hash. The checkout is copied without what .dockerignore lists
# (the .env among them), and nothing here runs a service or keeps a secret.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM gcr.io/oss-fuzz-base/base-builder-python@sha256:01a73cbae6f5d707f3c9133234ae8000d627f8d9463083cd9dbd5685b61e1376

COPY --from=uv /uv /usr/local/bin/uv
RUN uv venv --seed --python 3.12 /opt/python3.12
ENV VIRTUAL_ENV=/opt/python3.12 PATH="/opt/python3.12/bin:$PATH"
COPY .clusterfuzzlite/requirements.txt /tmp/fuzz-requirements.txt
RUN pip3 install --no-cache-dir --require-hashes -r /tmp/fuzz-requirements.txt

COPY . $SRC/buzzpulse
COPY .clusterfuzzlite/build.sh $SRC/
WORKDIR $SRC/buzzpulse
