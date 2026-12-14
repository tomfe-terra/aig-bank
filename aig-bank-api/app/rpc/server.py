"""gRPC server bootstrap. Run with `python -m app.rpc.server`."""

import asyncio
import logging
import os

from grpc import aio

from ..core.db import create_tables, init_db
from ..core.logging import setup_logging
from .gen.aigbank.v1 import banking_pb2_grpc
from .servicers import AccountServicer, PaymentServicer

logger = logging.getLogger(__name__)

GRPC_PORT = int(os.getenv("GRPC_PORT", "50051"))


async def serve() -> None:
    """Start the gRPC server and block until it terminates."""
    setup_logging(os.getenv("LOG_LEVEL", "INFO"))
    await init_db()
    await create_tables()

    server = aio.server()
    banking_pb2_grpc.add_AccountServiceServicer_to_server(AccountServicer(), server)
    banking_pb2_grpc.add_PaymentServiceServicer_to_server(PaymentServicer(), server)
    server.add_insecure_port(f"[::]:{GRPC_PORT}")

    await server.start()
    logger.info("gRPC server listening on port %s", GRPC_PORT)
    await server.wait_for_termination()


if __name__ == "__main__":
    asyncio.run(serve())
