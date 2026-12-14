# AIG Bank API

FastAPI backend for the AIG Bank platform.

## Tech Stack

- FastAPI
- SQLAlchemy 2.0
- PostgreSQL
- Asyncpg
- Pydantic v2
- Python 3.14

## Development

```bash
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

Runs on `http://localhost:8000`

## Environment Variables

- `DATABASE_URL` - PostgreSQL connection string
- `JWT_SECRET_KEY` - Secret key for JWT tokens
- `AES_KEY` - AES encryption key
- `HMAC_KEY` - HMAC signing key
- `CORS_ORIGINS` - Allowed CORS origins

## API Documentation

- Swagger UI: `/docs`
- ReDoc: `/redoc`

## Other API Surfaces

- GraphQL: `POST /graphql` (Strawberry, Bearer auth)
- SOAP payments: `POST /soap/payments`, WSDL at `GET /soap/payments`
- XML: `POST /api/v1/xml/statements`, `POST /api/v1/xml/account-verification`
- MCP (streamable HTTP): `POST /agents/mcp`
- WebSocket: `/ws/support-chat/{room_id}`, `/ws/notifications`, `/ws/accounts/{account_id}/balance` (`?token=<access token>`)
- Partner REST: `/partner/v2/...`
- gRPC: `aigbank.v1.AccountService` and `aigbank.v1.PaymentService` from `proto/aigbank/v1/banking.proto`, port 50051

The gRPC stubs are generated, not committed. Generate them, then start the server:

```bash
make proto   # or: sh scripts/generate_grpc_stubs.sh
python -m app.rpc.server
```

## Docker

```bash
docker build -t aig-bank-api .
docker run -p 8000:8000 aig-bank-api
```

