#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

OUT=app/rpc/gen
mkdir -p "$OUT/aigbank/v1"
touch "$OUT/__init__.py" "$OUT/aigbank/__init__.py" "$OUT/aigbank/v1/__init__.py"

python -m grpc_tools.protoc \
  -I proto \
  --python_out="$OUT" \
  --grpc_python_out="$OUT" \
  proto/aigbank/v1/banking.proto

sed -i.bak 's/^from aigbank\.v1 import/from . import/' "$OUT/aigbank/v1/banking_pb2_grpc.py"
rm -f "$OUT/aigbank/v1/banking_pb2_grpc.py.bak"
