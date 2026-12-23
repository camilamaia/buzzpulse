#!/bin/bash -eu
# Build every fuzz target of fuzz/ into $OUT, one executable each (compile_python_fuzzer,
# from the OSS-Fuzz builder, bundles the target and the package with PyInstaller), with
# its seed corpus beside it, which libFuzzer starts from. The package's dependencies come
# from uv.lock, installed by hash, and the package itself as a wheel built here with the
# backend the image installed (requirements.txt), so nothing is fetched unpinned.
uv export --locked --no-dev --no-emit-project --output-file /tmp/requirements.txt
pip3 install --no-cache-dir --require-hashes -r /tmp/requirements.txt
uv build --wheel --no-build-isolation --out-dir /tmp/dist
pip3 install --no-cache-dir --no-deps /tmp/dist/buzzpulse-*.whl
for target in fuzz/fuzz_*.py; do
  compile_python_fuzzer "$target"
  name=$(basename "$target" .py)
  zip -j "$OUT/${name}_seed_corpus.zip" "fuzz/corpus/$name"/*
done
